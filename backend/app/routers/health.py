"""Health records and infant primary caregivers. Values are returned only; never logged."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Child, PrimaryCaregiver, Role, User, utcnow
from ..services import audit
from ..services import health as hs
from ..services import timeclock as tc

router = APIRouter(prefix="/api/health", tags=["health"])
MANAGERS = require_roles(*Role.MANAGERS)
FLOOR = require_roles(*Role.FLOOR)


class HealthIn(BaseModel):
    allergies: str | None = None
    medications: str | None = None
    conditions: str | None = None
    dietary: str | None = None
    special_instructions: str | None = None
    physician_name: str | None = None
    physician_phone: str | None = None
    physical_date: dt.date | None = None
    immunizations: list[dict] | None = None
    immunizations_complete: bool | None = None


class CaregiverIn(BaseModel):
    user_id: int
    kind: str = "primary"
    start_date: dt.date | None = None


class EndIn(BaseModel):
    end_date: dt.date | None = None


def _child(db: Session, cid: int) -> Child:
    c = db.get(Child, cid)
    if c is None:
        raise HTTPException(404, "child not found")
    return c


def _today(db: Session) -> dt.date:
    return tc.local_date(db, utcnow())


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except hs.HealthError as e:
        raise HTTPException(422, str(e)) from e
    except ValueError as e:
        raise HTTPException(422, "a date is not valid") from e


@router.get("/review")
def review(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return hs.review_list(db, _today(db))


@router.get("/children/{child_id}")
def get_record(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    c = _child(db, child_id)
    audit.log(db, user, "view", "child_health", c.id)
    db.commit()
    return hs.full(hs.get_or_none(db, c.id))


@router.put("/children/{child_id}")
def put_record(
    child_id: int, body: HealthIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    c = _child(db, child_id)
    rec, changed = _run(
        hs.apply, db, c, body.model_dump(exclude_unset=True), user, _today(db), by_parent=False
    )
    audit.log(db, user, "update", "child_health", c.id, after={"fields": changed})  # names only
    db.commit()
    return hs.full(rec)


@router.get("/safety/{child_id}")
def safety(child_id: int, db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> dict:
    c = _child(db, child_id)
    return hs.safety_view(hs.get_or_none(db, c.id))


# ---------------------------------------------------------------- primary caregivers


def _cg_row(db: Session, r: PrimaryCaregiver) -> dict:
    u = db.get(User, r.user_id)
    return {
        "id": r.id,
        "user_id": r.user_id,
        "name": u.name if u else "",
        "kind": r.kind,
        "start_date": r.start_date,
        "end_date": r.end_date,
    }


@router.get("/caregivers/gaps")
def gaps(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return hs.gaps(db, _today(db))


@router.get("/children/{child_id}/caregivers")
def caregivers(
    child_id: int, db: Session = Depends(get_db), _: User = Depends(FLOOR)
) -> list[dict]:
    _child(db, child_id)
    return [_cg_row(db, r) for r in hs.active_caregivers(db, child_id, _today(db))]


@router.post("/children/{child_id}/caregivers", status_code=201)
def add_caregiver(
    child_id: int, body: CaregiverIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    c = _child(db, child_id)
    teacher = db.get(User, body.user_id)
    if teacher is None:
        raise HTTPException(404, "teacher not found")
    row = _run(hs.assign, db, c, teacher, body.kind, body.start_date or _today(db), actor)
    audit.log(
        db,
        actor,
        "assign",
        "primary_caregiver",
        row.id,
        after={"child_id": c.id, "user_id": teacher.id, "kind": body.kind},
    )
    db.commit()
    return _cg_row(db, row)


@router.post("/caregivers/{row_id}/end")
def end_caregiver(
    row_id: int, body: EndIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    row = db.get(PrimaryCaregiver, row_id)
    if row is None or row.voided:
        raise HTTPException(404, "not found")
    _run(hs.end, db, row, body.end_date or _today(db))
    audit.log(db, actor, "end", "primary_caregiver", row.id, after={"child_id": row.child_id})
    db.commit()
    return _cg_row(db, row)
