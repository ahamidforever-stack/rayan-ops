"""Daily care entries, parent daily reports, CACFP meal records, and parent messages (staff side)."""

import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import CareEntry, CarePhoto, Child, Role, User, utcnow
from ..services import audit, daily_care, parent_messages, photos
from ..services import timeclock as tc

router = APIRouter(prefix="/api/care", tags=["care"])
FLOOR = require_roles(*Role.FLOOR)
MEALS = require_roles(*Role.MEALS)
MANAGERS = require_roles(*Role.MANAGERS)


class EntryIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str
    detail: str | None = Field(default=None, max_length=300)
    minutes: int | None = None
    at: dt.datetime | None = None


class BulkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    child_ids: list[int]
    kind: str
    detail: str | None = Field(default=None, max_length=300)
    minutes: int | None = None
    at: dt.datetime | None = None


class ConsentIn(BaseModel):
    photo_consent: bool


class PublishIn(BaseModel):
    day: dt.date | None = None
    summary: str | None = Field(default=None, max_length=1000)


class MealIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day: dt.date | None = None
    meal: str
    room_id: int
    menu: str = Field(max_length=500)
    components: list[str] = []
    children_served: int | None = None
    note: str | None = Field(default=None, max_length=300)


class MessageIn(BaseModel):
    body: str = Field(max_length=2000)


def _child(db: Session, cid: int) -> Child:
    c = db.get(Child, cid)
    if c is None or not c.active:
        raise HTTPException(404, "child not found")
    return c


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except (daily_care.CareError, parent_messages.MessageError, photos.PhotoError) as e:
        raise HTTPException(422, str(e)) from e


@router.get("/day")
def day_overview(
    day: dt.date | None = None,
    room_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(FLOOR),
) -> dict:
    now = utcnow()
    d = day or tc.local_date(db, now)
    return {"day": d, "children": daily_care.room_sheet(db, room_id, d, now)}


@router.get("/children/{cid}")
def child_day(
    cid: int, day: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(FLOOR)
) -> dict:
    c = _child(db, cid)
    d = day or tc.local_date(db, utcnow())
    rep = daily_care.report_for(db, c.id, d)
    return {
        "child": c.name, "day": d,
        "entries": [daily_care.entry_dict(e) for e in daily_care.entries(db, c.id, d)],
        "summary": rep.summary if rep else None, "published": bool(rep and rep.published_at),
        "photo_consent": c.photo_consent,
        "photos": [photos.meta(p) for p in photos.for_day(db, c.id, d)],
    }  # fmt: skip


