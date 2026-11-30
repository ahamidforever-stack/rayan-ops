"""Training and staff-record status, the compliance matrix, and expiry alerts.

Status of one person-item:
  current   - done and not close to expiring (or does not expire)
  expiring  - expires within the first (largest) alert window, default 60 days
  expired   - past its expiry date
  missing   - nothing recorded (or not enough hours)
"""

import datetime as dt
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import Role, StaffProfile, TrainingRecord, TrainingType, User, utcnow
from . import leads as lead_service
from .followups import EmailRun
from .settings_service import get_setting

STATUS_ORDER = {"expired": 0, "missing": 1, "expiring": 2, "current": 3}


@dataclass
class Item:
    type_id: int
    type_name: str
    kind: str
    status: str
    completed_on: dt.date | None = None
    expires_on: dt.date | None = None
    days_left: int | None = None
    record_id: int | None = None
    detail: str = ""
    overdue_since_grace: bool = True  # missing items only alert once this is true

    def as_dict(self) -> dict:
        return {
            "type_id": self.type_id, "type_name": self.type_name, "kind": self.kind,
            "status": self.status, "completed_on": self.completed_on, "expires_on": self.expires_on,
            "days_left": self.days_left, "record_id": self.record_id, "detail": self.detail,
        }  # fmt: skip


def add_months(day: dt.date, months: int) -> dt.date:
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    last = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month, min(day.day, last))


def expiry_for(ttype: TrainingType, completed_on: dt.date) -> dt.date | None:
    return add_months(completed_on, ttype.renewal_months) if ttype.renewal_months else None


def applies(ttype: TrainingType, profile: StaffProfile) -> bool:
    return ttype.active and profile.job_title in (ttype.required_job_titles or [])


def _first_window(db: Session) -> int:
    days = get_setting(db, "training_alert_days") or [60]
    return int(max(days))


def item_status(db: Session, ttype: TrainingType, profile: StaffProfile, today: dt.date) -> Item:
    records = (
        db.query(TrainingRecord)
        .filter_by(user_id=profile.user_id, type_id=ttype.id)
        .order_by(TrainingRecord.completed_on.desc(), TrainingRecord.id.desc())
        .all()
    )
    item = Item(ttype.id, ttype.name, ttype.kind, "missing")

    # when does a missing item start to count against the person?
    start = profile.start_date
    if start is None:
        item.overdue_since_grace = True
    elif ttype.due_days_after_start is not None:
        item.overdue_since_grace = today > start + dt.timedelta(days=ttype.due_days_after_start)
    else:
        grace = int(get_setting(db, "training_missing_grace_days"))
        item.overdue_since_grace = today > start + dt.timedelta(days=grace)

    if ttype.counts_hours:  # annual professional development: hours in the last 12 months
        since = today - dt.timedelta(days=365)
        recent = [r for r in records if r.completed_on > since]
        total = sum(r.hours or 0 for r in recent)
        need = ttype.hours_required
        item.detail = f"{total:g} of {need:g} hours" if need else f"{total:g} hours"
        if recent and (need is None or total >= need):
            item.status, item.completed_on, item.record_id = (
                "current",
                recent[0].completed_on,
                recent[0].id,
            )
        return item

    if not records:
        return item
    latest = records[0]
    item.completed_on, item.record_id = latest.completed_on, latest.id
    expires = latest.expires_on or expiry_for(ttype, latest.completed_on)
    item.expires_on = expires
    if expires is None:
        item.status = "current"
        return item
    item.days_left = (expires - today).days
    if item.days_left < 0:
        item.status = "expired"
    elif item.days_left <= _first_window(db):
        item.status = "expiring"
    else:
        item.status = "current"
    return item


def person_items(db: Session, profile: StaffProfile, today: dt.date) -> list[Item]:
    types = (
        db.query(TrainingType)
        .filter_by(active=True)
        .order_by(TrainingType.sort_order, TrainingType.id)
    )
    return [item_status(db, t, profile, today) for t in types if applies(t, profile)]


