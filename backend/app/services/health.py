"""Health records and infant primary caregivers.

Health details are never logged, emailed or written to audit values. Callers pass only field
names to the audit log. Functions here return values only to routes that have checked the role."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import Child, ChildHealth, PrimaryCaregiver, Role, User, utcnow
from . import requirements as req
from .settings_service import get_setting

TEXT_FIELDS = {
    "allergies": 500, "medications": 500, "conditions": 500, "dietary": 300,
    "special_instructions": 500, "physician_name": 200, "physician_phone": 40,
}  # fmt: skip
PARENT_FIELDS = set(TEXT_FIELDS) | {"physical_date"}  # parents cannot set immunization status


class HealthError(Exception):
    """A problem the person can fix; the message is safe to show."""


def get_or_none(db: Session, child_id: int) -> ChildHealth | None:
    return db.query(ChildHealth).filter_by(child_id=child_id).one_or_none()


def clean_immunizations(items: list | None) -> list[dict] | None:
    if items is None:
        return None
    if len(items) > 40:
        raise HealthError("too many immunization entries")
    out = []
    for it in items:
        name = str(it.get("name", "")).strip()[:80]
        if not name:
            raise HealthError("each immunization needs a name")
        d = it.get("date")
        if d:
            try:
                d = dt.date.fromisoformat(str(d)).isoformat()
            except ValueError as e:
                raise HealthError("immunization dates must be real dates") from e
        out.append({"name": name, "date": d or None})
    return out


def apply(
    db: Session, child: Child, data: dict, actor: User, today: dt.date, *, by_parent: bool
) -> tuple[ChildHealth, list[str]]:
    """Set the given fields. Returns the record and the NAMES of fields that changed."""
    allowed = (
        PARENT_FIELDS
        if by_parent
        else (PARENT_FIELDS | {"immunizations", "immunizations_complete"})
    )
    unknown = set(data) - allowed
    if unknown:
        raise HealthError(f"not allowed to set: {', '.join(sorted(unknown))}")
    rec = get_or_none(db, child.id)
    if rec is None:
        rec = ChildHealth(child_id=child.id)
        db.add(rec)
    changed = []
    for key, value in data.items():
        if key in TEXT_FIELDS:
            value = (str(value).strip() or None) if value is not None else None
            if value and len(value) > TEXT_FIELDS[key]:
                raise HealthError(f"{key} is too long")
        elif key == "physical_date":
            if value:
                value = (
                    dt.date.fromisoformat(str(value)) if not isinstance(value, dt.date) else value
                )
                if value > today + dt.timedelta(days=1):
                    raise HealthError("the physical date cannot be in the future")
            else:
                value = None
        elif key == "immunizations":
            value = clean_immunizations(value)
        elif key == "immunizations_complete":
            value = bool(value)
        if getattr(rec, key) != value:
            setattr(rec, key, value)
            changed.append(key)
    rec.updated_by_id = actor.id
    rec.updated_at = utcnow()
    if by_parent:
        if changed:
            rec.needs_review = True
    else:
        rec.needs_review = False
        rec.reviewed_by_id = actor.id
        rec.reviewed_at = utcnow()
    return rec, changed


def full(rec: ChildHealth | None) -> dict:
    if rec is None:
        return {"exists": False}
    return {
        "exists": True,
        **{k: getattr(rec, k) for k in TEXT_FIELDS},
        "physical_date": rec.physical_date, "immunizations": rec.immunizations or [],
        "immunizations_complete": rec.immunizations_complete, "needs_review": rec.needs_review,
        "updated_at": rec.updated_at, "reviewed_at": rec.reviewed_at,
    }  # fmt: skip


def parent_view(rec: ChildHealth | None) -> dict:
    v = full(rec)
    v.pop("reviewed_at", None)
    return v


def safety_view(rec: ChildHealth | None) -> dict:
    """What a teacher may see: allergies and diet, and only whether medication exists."""
    if rec is None:
        return {"allergies": None, "dietary": None, "has_medication": False}
    return {
        "allergies": rec.allergies,
        "dietary": rec.dietary,
        "has_medication": bool(rec.medications),
    }


def _months_ago(day: dt.date, months: int) -> dt.date:
    y, m = divmod(day.year * 12 + day.month - 1 - months, 12)
    import calendar

    return dt.date(y, m + 1, min(day.day, calendar.monthrange(y, m + 1)[1]))


def review_list(db: Session, today: dt.date) -> list[dict]:
    """Children whose record needs attention. Issue names only, never health values."""
    limit = _months_ago(today, int(get_setting(db, "physical_valid_months")))
    recs = {r.child_id: r for r in db.query(ChildHealth)}
    out = []
    for c in db.query(Child).filter_by(active=True).order_by(Child.name):
        r = recs.get(c.id)
        issues = []
        if r is None:
            issues.append("no_record")
        else:
            if r.physical_date is None:
                issues.append("physical_missing")
            elif r.physical_date < limit:
                issues.append("physical_overdue")
            if not r.immunizations_complete:
                issues.append("immunizations_incomplete")
            if r.needs_review:
                issues.append("parent_update_to_review")
        if issues:
            out.append({"child_id": c.id, "name": c.name, "issues": issues})
    return out


# ---------------------------------------------------------------- primary caregivers


def active_caregivers(db: Session, child_id: int, today: dt.date) -> list[PrimaryCaregiver]:
    return [
        r for r in db.query(PrimaryCaregiver).filter_by(child_id=child_id, voided=False).order_by(PrimaryCaregiver.id)
        if r.start_date <= today and (r.end_date is None or r.end_date >= today)
    ]  # fmt: skip


def assign(
    db: Session, child: Child, teacher: User, kind: str, start: dt.date, actor: User
) -> PrimaryCaregiver:
    if kind not in ("primary", "backup"):
        raise HealthError("kind must be primary or backup")
    if teacher.role not in (Role.TEACHER, Role.SUBSTITUTE) or not teacher.active:
        raise HealthError("choose an active teacher")
    current = active_caregivers(db, child.id, start)
    if any(r.user_id == teacher.id for r in current):
        raise HealthError("this teacher already cares for this child")
    if kind == "primary":
        for r in current:
            if r.kind == "primary":
                r.end_date = start - dt.timedelta(days=1)
                if r.end_date < r.start_date:
                    r.voided = True  # replaced the same day it began
    row = PrimaryCaregiver(
        child_id=child.id, user_id=teacher.id, kind=kind, start_date=start, created_by_id=actor.id
    )
    db.add(row)
    db.flush()
    return row


def end(db: Session, row: PrimaryCaregiver, day: dt.date) -> None:
    if day < row.start_date:
        raise HealthError("the end date is before the start date")
    row.end_date = day


def gaps(db: Session, today: dt.date) -> list[dict]:
    """Children in the primary-caregiver room (a setting) with no primary caregiver today."""
    room_name = str(get_setting(db, "primary_caregiver_room"))
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    names = {r.id: r.name for r in rooms}
    out = []
    for c in db.query(Child).filter_by(active=True).order_by(Child.name):
        pl = req.placement(rooms, c, today, cfg)
        if pl is None or names.get(pl.room_id) != room_name:
            continue
        if not any(r.kind == "primary" for r in active_caregivers(db, c.id, today)):
            out.append({"child_id": c.id, "name": c.name})
    return out
