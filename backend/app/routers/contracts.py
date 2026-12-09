"""Enrollment agreements: templates, drafting, sending, counter-signing, signed copies."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Child, Contract, ContractTemplate, Role, User, utcnow
from ..security import throttle, verify_password
from ..services import audit
from ..services import contracts as cs

router = APIRouter(prefix="/api/contracts", tags=["contracts"])
MANAGERS = require_roles(*Role.MANAGERS)
SIGNERS = require_roles(Role.ADMIN, Role.DIRECTOR)  # may approve wording and sign for the center


class TemplateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    language: str = "en"
    body: str = Field(max_length=20000)
    active: bool = True


class CreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    child_id: int
    template_id: int
    guardian_ids: list[int]
    start_date: dt.date | None = None
    title: str | None = Field(default=None, max_length=200)


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=20000)


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=250)


class CountersignIn(BaseModel):
    typed_name: str = Field(max_length=200)
    password: str = Field(max_length=200)


def reauth(user: User, password: str) -> None:
    """Signing needs the password again, so a left-open screen cannot sign for someone."""
    key = f"sign|{user.id}"
    if throttle.blocked(key):
        raise HTTPException(429, "too many wrong passwords; try again in 15 minutes")
    if not verify_password(password, user.password_hash):
        throttle.record_failure(key)
        raise HTTPException(403, "wrong password")
    throttle.reset(key)


def run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except cs.ContractError as e:
        raise HTTPException(422, str(e)) from e


def _get(db: Session, cid: int) -> Contract:
    c = db.get(Contract, cid)
    if c is None:
        raise HTTPException(404, "agreement not found")
    return c


def _tpl(db: Session, tid: int) -> ContractTemplate:
    t = db.get(ContractTemplate, tid)
    if t is None:
        raise HTTPException(404, "template not found")
    return t


def _tpl_row(t: ContractTemplate) -> dict:
    return {"id": t.id, "name": t.name, "language": t.language, "body": t.body, "active": t.active, "approved": t.approved_at is not None, "approved_at": t.approved_at, "fields": sorted(cs.FIELDS)}  # fmt: skip


# ---------- templates ----------
@router.get("/templates")
def templates(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return [_tpl_row(t) for t in db.query(ContractTemplate).order_by(ContractTemplate.id)]


@router.post("/templates", status_code=201)
def create_template(body: TemplateIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    t = run(cs.save_template, db, None, user, body.name, body.language, body.body, body.active)
    audit.log(db, user, "create", "contract_template", t.id)
    db.commit()
    return _tpl_row(t)


@router.put("/templates/{tid}")
def update_template(tid: int, body: TemplateIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    t = _tpl(db, tid)
    was = t.approved_at is not None
    run(cs.save_template, db, t, user, body.name, body.language, body.body, body.active)
    audit.log(db, user, "update", "contract_template", t.id, after={"approval_cleared": was and t.approved_at is None})  # fmt: skip
    db.commit()
    return _tpl_row(t)


@router.post("/templates/{tid}/approve")
def approve_template(
    tid: int, db: Session = Depends(get_db), user: User = Depends(SIGNERS)
) -> dict:
    t = _tpl(db, tid)
    cs.approve_template(t, user, utcnow())
    audit.log(db, user, "approve", "contract_template", t.id)
    db.commit()
    return _tpl_row(t)


# ---------- agreements ----------
@router.get("")
def list_contracts(status: str | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:  # fmt: skip
    now = utcnow()
    rows = [cs.row(db, c, now) for c in db.query(Contract).order_by(Contract.id.desc()).limit(300)]
    return [r for r in rows if status is None or r["status"] == status]


@router.get("/attention")
def attention(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    now = utcnow()
    open_ids = {c.child_id for c in db.query(Contract).filter(Contract.status.in_(("draft", "sent", "signed", "executed")))}  # fmt: skip
    missing = [
        {"child_id": c.id, "name": c.name}
        for c in db.query(Child).filter(Child.active.is_(True)).order_by(Child.name)
        if c.id not in open_ids
    ]
    allc = db.query(Contract).all()
    return {
        "children_without_agreement": missing,
        "waiting_for_countersign": [cs.row(db, c, now) for c in allc if c.status == "signed"],
        "waiting_for_family": [cs.row(db, c, now) for c in allc if c.status == "sent" and not cs.expired(c, now)],  # fmt: skip
        "expired": [cs.row(db, c, now) for c in allc if cs.expired(c, now)],
    }  # fmt: skip


@router.post("", status_code=201)
def create_contract(body: CreateIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    child = db.get(Child, body.child_id)
    if child is None:
        raise HTTPException(404, "child not found")
    tpl = _tpl(db, body.template_id)
    now = utcnow()
    c = run(cs.create, db, user, now, child, tpl, body.guardian_ids, body.start_date, body.title)
    audit.log(db, user, "create", "contract", c.id, after={"child_id": child.id})
    db.commit()
    return cs.row(db, c, now, body=True)


@router.get("/{cid}")
def get_contract(cid: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    c = _get(db, cid)
    audit.log(db, user, "view", "contract", c.id)
    db.commit()
    return cs.row(db, c, utcnow(), body=True)


@router.put("/{cid}")
def edit_contract(cid: int, body: EditIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    c = _get(db, cid)
    run(cs.edit_draft, c, body.title, body.body)
    audit.log(db, user, "update", "contract", c.id)
    db.commit()
    return cs.row(db, c, utcnow(), body=True)


@router.post("/{cid}/send")
def send(cid: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    c = _get(db, cid)
    queued = run(cs.send, db, c, user, utcnow())
    audit.log(db, user, "send", "contract", c.id)
    db.commit()
    return {"email_queued": queued}


@router.post("/{cid}/remind")
def remind(cid: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    c = _get(db, cid)
    if c.status != "sent":
        raise HTTPException(422, "only an agreement waiting for the family can be sent again")
    queued = run(cs.send, db, c, user, utcnow(), resend=True)  # also restarts the expiry clock
    audit.log(db, user, "remind", "contract", c.id)
    db.commit()
    return {"email_queued": queued}


@router.post("/{cid}/countersign")
def countersign(cid: int, body: CountersignIn, request: Request, db: Session = Depends(get_db), user: User = Depends(SIGNERS)) -> dict:  # fmt: skip
    c = _get(db, cid)
    reauth(user, body.password)
    ip = request.client.host if request.client else None
    run(cs.countersign, c, user, utcnow(), body.typed_name, ip, request.headers.get("user-agent"))
    audit.log(db, user, "countersign", "contract", c.id)
    db.commit()
    return cs.row(db, c, utcnow())


@router.post("/{cid}/void")
def void(cid: int, body: VoidIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    c = _get(db, cid)
    run(cs.void, c, user, utcnow(), body.reason)
    audit.log(db, user, "void", "contract", c.id, after={"reason": body.reason})
    db.commit()
    return {"ok": True}


@router.get("/{cid}/verify")
def verify(cid: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return cs.verify(_get(db, cid))


@router.get("/{cid}/pdf")
def pdf(cid: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> Response:
    c = _get(db, cid)
    data = run(cs.pdf, db, c, utcnow())
    audit.log(db, user, "download", "contract", c.id)
    db.commit()
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="agreement-{c.id}.pdf"', "Cache-Control": "private, no-store"})  # fmt: skip
