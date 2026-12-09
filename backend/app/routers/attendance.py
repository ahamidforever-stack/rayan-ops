"""Check-in and pickup board: who is here, who has left, who is absent."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Attendance, Child, Role, User, utcnow
from ..services import attendance as att
from ..services import audit, families

router = APIRouter(prefix="/api/attendance", tags=["attendance"])
FLOOR = require_roles(*Role.FLOOR)
MANAGERS = require_roles(*Role.MANAGERS)


class InIn(BaseModel):
    child_id: int
    dropped_off_by: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=300)


class OutIn(BaseModel):
    child_id: int
    pickup_kind: str  # guardian | authorized | override
    pickup_id: int | None = None
    other_name: str | None = Field(default=None, max_length=200)
    reason: str | None = Field(default=None, max_length=250)


class AbsentIn(BaseModel):
    child_id: int
    reason: str | None = Field(default=None, max_length=300)


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=250)


def _child(db: Session, cid: int) -> Child:
    c = db.get(Child, cid)
    if c is None or not c.active:
        raise HTTPException(404, "child not found")
    return c


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except att.AttendanceError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/board")
def board(db: Session = Depends(get_db), _: User = Depends(FLOOR)) -> dict:
    return att.board(db, utcnow())


@router.get("/pickup-options/{child_id}")
def pickup_options(
    child_id: int, db: Session = Depends(get_db), _: User = Depends(FLOOR)
) -> list[dict]:
    _child(db, child_id)
    return families.pickup_options(db, child_id)


@router.post("/check-in", status_code=201)
def check_in(body: InIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    c = _child(db, body.child_id)
    row = _run(
        att.check_in, db, c, utcnow(), user=user, dropped_off_by=body.dropped_off_by, note=body.note
    )
    audit.log(db, user, "check_in", "attendance", row.id, after={"child_id": c.id})
    db.commit()
    return {"id": row.id}


@router.post("/check-out")
def check_out(body: OutIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    c = _child(db, body.child_id)
    row = _run(
        att.check_out, db, c, utcnow(), user=user, pickup_kind=body.pickup_kind, pickup_id=body.pickup_id,
        other_name=body.other_name, reason=body.reason, manager=user.role in Role.MANAGERS,
    )  # fmt: skip
    audit.log(
        db,
        user,
        "check_out",
        "attendance",
        row.id,
        after={"child_id": c.id, "kind": row.pickup_kind},
    )
    db.commit()
    return {"id": row.id}


@router.post("/absent", status_code=201)
def absent(body: AbsentIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    c = _child(db, body.child_id)
    row = _run(att.mark_absent, db, c, utcnow(), user, body.reason)
    audit.log(db, user, "absent", "attendance", row.id, after={"child_id": c.id})
    db.commit()
    return {"id": row.id}


@router.post("/{visit_id}/void")
def void(
    visit_id: int, body: VoidIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)
) -> dict:
    row = db.get(Attendance, visit_id)
    if row is None:
        raise HTTPException(404, "not found")
    _run(att.void, db, row, body.reason)
    audit.log(db, user, "void", "attendance", row.id, after={"child_id": row.child_id})
    db.commit()
    return {"ok": True}
