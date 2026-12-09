"""Incident and safety reports."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Child, Incident, Role, User, utcnow
from ..services import audit
from ..services import incidents as inc_svc

router = APIRouter(prefix="/api/incidents", tags=["incidents"])
FLOOR = require_roles(*Role.FLOOR)
MANAGERS = require_roles(*Role.MANAGERS)


class IncidentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    child_id: int
    occurred_at: dt.datetime | None = None
    location: str | None = Field(default=None, max_length=120)
    category: str
    severity: str
    description: str = Field(min_length=5, max_length=1500)
    action_taken: str | None = Field(default=None, max_length=1000)
    medical_attention: bool = False


class AmendIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    location: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, min_length=5, max_length=1500)
    action_taken: str | None = Field(default=None, max_length=1000)
    medical_attention: bool | None = None
    follow_up: str | None = Field(default=None, max_length=1000)


class NoticeIn(BaseModel):
    how: str
    share: bool = True


class CloseIn(BaseModel):
    follow_up: str | None = Field(default=None, max_length=1000)


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=250)


def _get(db: Session, iid: int) -> Incident:
    i = db.get(Incident, iid)
    if i is None:
        raise HTTPException(404, "report not found")
    return i


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except inc_svc.IncidentError as e:
        raise HTTPException(422, str(e)) from e


@router.get("")
def list_incidents(
    status: str | None = None,
    days: int = 30,
    db: Session = Depends(get_db),
    _: User = Depends(FLOOR),
) -> list[dict]:
    now = utcnow()
    q = db.query(Incident).filter(
        Incident.voided.is_(False),
        Incident.occurred_at >= now - dt.timedelta(days=max(1, min(days, 365))),
    )
    if status in ("open", "closed"):
        q = q.filter(Incident.status == status)
    return [inc_svc.row(db, i, now=now) for i in q.order_by(Incident.occurred_at.desc())]


@router.get("/attention")
def attention(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    now = utcnow()
    late = inc_svc.overdue_notice(db, now)
    open_n = (
        db.query(Incident).filter(Incident.voided.is_(False), Incident.status == "open").count()
    )
    return {"open": open_n, "parent_not_told": [inc_svc.row(db, i, now=now) for i in late]}


@router.post("", status_code=201)
def create(body: IncidentIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    child = db.get(Child, body.child_id)
    if child is None or not child.active:
        raise HTTPException(404, "child not found")
    data = body.model_dump(exclude={"child_id"})
    inc = _run(inc_svc.create, db, child, user, utcnow(), data)
    audit.log(
        db,
        user,
        "create",
        "incident",
        inc.id,
        after={"child_id": child.id, "severity": inc.severity},
    )
    db.commit()
    return {"id": inc.id}


@router.get("/{iid}")
def get_one(iid: int, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    i = _get(db, iid)
    audit.log(db, user, "view", "incident", i.id)
    db.commit()
    return inc_svc.row(db, i, now=utcnow())


@router.patch("/{iid}")
def amend(
    iid: int, body: AmendIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    i = _get(db, iid)
    changed = _run(inc_svc.amend, i, body.model_dump(exclude_unset=True))
    audit.log(db, user, "update", "incident", i.id, after={"fields": changed})  # names only
    db.commit()
    return {"changed": changed}


@router.post("/{iid}/notice")
def notice(
    iid: int, body: NoticeIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    i = _get(db, iid)
    queued = _run(inc_svc.record_notice, db, i, user, utcnow(), body.how, body.share)
    audit.log(
        db, user, "parent_notice", "incident", i.id, after={"how": body.how, "shared": body.share}
    )
    db.commit()
    return {"email_queued": queued}


@router.post("/{iid}/close")
def close(
    iid: int, body: CloseIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    i = _get(db, iid)
    _run(inc_svc.close, i, user, utcnow(), body.follow_up)
    audit.log(db, user, "close", "incident", i.id)
    db.commit()
    return {"ok": True}


@router.post("/{iid}/void")
def void(
    iid: int, body: VoidIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    i = _get(db, iid)
    inc_svc.void(i, body.reason)
    audit.log(db, user, "void", "incident", i.id, after={"reason": body.reason})
    db.commit()
    return {"ok": True}
