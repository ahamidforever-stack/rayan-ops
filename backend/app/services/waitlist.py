"""Waitlist: one ordered list per room, oldest first, director can reorder."""

import datetime as dt

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Lead, Room, WaitlistEntry

PROGRAM_ROOM = {
    "infant": "Infant",
    "transition": "Toddler",
    "toddler": "Toddler",
    "preschool": "Preschool",
}


def room_for(db: Session, lead: Lead, today: dt.date | None = None) -> Room | None:
    """Best guess from program, else from the child's age."""
    name = PROGRAM_ROOM.get(lead.program or "")
    if name:
        return db.query(Room).filter_by(name=name).one_or_none()
    if lead.child_dob:
        today = today or dt.date.today()
        months = (today.year - lead.child_dob.year) * 12 + today.month - lead.child_dob.month
        for r in db.query(Room).order_by(Room.sort_order):
            if r.age_min_months <= months <= r.age_max_months:
                return r
    return None


def ensure_entry(db: Session, lead: Lead) -> WaitlistEntry | None:
    existing = db.query(WaitlistEntry).filter_by(lead_id=lead.id).one_or_none()
    if existing:
        return existing
    room = room_for(db, lead)
    if room is None:
        return None  # staff pick the room by hand
    return add(db, lead, room.id)


def add(db: Session, lead: Lead, room_id: int) -> WaitlistEntry:
    pos = (
        db.query(func.coalesce(func.max(WaitlistEntry.position), 0))
        .filter_by(room_id=room_id)
        .scalar()
        + 1
    )
    entry = WaitlistEntry(lead_id=lead.id, room_id=room_id, position=pos)
    db.add(entry)
    db.flush()
    return entry


def renumber(db: Session, room_id: int, ordered_lead_ids: list[int]) -> None:
    entries = {e.lead_id: e for e in db.query(WaitlistEntry).filter_by(room_id=room_id)}
    if set(entries) != set(ordered_lead_ids):
        raise ValueError("the new order must list exactly the families on this waitlist")
    for i, lead_id in enumerate(ordered_lead_ids, start=1):
        entries[lead_id].position = i