def matrix(db: Session, today: dt.date) -> dict:
    types = [
        t
        for t in db.query(TrainingType)
        .filter_by(active=True)
        .order_by(TrainingType.sort_order, TrainingType.id)
    ]
    profiles = (
        db.query(StaffProfile).join(User).filter(User.active.is_(True)).order_by(User.name).all()
    )
    rows = []
    for p in profiles:
        cells = {}
        for t in types:
            cells[str(t.id)] = item_status(db, t, p, today).as_dict() if applies(t, p) else None
        rows.append(
            {"user_id": p.user_id, "name": p.user.name, "job_title": p.job_title, "cells": cells}
        )
    return {
        "types": [{"id": t.id, "name": t.name, "kind": t.kind} for t in types],
        "rows": rows,
    }


def safety_cover(db: Session, user_ids: list[int], today: dt.date) -> dict[str, bool]:
    """For the scheduler: does anyone in this group hold current CPR/first aid?

    Returns {type name: True when at least one person has a current (not expired) record}.
    Used in Phase 3 to warn when the only person with CPR in a room has let it lapse.
    """
    result: dict[str, bool] = {}
    for t in db.query(TrainingType).filter_by(active=True, safety_critical=True):
        ok = False
        for p in db.query(StaffProfile).filter(StaffProfile.user_id.in_(user_ids)):
            if item_status(db, t, p, today).status in ("current", "expiring"):
                ok = True
                break
        result[t.name] = ok
    return result


def _fmt(d: dt.date | None) -> str:
    return d.strftime("%B %d, %Y") if d else "n/a"


def run_training_alerts(db: Session, now: dt.datetime | None = None) -> dict:
    """Queues expiry alerts. Each alert is keyed by person, item, expiry date and window,
    so repeated runs never repeat it. Only the staff member and director(s) are told."""
    now = now or utcnow()
    today = now.astimezone(lead_service.tz(db)).date()
    thresholds = sorted(int(x) for x in (get_setting(db, "training_alert_days") or [60, 30, 7]))
    run = EmailRun(db, now)
    directors = db.query(User).filter(User.active.is_(True), User.role == Role.DIRECTOR).all()
    director_name = get_setting(db, "director_display_name")
    overdue_for_director: list[str] = []

    profiles = db.query(StaffProfile).join(User).filter(User.active.is_(True)).all()
    for p in profiles:
        overdue_lines: list[str] = []
        for it in person_items(db, p, today):
            base = {
                "staff_name": p.user.name,
                "training_name": it.type_name,
                "director_name": director_name,
            }
            if it.status in ("expiring", "expired") and it.expires_on:
                left = it.days_left or 0
                if it.status == "expiring":
                    window = next((t for t in thresholds if left <= t), None)
                    if window is None:
                        continue
                    ctx = {**base, "expires_on": _fmt(it.expires_on), "days_left": str(left)}
                    key = f"train-{p.user_id}-{it.type_id}-{it.expires_on}-{window}"
                    run.staff([p.user], "training_expiring", key, ctx)
                    run.staff(directors, "training_expiring_director", key + "-dir", ctx)
                else:
                    overdue_lines.append(f"- {it.type_name}: expired {_fmt(it.expires_on)}")
            elif it.status == "missing" and it.overdue_since_grace:
                overdue_lines.append(f"- {it.type_name}: {it.detail or 'not on file'}")
        if overdue_lines:
            text = "\n".join(overdue_lines)
            ctx = {"staff_name": p.user.name, "items": text, "director_name": director_name}
            run.staff([p.user], "training_overdue_staff", f"train-overdue-{p.user_id}-{today}", ctx)
            overdue_for_director.append(f"{p.user.name}\n{text}")
    if overdue_for_director:
        ctx = {"items": "\n\n".join(overdue_for_director), "director_name": director_name}
        run.staff(directors, "training_overdue_director", f"train-overdue-dir-{today}", ctx)
    db.commit()
    return {"queued": run.sent, "blocked": run.blocked}
