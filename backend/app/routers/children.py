"""Enrolled children (fixed weekly schedules), room transitions and today's headcount."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Child, ChildSlot, Role, User
from ..services import audit
from ..services import leads as lead_service
from ..services import requirements as req
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/children", tags=["children"])
MANAGERS = require_roles(*Role.MANAGERS)


class SlotIn(BaseModel):
    weekday: int = Field(ge=0, le=4)
    start: dt.time
    end: dt.time

    @model_validator(mode="after")
    def _order(self) -> "SlotIn":
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class ChildIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    dob: dt.date
    enrolled_from: dt.date | None = None
    enrolled_until: dt.date | None = None
    room_override_id: int | None = None
    lead_id: int | None = None
    notes: str | None = None
    active: bool = True
    slots: list[SlotIn] = []


def _hhmm(t: dt.time) -> str:
    return t.strftime("%H:%M")


def _row(db: Session, c: Child, today: dt.date) -> dict:
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    pl = req.placement(rooms, c, today, cfg)
    return {
        "id": c.id, "name": c.name, "dob": c.dob, "months": req.months_between(c.dob, today),
        "enrolled_from": c.enrolled_from, "enrolled_until": c.enrolled_until,
        "room_override_id": c.room_override_id, "lead_id": c.lead_id, "active": c.active,
        "notes": c.notes, "room_id": pl.room_id if pl else None,
        "transition": pl.transition if pl else False,
        "slots": [
            {"weekday": s.weekday, "start": _hhmm(s.start_time), "end": _hhmm(s.end_time)}
            for s in sorted(c.slots, key=lambda x: x.weekday)
        ],
    }  # fmt: skip


def _set_slots(c: Child, slots: list[SlotIn]) -> None:
    days = [s.weekday for s in slots]
    if len(days) != len(set(days)):
        raise HTTPException(422, "one time slot per weekday")
    c.slots.clear()
    for s in slots:
        c.slots.append(ChildSlot(weekday=s.weekday, start_time=s.start, end_time=s.end))


def _today(db: Session) -> dt.date:
    return dt.datetime.now(lead_service.tz(db)).date()


@router.get("")
def list_children(
    include_inactive: bool = False, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> list[dict]:
    q = db.query(Child).order_by(Child.name)
    if not include_inactive:
        q = q.filter(Child.active.is_(True))
    today = _today(db)
    return [_row(db, c, today) for c in q]


@router.post("", status_code=201)
def create_child(
    body: ChildIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    c = Child(**body.model_dump(exclude={"slots"}))
    _set_slots(c, body.slots)
    db.add(c)
    db.flush()
    audit.log(db, actor, "create", "child", c.id, after={"name": c.name})
    db.commit()
    return _row(db, c, _today(db))


@router.put("/{child_id}")
def update_child(
    child_id: int, body: ChildIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    c = db.get(Child, child_id)
    if c is None:
        raise HTTPException(404, "child not found")
    for k, v in body.model_dump(exclude={"slots"}).items():
        setattr(c, k, v)
    _set_slots(c, body.slots)
    audit.log(db, actor, "update", "child", c.id, after={"name": c.name})
    db.commit()
    return _row(db, c, _today(db))


@router.get("/transitions")
def transitions(
    days: int = 120, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> list[dict]:
    """Children who change rooms in the next `days` days, soonest first."""
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    today = _today(db)
    names = {r.id: r.name for r in rooms}
    out = []
    for c in db.query(Child).filter_by(active=True).order_by(Child.name):
        now = req.placement(rooms, c, today, cfg)
        if now is None:
            continue
        for i in range(1, min(days, 730) + 1):
            d = today + dt.timedelta(days=i)
            nxt = req.placement(rooms, c, d, cfg)
            if nxt is None:
                out.append({"child_id": c.id, "name": c.name, "date": d, "from": names[now.room_id], "to": "leaves care (school age)"})  # fmt: skip
                break
            if nxt.room_id != now.room_id:
                out.append({"child_id": c.id, "name": c.name, "date": d, "from": names[now.room_id], "to": names[nxt.room_id]})  # fmt: skip
                break
    out.sort(key=lambda r: (r["date"], r["name"]))
    return out


@router.get("/summary")
def summary(
    date: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    day = date or _today(db)
    rooms = req.ordered_rooms(db)
    needs = req.day_needs(db, day)
    total_cap = int(get_setting(db, "licensed_capacity"))
    per_room = []
    warnings = []
    present = 0
    for r in rooms:
        n = needs.children_by_room.get(r.id, 0)
        present += n
        per_room.append(
            {"room_id": r.id, "room": r.name, "peak_children": n, "capacity": r.capacity}
        )
        if n > r.capacity:
            warnings.append(f"{r.name}: {n} children expected, capacity is {r.capacity}")
    total = sum(1 for _ in db.query(Child).filter_by(active=True))
    if total > total_cap:
        warnings.append(f"{total} children enrolled, licensed capacity is {total_cap}")
    return {"date": day, "rooms": per_room, "enrolled": total, "capacity": total_cap, "warnings": warnings}  # fmt: skip