@router.post("/children/{cid}/entries", status_code=201)
def add_entry(
    cid: int, body: EntryIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    c = _child(db, cid)
    e = _run(
        daily_care.add_entry, db, c, user, utcnow(), body.kind, body.detail, body.minutes, body.at
    )
    audit.log(db, user, "create", "care_entry", e.id, after={"child_id": c.id, "kind": e.kind})
    db.commit()
    return {"id": e.id}


@router.post("/bulk", status_code=201)
def add_bulk(body: BulkIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    res = _run(daily_care.add_bulk, db, body.child_ids, user, utcnow(), body.kind, body.detail, body.minutes, body.at)  # fmt: skip
    audit.log(db, user, "create", "care_entry_bulk", len(res["entry_ids"]), after={"kind": body.kind, "children": res["added"]})  # fmt: skip
    db.commit()
    return res


@router.put("/children/{cid}/photo-consent")
def set_consent(cid: int, body: ConsentIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    c = _child(db, cid)
    before = c.photo_consent
    c.photo_consent = body.photo_consent
    audit.log(db, user, "update", "photo_consent", c.id, before=before, after=body.photo_consent)
    db.commit()
    return {"photo_consent": c.photo_consent}


@router.post("/children/{cid}/photos", status_code=201)
async def upload_photo(
    cid: int, file: UploadFile = File(...), caption: str | None = Form(default=None),
    db: Session = Depends(get_db), user: User = Depends(FLOOR),
) -> dict:  # fmt: skip
    c = _child(db, cid)
    raw = await file.read(photos.MAX_BYTES + 1)
    p = _run(photos.add, db, c, user, utcnow(), raw, caption)
    audit.log(db, user, "create", "care_photo", p.id, after={"child_id": c.id})
    db.commit()
    return photos.meta(p)


@router.get("/photos/{pid}")
def view_photo(pid: int, db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> Response:
    p = db.get(CarePhoto, pid)
    if p is None or p.voided:
        raise HTTPException(404, "photo not found")
    return Response(p.data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})  # fmt: skip


@router.post("/photos/{pid}/void")
def void_photo(pid: int, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    p = db.get(CarePhoto, pid)
    if p is None or p.voided:
        raise HTTPException(404, "photo not found")
    rep = daily_care.report_for(db, p.child_id, p.day)
    if rep is not None and rep.published_at is not None and user.role not in Role.MANAGERS:
        raise HTTPException(403, "this day was already sent; ask the director to remove it")
    p.voided = True
    audit.log(db, user, "void", "care_photo", p.id)
    db.commit()
    return {"ok": True}


@router.post("/entries/{eid}/void")
def void_entry(eid: int, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    e = db.get(CareEntry, eid)
    if e is None:
        raise HTTPException(404, "entry not found")
    rep = daily_care.report_for(db, e.child_id, e.day)
    if rep is not None and rep.published_at is not None:
        raise HTTPException(422, "this day was already sent to the family")
    e.voided = True
    audit.log(db, user, "void", "care_entry", e.id)
    db.commit()
    return {"ok": True}


@router.post("/children/{cid}/publish")
def publish(
    cid: int, body: PublishIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    c = _child(db, cid)
    now = utcnow()
    d = body.day or tc.local_date(db, now)
    rep = _run(daily_care.publish, db, c, user, now, d, body.summary)
    audit.log(db, user, "publish", "daily_report", rep.id, after={"child_id": c.id})
    db.commit()
    return {"id": rep.id}


# ---------- meals / CACFP ----------
@router.get("/meals")
def meals(
    day: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(MEALS)
) -> dict:
    d = day or tc.local_date(db, utcnow())
    return {
        "day": d,
        "rows": daily_care.day_sheet(db, d),
        "pattern_note": "Components needed come from Settings (cacfp_pattern).",
    }


@router.post("/meals", status_code=201)
def record_meal(body: MealIn, db: Session = Depends(get_db), user: User = Depends(MEALS)) -> dict:
    now = utcnow()
    d = body.day or tc.local_date(db, now)
    rec = _run(daily_care.record_meal, db, user, now, d, body.meal, body.room_id, body.menu, body.components, body.children_served, body.note)  # fmt: skip
    audit.log(db, user, "record", "meal", rec.id, after={"day": d.isoformat(), "meal": rec.meal})
    db.commit()
    missing = daily_care.missing_components(db, rec.meal, list(rec.components))
    return {"id": rec.id, "children_served": rec.children_served, "missing_components": missing}


@router.get("/meals/month")
def meals_month(
    year: int, month: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise HTTPException(422, "check the month")
    return daily_care.month_summary(db, year, month)


# ---------- messages (staff side) ----------
OVERSIGHT = require_roles(Role.ADMIN, Role.DIRECTOR)


@router.get("/messages/oversight")
def message_oversight(db: Session = Depends(get_db), user: User = Depends(OVERSIGHT)) -> list[dict]:
    """All family conversations for the director and admin. Reading never marks messages as read."""
    return parent_messages.oversight(db, utcnow())


@router.get("/messages/oversight/{cid}")
def message_oversight_thread(cid: int, db: Session = Depends(get_db), user: User = Depends(OVERSIGHT)) -> list[dict]:  # fmt: skip
    c = _child(db, cid)
    audit.log(db, user, "view", "message_thread", c.id)  # who looked, never what was said
    db.commit()
    return [parent_messages.msg_dict(db, m) for m in parent_messages.thread(db, c.id, limit=500)]


@router.get("/messages/inbox")
def inbox(db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> list[dict]:
    return parent_messages.inbox(db)


@router.get("/messages/waiting")
def waiting(db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> list[dict]:
    """Family messages still waiting for a reply, longest wait first. No message text."""
    return parent_messages.waiting(db, utcnow())


@router.get("/messages/{cid}")
def read_thread(cid: int, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> list[dict]:
    c = _child(db, cid)
    parent_messages.mark_read(db, c.id, utcnow(), reader_is_parent=False)
    db.commit()
    return [parent_messages.msg_dict(db, m) for m in parent_messages.thread(db, c.id)]


@router.post("/messages/{cid}", status_code=201)
def send_message(
    cid: int, body: MessageIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)
) -> dict:
    c = _child(db, cid)
    m = _run(parent_messages.send, db, c, user, utcnow(), body.body, from_parent=False)
    audit.log(db, user, "create", "parent_message", m.id, after={"child_id": c.id})  # no text
    db.commit()
    return {"id": m.id}
