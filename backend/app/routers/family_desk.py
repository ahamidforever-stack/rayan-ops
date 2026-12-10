"""Family requests (absence, one-time pickup person, documents, calendar) and the staff side to answer them."""

import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import parent_user, require_roles
from ..models import (
    AbsenceReport,
    CenterEvent,
    Child,
    ChildDocument,
    DeletionRequest,
    Guardian,
    PickupRequest,
    Role,
    User,
    utcnow,
)  # fmt: skip
from ..services import audit
from ..services import family_desk as fd
from .parent import _guardian, _own_child

parent = APIRouter(prefix="/api/parent", tags=["parent"])
staff = APIRouter(prefix="/api/desk", tags=["desk"])
MANAGERS = require_roles(*Role.MANAGERS)
DECIDERS = require_roles(Role.ADMIN, Role.DIRECTOR)


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except fd.DeskError as e:
        raise HTTPException(422, str(e)) from e


class AbsenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: dt.date | None = None
    reason: str | None = Field(default=None, max_length=200)


class PickupIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=200)
    phone: str = Field(max_length=40)
    relationship: str = Field(default="other", max_length=40)
    day: dt.date
    note: str | None = Field(default=None, max_length=300)


# ---------------------------------------------------------------- parent side
@parent.get("/children/{child_id}/absences")
def my_absences(child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    return fd.upcoming_absences(db, c, utcnow())


@parent.post("/children/{child_id}/absences", status_code=201)
def report_absence(child_id: int, body: AbsenceIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    r = _run(fd.report_absence, db, c, user, utcnow(), body.day, body.reason)
    audit.log(db, user, "create", "absence_report", r.id, after={"child_id": c.id, "day": r.day})
    db.commit()
    return {"id": r.id, "day": r.day}


@parent.post("/children/{child_id}/absences/{rid}/cancel")
def cancel_absence(child_id: int, rid: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    r = _run(fd.cancel_absence, db, c, rid, utcnow())
    audit.log(db, user, "cancel", "absence_report", r.id)
    db.commit()
    return {"ok": True}


@parent.get("/children/{child_id}/pickup-requests")
def my_pickup_requests(child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    rows = (
        db.query(PickupRequest).filter_by(child_id=c.id).order_by(PickupRequest.id.desc()).limit(20)
    )
    return [fd.pickup_row(r) for r in rows]


@parent.post("/children/{child_id}/pickup-requests", status_code=201)
def ask_pickup(child_id: int, body: PickupIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    r = _run(fd.request_pickup, db, c, user, utcnow(), body.name, body.phone, body.relationship, body.day, body.note)  # fmt: skip
    audit.log(db, user, "create", "pickup_request", r.id, after={"child_id": c.id, "day": r.day})
    db.commit()
    return fd.pickup_row(r)


@parent.post("/children/{child_id}/pickup-requests/{rid}/cancel")
def cancel_pickup(child_id: int, rid: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    r = _run(fd.cancel_pickup_request, db, c, rid)
    audit.log(db, user, "cancel", "pickup_request", r.id)
    db.commit()
    return {"ok": True}


@parent.get("/children/{child_id}/documents")
def my_documents(child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    rows = db.query(ChildDocument).filter_by(child_id=c.id).order_by(ChildDocument.id.desc())
    return [fd.doc_meta(r) for r in rows]


@parent.post("/children/{child_id}/documents", status_code=201)
async def upload_document(
    child_id: int, kind: str = Form(), file: UploadFile = File(),
    db: Session = Depends(get_db), user: User = Depends(parent_user),
) -> dict:  # fmt: skip
    c = _own_child(db, _guardian(db, user), child_id)
    raw = await file.read(25 * 1024 * 1024)
    d = _run(fd.add_document, db, c, user, utcnow(), raw, file.filename or "record", kind)
    audit.log(db, user, "upload", "child_document", d.id, after={"child_id": c.id, "kind": kind})
    db.commit()
    return fd.doc_meta(d)


class DeletionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=300)


@parent.get("/account-deletion")
def my_deletion(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    r = (
        db.query(DeletionRequest)
        .filter_by(user_id=user.id)
        .order_by(DeletionRequest.id.desc())
        .first()
    )
    return {"request": fd.deletion_row(r) if r else None}


@parent.post("/account-deletion", status_code=201)
def ask_deletion(
    body: DeletionIn, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    r = _run(fd.request_deletion, db, user, g, utcnow(), body.note)
    audit.log(db, user, "create", "deletion_request", r.id)
    db.commit()
    return {"request": fd.deletion_row(r)}


@parent.post("/account-deletion/cancel")
def cancel_deletion(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    r = _run(fd.cancel_deletion, db, user)
    audit.log(db, user, "cancel", "deletion_request", r.id)
    db.commit()
    return {"request": fd.deletion_row(r)}


@parent.get("/calendar")
def calendar(
    days: int = 90, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    return fd.calendar_for(db, _guardian(db, user), utcnow(), days)


# ---------------------------------------------------------------- staff side
@staff.get("/pickup-requests")
def pickup_requests(status: str = "pending", db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:  # fmt: skip
    q = db.query(PickupRequest)
    if status != "all":
        q = q.filter(PickupRequest.status == status)
    names = {c.id: c.name for c in db.query(Child)}
    return [fd.pickup_row(r, names.get(r.child_id)) for r in q.order_by(PickupRequest.day, PickupRequest.id).limit(200)]  # fmt: skip


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool
    note: str | None = Field(default=None, max_length=300)


@staff.post("/pickup-requests/{rid}/decide")
def decide_pickup(rid: int, body: DecideIn, db: Session = Depends(get_db), user: User = Depends(DECIDERS)) -> dict:  # fmt: skip
    r = db.get(PickupRequest, rid)
    if r is None:
        raise HTTPException(404, "request not found")
    _run(fd.decide_pickup, db, r, user, utcnow(), body.approve, body.note)
    audit.log(db, user, "approve" if body.approve else "deny", "pickup_request", r.id)
    db.commit()
    return fd.pickup_row(r)


@staff.get("/documents")
def documents(status: str = "received", db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:  # fmt: skip
    q = db.query(ChildDocument)
    if status != "all":
        q = q.filter(ChildDocument.status == status)
    names = {c.id: c.name for c in db.query(Child)}
    return [fd.doc_meta(r, names.get(r.child_id)) for r in q.order_by(ChildDocument.id).limit(200)]


@staff.get("/documents/{did}/file")
def document_file(
    did: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> Response:
    d = db.get(ChildDocument, did)
    if d is None:
        raise HTTPException(404, "file not found")
    audit.log(db, user, "view", "child_document", d.id)
    db.commit()
    ext = "pdf" if d.content_type == "application/pdf" else "jpg"
    return Response(d.data, media_type=d.content_type, headers={"Content-Disposition": f'attachment; filename="record-{d.id}.{ext}"', "Cache-Control": "private, no-store"})  # fmt: skip


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accept: bool
    note: str | None = Field(default=None, max_length=300)


@staff.post("/documents/{did}/review")
def review_document(did: int, body: ReviewIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    d = db.get(ChildDocument, did)
    if d is None:
        raise HTTPException(404, "file not found")
    _run(fd.review_document, db, d, user, utcnow(), body.accept, body.note)
    audit.log(db, user, "accept" if body.accept else "reject", "child_document", d.id)
    db.commit()
    return fd.doc_meta(d)


class EventIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=120)
    day: dt.date
    start: dt.time | None = None
    end: dt.time | None = None
    note: str | None = Field(default=None, max_length=300)


@staff.get("/events")
def events(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    today = utcnow().date() - dt.timedelta(days=1)
    rows = db.query(CenterEvent).filter(CenterEvent.voided.is_(False), CenterEvent.day >= today).order_by(CenterEvent.day, CenterEvent.start_time)  # fmt: skip
    return [fd.event_row(e) for e in rows]


@staff.post("/events", status_code=201)
def add_event(body: EventIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    if body.start and body.end and body.end <= body.start:
        raise HTTPException(422, "the end time must be after the start time")
    e = CenterEvent(title=body.title.strip(), day=body.day, start_time=body.start, end_time=body.end, note=body.note, created_by_id=user.id)  # fmt: skip
    db.add(e)
    db.flush()
    audit.log(db, user, "create", "center_event", e.id, after={"day": e.day})
    db.commit()
    return fd.event_row(e)


@staff.post("/events/{eid}/void")
def void_event(eid: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    e = db.get(CenterEvent, eid)
    if e is None or e.voided:
        raise HTTPException(404, "event not found")
    e.voided = True
    audit.log(db, user, "void", "center_event", e.id)
    db.commit()
    return {"ok": True}


class DeletionDecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    complete: bool
    note: str | None = Field(default=None, max_length=300)


@staff.get("/deletion-requests")
def deletion_requests(status: str = "requested", db: Session = Depends(get_db), _: User = Depends(DECIDERS)) -> list[dict]:  # fmt: skip
    q = db.query(DeletionRequest)
    if status != "all":
        q = q.filter(DeletionRequest.status == status)
    names = {g.id: g.name for g in db.query(Guardian)}
    return [
        fd.deletion_row(r, names.get(r.guardian_id))
        for r in q.order_by(DeletionRequest.id).limit(200)
    ]


@staff.post("/deletion-requests/{rid}/decide")
def decide_deletion(rid: int, body: DeletionDecideIn, db: Session = Depends(get_db), user: User = Depends(DECIDERS)) -> dict:  # fmt: skip
    r = db.get(DeletionRequest, rid)
    if r is None:
        raise HTTPException(404, "request not found")
    _run(fd.decide_deletion, db, r, user, utcnow(), body.complete, body.note)
    audit.log(db, user, "complete" if body.complete else "decline", "deletion_request", r.id)
    db.commit()
    return fd.deletion_row(r)


@staff.get("/absences")
def reported_absences(day: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(require_roles(*Role.FLOOR))) -> list[dict]:  # fmt: skip
    d = day or utcnow().date()
    names = {c.id: c.name for c in db.query(Child)}
    rows = db.query(AbsenceReport).filter_by(day=d, cancelled=False)
    return [
        {"child_id": r.child_id, "child": names.get(r.child_id), "reason": r.reason} for r in rows
    ]
