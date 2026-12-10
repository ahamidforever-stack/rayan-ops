"""Daily care entries, parent-facing daily reports and CACFP meal records."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    CARE_KINDS,
    Attendance,
    CareEntry,
    Child,
    DailyReport,
    MealRecord,
    Room,
    User,
)
from . import attendance as att
from . import families, notifications, push
from . import requirements as req
from . import timeclock as tc
from .settings_service import get_setting

COMPONENTS = ("milk", "fruit_veg", "grain", "protein")
MEAL_LABELS = {
    "breakfast": "Breakfast", "am_snack": "Morning snack", "lunch": "Lunch",
    "pm_snack": "Afternoon snack", "supper": "Supper",
}  # fmt: skip


class CareError(Exception):
    """A problem the person can fix; the message is safe to show."""


# ---------- care entries ----------
def add_entry(
    db: Session, child: Child, user: User, now: dt.datetime, kind: str,
    detail: str | None, minutes: int | None, at: dt.datetime | None,
) -> CareEntry:  # fmt: skip
    if kind not in CARE_KINDS:
        raise CareError("choose what happened")
    when = at or now
    if when > now + dt.timedelta(minutes=5):
        raise CareError("the time cannot be in the future")
    day = tc.local_date(db, when)
    if day < tc.local_date(db, now) - dt.timedelta(days=1):
        raise CareError("entries can only be added for today or yesterday")
    if kind == "nap" and (minutes is None or not 1 <= minutes <= 360):
        raise CareError("enter how many minutes the nap lasted (1 to 360)")
    if kind in ("note", "activity", "mood", "meal", "bottle") and not (detail or "").strip():
        raise CareError("add a few words")
    existing = report_for(db, child.id, day)
    if existing is not None and existing.published_at is not None:
        raise CareError("this day was already sent to the family; add a note in messages instead")
    e = CareEntry(child_id=child.id, day=day, at=when, kind=kind, detail=detail, minutes=minutes, created_by_id=user.id)  # fmt: skip
    db.add(e)
    db.flush()
    return e


def add_bulk(
    db: Session, child_ids: list[int], user: User, now: dt.datetime, kind: str,
    detail: str | None, minutes: int | None, at: dt.datetime | None,
) -> dict:  # fmt: skip
    """Same entry for many children (a room nap, a group snack). Children whose day is already
    sent, or who are not checked in, are skipped and named so the teacher can see why."""
    if not child_ids:
        raise CareError("choose at least one child")
    if len(child_ids) > 40:
        raise CareError("40 children at most at once")
    today = tc.local_date(db, now)
    added, skipped = [], []
    for cid in dict.fromkeys(child_ids):
        child = db.get(Child, cid)
        if child is None or not child.active:
            raise CareError("a chosen child was not found")
        if att.open_visit(db, cid, today) is None:
            skipped.append({"child_id": cid, "name": child.name, "reason": "not checked in"})
            continue
        try:
            e = add_entry(db, child, user, now, kind, detail, minutes, at)
        except CareError as err:
            if str(err).startswith("this day was already sent"):
                skipped.append({"child_id": cid, "name": child.name, "reason": "day already sent"})
                continue
            raise
        added.append(e.id)
    return {"added": len(added), "entry_ids": added, "skipped": skipped}


def report_for(db: Session, child_id: int, day: dt.date) -> DailyReport | None:
    return db.query(DailyReport).filter_by(child_id=child_id, day=day).one_or_none()


def entries(db: Session, child_id: int, day: dt.date) -> list[CareEntry]:
    return list(
        db.query(CareEntry)
        .filter(CareEntry.child_id == child_id, CareEntry.day == day, CareEntry.voided.is_(False))
        .order_by(CareEntry.at, CareEntry.id)
    )


def entry_dict(e: CareEntry) -> dict:
    return {"id": e.id, "at": e.at, "kind": e.kind, "detail": e.detail, "minutes": e.minutes}


def publish(
    db: Session, child: Child, user: User, now: dt.datetime, day: dt.date, summary: str | None
) -> DailyReport:
    if day > tc.local_date(db, now):
        raise CareError("a future day cannot be sent")
    from . import photos

    rows = entries(db, child.id, day)
    if not rows and not (summary or "").strip() and not photos.for_day(db, child.id, day):
        raise CareError("add at least one entry, photo or a short summary first")
    rep = report_for(db, child.id, day)
    if rep is None:
        rep = DailyReport(child_id=child.id, day=day)
        db.add(rep)
    if rep.published_at is not None:
        raise CareError("this day was already sent to the family")
    rep.summary, rep.published_at, rep.published_by_id = summary, now, user.id
    db.flush()
    for g in families.guardians_of(db, child):
        if not g.email or not g.daily_report_email:
            continue
        try:
            notifications.enqueue(
                db, template_key="parent_daily_update", language=g.language,
                recipient_email=g.email, recipient_name=g.name,
                context={"parent_name": g.name, "child_name": child.name,
                         "director_name": str(get_setting(db, "director_display_name"))},
                now=now, idempotency_key=f"daily-{child.id}-{day.isoformat()}-{g.id}",
                related_type="daily_report", related_id=str(rep.id),
            )  # fmt: skip
        except notifications.NotificationError:
            continue
    push.notify_child(db, child, "update", now, f"daily-{rep.id}")
    return rep


def parent_report(db: Session, rep: DailyReport) -> dict:
    from . import photos

    return {
        "day": rep.day, "summary": rep.summary, "published_at": rep.published_at,
        "entries": [entry_dict(e) for e in entries(db, rep.child_id, rep.day)],
        "photos": [photos.meta(p) for p in photos.for_day(db, rep.child_id, rep.day)],
    }  # fmt: skip


def room_sheet(db: Session, room_id: int | None, day: dt.date, now: dt.datetime) -> list[dict]:
    """Every child expected or present in the room that day, with entry counts and report state."""
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    out = []
    present = {a.child_id for a in db.query(Attendance).filter(Attendance.day == day, Attendance.voided.is_(False), Attendance.status == "present")}  # fmt: skip
    for c in db.query(Child).filter(Child.active.is_(True)).order_by(Child.name):
        pl = req.placement(rooms, c, day, cfg)
        rid = pl.room_id if pl else None
        if room_id is not None and rid != room_id:
            continue
        if c.id not in present:
            continue  # only children who were actually here need a day report
        rep = report_for(db, c.id, day)
        out.append({
            "child_id": c.id, "name": c.name, "room_id": rid, "entries": len(entries(db, c.id, day)),
            "published": bool(rep and rep.published_at), "summary": rep.summary if rep else None,
        })  # fmt: skip
    return out


# ---------- CACFP ----------
def pattern(db: Session) -> dict[str, list[str] | int]:
    """Parse the pattern setting: 'lunch=milk+grain;snack=2of4' -> required components."""
    out: dict[str, list[str] | int] = {}
    for part in str(get_setting(db, "cacfp_pattern")).split(";"):
        if "=" not in part:
            continue
        meal, rule = part.split("=", 1)
        rule = rule.strip()
        if rule.endswith("of4") and rule[:-3].isdigit():
            out[meal.strip()] = int(rule[:-3])
        else:
            out[meal.strip()] = [x for x in rule.split("+") if x in COMPONENTS]
    return out


def meals_per_day(db: Session) -> list[str]:
    return [m.strip() for m in str(get_setting(db, "cacfp_meals")).split(",") if m.strip() in MEAL_LABELS]  # fmt: skip


def missing_components(db: Session, meal: str, components: list[str]) -> list[str]:
    pat = pattern(db)
    rule = pat.get(meal)
    if rule is None:
        rule = pat.get("snack") if "snack" in meal else None
    if rule is None:
        return []
    if isinstance(rule, int):
        have = len(set(components) & set(COMPONENTS))
        return [] if have >= rule else [f"{rule - have} more of: milk, fruit or vegetable, grain, protein"]  # fmt: skip
    return [c for c in rule if c not in components]


def record_meal(
    db: Session, user: User, now: dt.datetime, day: dt.date, meal: str, room_id: int,
    menu: str, components: list[str], children_served: int | None, note: str | None,
) -> MealRecord:  # fmt: skip
    if meal not in meals_per_day(db):
        raise CareError("that meal is not on the daily list")
    if day > tc.local_date(db, now):
        raise CareError("a future day cannot be recorded")
    if day < tc.local_date(db, now) - dt.timedelta(days=7):
        raise CareError("records older than a week need the director")
    if db.get(Room, room_id) is None:
        raise CareError("choose a room")
    bad = [c for c in components if c not in COMPONENTS]
    if bad:
        raise CareError("unknown component")
    if not menu.strip():
        raise CareError("write what was served")
    if children_served is None:
        children_served = present_count(db, room_id, day)
    if not 0 <= children_served <= 200:
        raise CareError("check the number of children")
    rec = db.query(MealRecord).filter_by(day=day, meal=meal, room_id=room_id).one_or_none()
    if rec is None:
        rec = MealRecord(day=day, meal=meal, room_id=room_id)
        db.add(rec)
    rec.menu, rec.components, rec.children_served, rec.note = menu.strip(), sorted(set(components)), children_served, note  # fmt: skip
    rec.recorded_by_id, rec.recorded_at = user.id, now
    db.flush()
    return rec


def present_count(db: Session, room_id: int, day: dt.date) -> int:
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    n = 0
    for a in db.query(Attendance).filter(Attendance.day == day, Attendance.voided.is_(False), Attendance.status == "present"):  # fmt: skip
        c = db.get(Child, a.child_id)
        pl = req.placement(rooms, c, day, cfg) if c else None
        if pl and pl.room_id == room_id:
            n += 1
    return n


def day_sheet(db: Session, day: dt.date) -> list[dict]:
    """Per room and meal: recorded, missing components, or not recorded."""
    rows = []
    recs = {(r.meal, r.room_id): r for r in db.query(MealRecord).filter(MealRecord.day == day)}
    for room in db.query(Room).order_by(Room.sort_order, Room.id):
        for meal in meals_per_day(db):
            r = recs.get((meal, room.id))
            miss = missing_components(db, meal, list(r.components)) if r else []
            rows.append({
                "room_id": room.id, "room": room.name, "meal": meal, "label": MEAL_LABELS[meal],
                "recorded": r is not None, "menu": r.menu if r else None,
                "components": list(r.components) if r else [], "children_served": r.children_served if r else None,
                "missing_components": miss, "note": r.note if r else None,
                "status": "not_recorded" if r is None else ("incomplete" if miss else "ok"),
            })  # fmt: skip
    return rows


def month_summary(db: Session, year: int, month: int) -> dict:
    first = dt.date(year, month, 1)
    last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
    recs = db.query(MealRecord).filter(MealRecord.day >= first, MealRecord.day <= last).all()
    per_meal: dict[str, dict[str, int]] = {}
    incomplete = 0
    for r in recs:
        d = per_meal.setdefault(r.meal, {"records": 0, "meals_served": 0})
        d["records"] += 1
        d["meals_served"] += r.children_served
        if missing_components(db, r.meal, list(r.components)):
            incomplete += 1
    return {
        "month": f"{year}-{month:02d}", "per_meal": per_meal,
        "total_meals_served": sum(d["meals_served"] for d in per_meal.values()),
        "incomplete_records": incomplete,
        "note": "Planning aid only. It is not a CACFP claim form. Your sponsor or the state agency decides what counts.",
    }  # fmt: skip
