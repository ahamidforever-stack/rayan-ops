"""Actual daily attendance: check in, check out, absences and the live board."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    Attendance,
    AuthorizedPickup,
    Child,
    ChildGuardian,
    ChildHealth,
    Guardian,
    Room,
    User,
)
from . import family_desk, push
from . import requirements as req
from . import timeclock as tc


class AttendanceError(Exception):
    """A problem the person can fix; the message is safe to show."""


def _live(db: Session, child_id: int, day: dt.date):
    return db.query(Attendance).filter(
        Attendance.child_id == child_id, Attendance.day == day, Attendance.voided.is_(False)
    )


def open_visit(db: Session, child_id: int, day: dt.date) -> Attendance | None:
    return (
        _live(db, child_id, day)
        .filter(Attendance.status == "present", Attendance.checked_out_at.is_(None))
        .order_by(Attendance.id.desc())
        .first()
    )


def _enrolled_on(child: Child, day: dt.date) -> bool:
    if not child.active:
        return False
    if child.enrolled_from and day < child.enrolled_from:
        return False
    return not (child.enrolled_until and day > child.enrolled_until)


def check_in(
    db: Session, child: Child, now: dt.datetime, *, user: User | None = None,
    guardian: Guardian | None = None, dropped_off_by: str | None = None, note: str | None = None,
) -> Attendance:  # fmt: skip
    day = tc.local_date(db, now)
    if not _enrolled_on(child, day):
        raise AttendanceError("this child is not enrolled today")
    if open_visit(db, child.id, day):
        raise AttendanceError("this child is already checked in")
    absent = _live(db, child.id, day).filter(Attendance.status == "absent").first()
    if absent:
        absent.voided = True  # they came after all
    scheduled = any(s.weekday == day.weekday() for s in child.slots)
    who = dropped_off_by or (guardian.name if guardian else None)
    row = Attendance(
        child_id=child.id, day=day, status="present", checked_in_at=now,
        in_by_user_id=user.id if user else None, in_by_guardian_id=guardian.id if guardian else None,
        dropped_off_by=who, note=note, unscheduled=not scheduled,
    )  # fmt: skip
    db.add(row)
    db.flush()
    if guardian is None:  # staff did it: tell the family (a parent's own tap needs no alert)
        push.notify_child(db, child, "checkin", now, f"att-in-{row.id}")
    return row


def check_out(
    db: Session, child: Child, now: dt.datetime, *, user: User | None = None,
    guardian: Guardian | None = None, pickup_kind: str | None = None, pickup_id: int | None = None,
    other_name: str | None = None, reason: str | None = None, manager: bool = False,
) -> Attendance:  # fmt: skip
    day = tc.local_date(db, now)
    visit = open_visit(db, child.id, day) or (
        db.query(Attendance)
        .filter(Attendance.child_id == child.id, Attendance.voided.is_(False), Attendance.status == "present", Attendance.checked_out_at.is_(None))
        .order_by(Attendance.id.desc())
        .first()
    )  # fmt: skip
    if visit is None:
        raise AttendanceError("this child is not checked in")
    name: str
    kind: str
    if guardian is not None:
        link = (
            db.query(ChildGuardian)
            .filter_by(child_id=child.id, guardian_id=guardian.id, active=True)
            .one_or_none()
        )
        if link is None or not link.can_pickup:
            raise AttendanceError("this parent may not pick up this child")
        name, kind = guardian.name, "guardian"
        visit.out_by_guardian_id = guardian.id
    elif pickup_kind == "guardian":
        g = db.get(Guardian, pickup_id or 0)
        link = (
            db.query(ChildGuardian)
            .filter_by(child_id=child.id, guardian_id=g.id if g else 0, active=True)
            .one_or_none()
        )
        if g is None or link is None or not link.can_pickup or not g.active:
            raise AttendanceError("that person is not on this child's pickup list")
        name, kind = g.name, "guardian"
        visit.out_by_guardian_id = g.id
    elif pickup_kind == "authorized":
        a = db.get(AuthorizedPickup, pickup_id or 0)
        if a is None or a.child_id != child.id or not a.active:
            raise AttendanceError("that person is not on this child's pickup list")
        if a.valid_on is not None and a.valid_on != tc.local_date(db, now):
            raise AttendanceError("that person was approved for a different day only")
        name, kind = a.name, "authorized"
    elif pickup_kind == "override":
        if not manager:
            raise AttendanceError(
                "only the director or office can release a child to someone not on the list"
            )
        if not other_name or not (reason and len(reason.strip()) >= 3):
            raise AttendanceError("enter the person's name and the reason")
        name, kind = other_name.strip(), "override"
        visit.note = (
            (visit.note + " | ") if visit.note else ""
        ) + f"Released to a person not on the list: {reason.strip()}"[:250]
    else:
        raise AttendanceError("choose who is picking the child up")
    visit.checked_out_at = now
    visit.out_by_user_id = user.id if user else None
    visit.picked_up_by = name
    visit.pickup_kind = kind
    if guardian is None:
        push.notify_child(db, child, "checkin", now, f"att-out-{visit.id}")
    return visit


def mark_absent(
    db: Session, child: Child, now: dt.datetime, user: User, reason: str | None
) -> Attendance:
    day = tc.local_date(db, now)
    if not _enrolled_on(child, day):
        raise AttendanceError("this child is not enrolled today")
    if _live(db, child.id, day).filter(Attendance.status == "present").first():
        raise AttendanceError(
            "this child already came in today; check them out or void the check-in"
        )
    if _live(db, child.id, day).filter(Attendance.status == "absent").first():
        raise AttendanceError("already marked absent")
    row = Attendance(
        child_id=child.id, day=day, status="absent", in_by_user_id=user.id, note=(reason or None)
    )
    db.add(row)
    db.flush()
    return row


def void(db: Session, row: Attendance, reason: str) -> None:
    if row.voided:
        raise AttendanceError("already voided")
    if len(reason.strip()) < 3:
        raise AttendanceError("enter a reason")
    row.voided = True
    row.note = ((row.note + " | ") if row.note else "") + f"Voided: {reason.strip()}"[:250]


def board(db: Session, now: dt.datetime) -> dict:
    day = tc.local_date(db, now)
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    names = {r.id: r.name for r in db.query(Room)}
    health = {h.child_id: h for h in db.query(ChildHealth)}
    visits: dict[int, list[Attendance]] = {}
    for a in (
        db.query(Attendance)
        .filter(Attendance.day == day, Attendance.voided.is_(False))
        .order_by(Attendance.id)
    ):
        visits.setdefault(a.child_id, []).append(a)
    stale = {
        a.child_id: a for a in db.query(Attendance).filter(
            Attendance.day < day, Attendance.voided.is_(False), Attendance.status == "present", Attendance.checked_out_at.is_(None)
        )
    }  # fmt: skip
    rows = []
    reported = family_desk.reported_on(db, day)
    for c in db.query(Child).filter_by(active=True).order_by(Child.name):
        pl = req.placement(rooms, c, day, cfg)
        slot = next((s for s in c.slots if s.weekday == day.weekday()), None)
        vs = visits.get(c.id, [])
        if pl is None and not vs and c.id not in stale:
            continue
        if slot is None and not vs and c.id not in stale:
            continue
        last = vs[-1] if vs else None
        family_note = None
        if last is None and c.id in reported:
            status = "absent"
            family_note = "Reported by family" + (f": {reported[c.id]}" if reported[c.id] else "")
        elif last is None:
            status = "expected"
        elif last.status == "absent":
            status = "absent"
        elif last.checked_out_at is None:
            status = "here"
        else:
            status = "left"
        h = health.get(c.id)
        alert = []
        if h:
            if h.allergies:
                alert.append("allergy")
            if h.medications:
                alert.append("medication")
            if h.dietary:
                alert.append("diet")
        rows.append({
            "child_id": c.id, "name": c.name,
            "room_id": pl.room_id if pl else None, "room": names.get(pl.room_id) if pl else None,
            "start": slot.start_time.strftime("%H:%M") if slot else None,
            "end": slot.end_time.strftime("%H:%M") if slot else None,
            "status": status, "visit_id": last.id if last else None,
            "checked_in_at": last.checked_in_at if last else None,
            "checked_out_at": last.checked_out_at if last else None,
            "dropped_off_by": last.dropped_off_by if last else None,
            "picked_up_by": last.picked_up_by if last else None,
            "note": last.note if last else family_note,
            "unscheduled": bool(last.unscheduled) if last else False,
            "left_over_from": stale[c.id].day if c.id in stale else None,
            "safety_alert": alert,
        })  # fmt: skip
    counts: dict[str, dict] = {}
    for r in rows:
        k = str(r["room"] or "No room")
        d = counts.setdefault(k, {"expected": 0, "here": 0, "left": 0, "absent": 0})
        d["expected" if r["status"] == "expected" else r["status"]] += 1
    return {"day": day, "children": rows, "rooms": counts}


def here_now(db: Session, now: dt.datetime) -> dict[int, int]:
    """Children actually checked in right now, by room id."""
    day = tc.local_date(db, now)
    cfg = req.settings_cfg(db)
    rooms = req.ordered_rooms(db)
    out: dict[int, int] = {}
    open_rows = db.query(Attendance).filter(
        Attendance.day == day, Attendance.voided.is_(False), Attendance.status == "present", Attendance.checked_out_at.is_(None)
    )  # fmt: skip
    for a in open_rows:
        c = db.get(Child, a.child_id)
        pl = req.placement(rooms, c, day, cfg) if c else None
        if pl:
            out[pl.room_id] = out.get(pl.room_id, 0) + 1
    return out


def parent_status(db: Session, child: Child, now: dt.datetime) -> dict:
    day = tc.local_date(db, now)
    vs = _live(db, child.id, day).order_by(Attendance.id).all()
    last = vs[-1] if vs else None
    if last is None and child.id in family_desk.reported_on(db, day):
        status = "absent"
    elif last is None:
        status = "not_here_yet"
    elif last.status == "absent":
        status = "absent"
    elif last.checked_out_at is None:
        status = "here"
    else:
        status = "picked_up"
    return {
        "status": status,
        "checked_in_at": last.checked_in_at if last else None,
        "checked_out_at": last.checked_out_at if last else None,
        "picked_up_by": last.picked_up_by if last else None,
    }
