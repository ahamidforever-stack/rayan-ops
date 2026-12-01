"""Phase 6: classroom routines. Assign each task to the room's own teachers, share the work
fairly, and record who did what and when.

Eligibility: a person gets a task part only if she holds a published, not-called-out shift in
that task's room at the task's time (breaks excluded) and her job title is in the setting
task_eligible_titles. The same inputs always give the same assignment; manual changes are kept.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter

from sqlalchemy.orm import Session

from ..models import (
    Message,
    Role,
    RoutineTask,
    Schedule,
    Shift,
    StaffProfile,
    TaskAssignment,
    User,
)
from . import audit
from . import requirements as req
from . import timeclock as tc
from .settings_service import get_setting


class TaskError(Exception):
    status_code = 400


class TaskNotFound(TaskError):
    status_code = 404


class TaskForbidden(TaskError):
    status_code = 403


# ---------------------------------------------------------------- eligibility
def eligible_titles(db: Session) -> set[str]:
    return set(get_setting(db, "task_eligible_titles") or [])


def _titles(db: Session, user_ids: set[int]) -> dict[int, str]:
    rows = db.query(StaffProfile).filter(StaffProfile.user_id.in_(user_ids or {0})).all()
    return {p.user_id: p.job_title for p in rows}


def _on_break(s: Shift, at: dt.time) -> bool:
    return bool(s.break_start and s.break_end and s.break_start <= at < s.break_end)


def eligible_users(db: Session, room_id: int, day: dt.date, at: dt.time) -> list[User]:
    """Teachers scheduled in the room at that time, in a stable order."""
    shifts = (
        db.query(Shift)
        .join(Schedule)
        .filter(
            Schedule.status == "published",
            Shift.date == day,
            Shift.room_id == room_id,
            Shift.status == "scheduled",
        )
        .all()
    )
    on = [s for s in shifts if s.start_time <= at < s.end_time and not _on_break(s, at)]
    titles = _titles(db, {s.user_id for s in on})
    allowed = eligible_titles(db)
    seen: dict[int, User] = {}
    for s in on:
        if s.user.active and titles.get(s.user_id) in allowed:
            seen[s.user_id] = s.user
    return sorted(seen.values(), key=lambda u: u.id)


def _has_published_schedule(db: Session, day: dt.date) -> bool:
    return (
        db.query(Shift)
        .join(Schedule)
        .filter(Schedule.status == "published", Shift.date == day)
        .first()
        is not None
    )


# ---------------------------------------------------------------- generation
def generate_day(db: Session, day: dt.date) -> dict:
    """Create or refresh the day's assignments. Safe to run any number of times."""
    if not req.is_open_day(db, day) or not _has_published_schedule(db, day):
        return {"created": 0, "reassigned": 0, "open_day": req.is_open_day(db, day)}
    window = int(get_setting(db, "task_rotation_days"))
    since = day - dt.timedelta(days=window)
    past = (
        db.query(TaskAssignment)
        .filter(
            TaskAssignment.date >= since,
            TaskAssignment.date < day,
            TaskAssignment.user_id.isnot(None),
        )
        .all()
    )
    history: Counter[tuple[int, int]] = Counter((a.task_id, a.user_id) for a in past if a.user_id)
    today_load: Counter[int] = Counter()
    a: TaskAssignment | None
    existing: dict[tuple[int, int], TaskAssignment] = {}
    for a in db.query(TaskAssignment).filter_by(date=day):
        existing[(a.task_id, a.part)] = a
        if a.user_id:
            today_load[a.user_id] += 1
    created = reassigned = 0
    tasks = (
        db.query(RoutineTask)
        .order_by(RoutineTask.room_id, RoutineTask.time_of_day, RoutineTask.sort_order)
        .all()
    )
    # a room nobody was scheduled in all day is not in use, so it has no tasks to do
    in_use = {
        r
        for (r,) in db.query(Shift.room_id)
        .join(Schedule)
        .filter(Schedule.status == "published", Shift.date == day, Shift.room_id.isnot(None))
        .distinct()
    }
    live_ids = {t.id for t in tasks if t.active and t.room_id in in_use}
    # drop undone rows of removed or switched-off tasks and of parts that no longer exist
    for (task_id, part), a in list(existing.items()):
        task = next((t for t in tasks if t.id == task_id), None)
        if a.done_at is None and (task_id not in live_ids or (task and part > task.parts)):
            db.delete(a)
            del existing[(task_id, part)]
    for task in (t for t in tasks if t.id in live_ids):
        elig = eligible_users(db, task.room_id, day, task.time_of_day)
        elig_ids = {u.id for u in elig}
        holders: Counter[int] = Counter()
        pending: list[int] = []
        for part in range(1, task.parts + 1):
            a = existing.get((task.id, part))
            if a is None:
                pending.append(part)
                continue
            if a.done_at is not None:
                if a.user_id:
                    holders[a.user_id] += 1
                continue
            if a.assigned_by in ("manager", "teacher"):
                a.flag = None if a.user_id in elig_ids else "not_in_room"
                if a.user_id:
                    holders[a.user_id] += 1
                continue
            if a.user_id in elig_ids:
                holders[a.user_id] += 1
                continue
            pending.append(part)  # her shift changed or she called out: reassign
        for part in pending:
            a = existing.get((task.id, part))
            chosen = _pick(elig, holders, history, today_load, task, day)
            before = a.user_id if a else None
            if a is None:
                a = TaskAssignment(task_id=task.id, date=day, part=part)
                db.add(a)
                existing[(task.id, part)] = a
                created += 1
            elif before != (chosen.id if chosen else None):
                reassigned += 1
            a.user_id = chosen.id if chosen else None
            a.assigned_by = "system"
            if chosen is None:
                a.flag = "no_teacher"
            else:
                a.flag = "doubled_up" if holders[chosen.id] else None
                holders[chosen.id] += 1
                history[(task.id, chosen.id)] += 1
                today_load[chosen.id] += 1
        for part in range(1, task.parts + 1):
            a = existing.get((task.id, part))
            if a and a.assigned_by == "system" and a.done_at is None and a.user_id:
                a.flag = "doubled_up" if holders[a.user_id] > 1 else None
    db.commit()
    return {"created": created, "reassigned": reassigned, "open_day": True}


def _pick(
    elig: list[User],
    holders: Counter[int],
    history: Counter[tuple[int, int]],
    today_load: Counter[int],
    task: RoutineTask,
    day: dt.date,
) -> User | None:
    """Someone who has no part of this task yet, then whoever has done it least lately."""
    if not elig:
        return None
    shift = day.toordinal() % len(elig)

    def key(u: User) -> tuple[int, int, int, int]:
        rotate = (elig.index(u) - shift) % len(elig)
        return (holders[u.id], history[(task.id, u.id)], today_load[u.id], rotate)

    return min(elig, key=key)


# ---------------------------------------------------------------- status and views
def _due(db: Session, a: TaskAssignment) -> dt.datetime:
    return dt.datetime.combine(a.date, a.task.time_of_day, tzinfo=tc.tz(db))


def status_of(db: Session, a: TaskAssignment, now: dt.datetime) -> str:
    if a.done_at is not None:
        return "done"
    if a.user_id is None:
        return "unstaffed"
    due = _due(db, a)
    if now >= due + dt.timedelta(minutes=int(get_setting(db, "task_overdue_minutes"))):
        return "overdue"
    return "due" if now >= due else "upcoming"


def _label(task: RoutineTask, part: int) -> str | None:
    if task.parts <= 1:
        return None
    return f"{(task.part_label or 'part').capitalize()} {part} of {task.parts}"


def _row(db: Session, a: TaskAssignment, now: dt.datetime) -> dict:
    zone = tc.tz(db)
    return {
        "id": a.id, "date": a.date, "task_id": a.task_id, "task": a.task.name,
        "room": a.task.room.name, "room_id": a.task.room_id, "time": a.task.time_of_day.strftime("%H:%M"),
        "part": a.part, "part_label": _label(a.task, a.part), "notes": a.task.notes,
        "user_id": a.user_id, "user": a.user.name if a.user else None,
        "assigned_by": a.assigned_by, "flag": a.flag, "status": status_of(db, a, now),
        "done_at": a.done_at.astimezone(zone) if a.done_at else None,
        "done_by": a.done_by.name if a.done_by else None, "note": a.note,
        "confirmed": a.task.confirmed,
    }  # fmt: skip


def _day_rows(db: Session, day: dt.date) -> list[TaskAssignment]:
    rows = db.query(TaskAssignment).filter_by(date=day).all()
    return sorted(
        rows, key=lambda a: (a.task.time_of_day, a.task.room.sort_order, a.task_id, a.part)
    )


def day_board(db: Session, day: dt.date, now: dt.datetime) -> dict:
    generate_day(db, day)
    rows = [_row(db, a, now) for a in _day_rows(db, day)]
    counts = Counter(r["status"] for r in rows)
    rooms = []
    for room in req.ordered_rooms(db):
        mine = [r for r in rows if r["room_id"] == room.id]
        if mine:
            rooms.append({
                "room": room.name, "total": len(mine),
                "done": sum(1 for r in mine if r["status"] == "done"), "tasks": mine,
            })  # fmt: skip
    return {
        "date": day, "open_day": req.is_open_day(db, day), "published": _has_published_schedule(db, day),
        "totals": {"total": len(rows), "done": counts["done"], "overdue": counts["overdue"],
                   "unstaffed": counts["unstaffed"], "upcoming": counts["upcoming"] + counts["due"]},
        "overdue_minutes": int(get_setting(db, "task_overdue_minutes")), "rooms": rooms,
    }  # fmt: skip


def my_day(db: Session, user: User, day: dt.date, now: dt.datetime) -> dict:
    generate_day(db, day)
    rows = [_row(db, a, now) for a in _day_rows(db, day) if a.user_id == user.id]
    return {
        "date": day, "tasks": rows,
        "done": sum(1 for r in rows if r["status"] == "done"), "total": len(rows),
    }  # fmt: skip


def attention(db: Session, day: dt.date, now: dt.datetime) -> dict:
    """For the dashboard: overdue and unstaffed tasks right now (does not create anything)."""
    rows = [_row(db, a, now) for a in _day_rows(db, day)]
    bad = sorted(
        (r for r in rows if r["status"] in ("overdue", "unstaffed")),
        key=lambda r: (r["status"] != "overdue", r["time"]),
    )
    return {"overdue": sum(r["status"] == "overdue" for r in bad),
            "unstaffed": sum(r["status"] == "unstaffed" for r in bad), "items": bad[:10]}  # fmt: skip


# ---------------------------------------------------------------- actions
def _get(db: Session, assignment_id: int) -> TaskAssignment:
    a = db.get(TaskAssignment, assignment_id)
    if a is None:
        raise TaskNotFound("task not found")
    return a


def mark_done(db: Session, assignment_id: int, actor: User, note: str | None, now: dt.datetime) -> dict:  # fmt: skip
    a = _get(db, assignment_id)
    is_manager = actor.role in Role.MANAGERS
    if a.user_id != actor.id and not is_manager:
        raise TaskForbidden("this task belongs to someone else")
    if a.date > now.astimezone(tc.tz(db)).date():
        raise TaskError("this task is for a later day")
    if a.done_at is None:
        a.done_at, a.done_by_id = now, actor.id
        if a.user_id is None:
            a.user_id = actor.id  # an unstaffed task done by a manager belongs to the manager
    a.note = note or a.note or None
    audit.log(db, actor, "task_done", "task_assignment", a.id, None, {"task": a.task.name})
    db.commit()
    return _row(db, a, now)


def undo(db: Session, assignment_id: int, actor: User, now: dt.datetime) -> dict:
    a = _get(db, assignment_id)
    if actor.role not in Role.MANAGERS:
        if a.user_id != actor.id:
            raise TaskForbidden("this task belongs to someone else")
        if a.date != now.astimezone(tc.tz(db)).date():
            raise TaskForbidden("only today's tasks can be un-ticked")
    a.done_at = a.done_by_id = None
    audit.log(db, actor, "task_undone", "task_assignment", a.id)
    db.commit()
    return _row(db, a, now)


def reassign(db: Session, assignment_id: int, user_id: int | None, actor: User, now: dt.datetime) -> dict:  # fmt: skip
    a = _get(db, assignment_id)
    if a.done_at is not None:
        raise TaskError("a finished task cannot be reassigned; un-tick it first")
    before = a.user_id
    if user_id is None:
        a.user_id, a.assigned_by, a.flag = None, "system", None
        db.flush()
        generate_day(db, a.date)
    else:
        target = db.get(User, user_id)
        if target is None or not target.active or target.role in (Role.COOK,):
            raise TaskError("pick an active staff member")
        a.user_id, a.assigned_by = user_id, "manager"
        elig = {u.id for u in eligible_users(db, a.task.room_id, a.date, a.task.time_of_day)}
        a.flag = None if user_id in elig else "not_in_room"
    audit.log(
        db, actor, "task_reassigned", "task_assignment", a.id, {"user": before}, {"user": user_id}
    )
    db.commit()
    return _row(db, a, now)


def take(db: Session, assignment_id: int, actor: User, now: dt.datetime) -> dict:
    """A teacher in the room does a task that was given to someone else."""
    a = _get(db, assignment_id)
    if a.done_at is not None:
        raise TaskError("this task is already done")
    elig = {u.id for u in eligible_users(db, a.task.room_id, a.date, a.task.time_of_day)}
    if actor.id not in elig:
        raise TaskForbidden("you are not scheduled in this room at that time")
    before = a.user_id
    a.user_id, a.assigned_by, a.flag = actor.id, "teacher", None
    audit.log(
        db, actor, "task_taken", "task_assignment", a.id, {"user": before}, {"user": actor.id}
    )
    db.commit()
    return _row(db, a, now)


# ---------------------------------------------------------------- daily summary
def summary_text(db: Session, day: dt.date, now: dt.datetime) -> str:
    board = day_board(db, day, now)
    lines = []
    for room in board["rooms"]:
        lines.append(f"{room['room']}: {room['done']} of {room['total']} done")
        for t in room["tasks"]:
            if t["status"] in ("overdue", "unstaffed", "due", "upcoming"):
                who = t["user"] or "nobody scheduled"
                part = f" ({t['part_label']})" if t["part_label"] else ""
                lines.append(f"  - NOT DONE: {t['time']} {t['task']}{part}, {who}")
            elif t["note"]:
                lines.append(
                    f"  - Note on {t['task']} from {t['done_by'] or t['user']}: {t['note']}"
                )
    return "\n".join(lines) or "No classroom tasks were scheduled today."


def run_classroom(db: Session, now: dt.datetime) -> dict:
    """Worker step: refresh today's and the next open day's tasks, then send the daily summary."""
    from .followups import EmailRun, _users

    zone = tc.tz(db)
    local = now.astimezone(zone)
    today = local.date()
    generate_day(db, today)
    nxt = today + dt.timedelta(days=1)
    for _ in range(7):
        if req.is_open_day(db, nxt):
            break
        nxt += dt.timedelta(days=1)
    generate_day(db, nxt)
    sent = 0
    hh, mm = str(get_setting(db, "task_summary_time")).split(":")
    if (
        req.is_open_day(db, today)
        and _has_published_schedule(db, today)
        and local.time() >= dt.time(int(hh), int(mm))
    ):
        run = EmailRun(db, now)
        if (
            db.query(Message)
            .filter(Message.idempotency_key.like(f"task-summary-{today}-%"))
            .first()
        ):
            return {"summary_queued": 0}
        ctx = {
            "summary_date": today.strftime("%A, %B %d, %Y").replace(" 0", " "),
            "items": summary_text(db, today, now),
            "director_name": get_setting(db, "director_display_name"),
        }
        run.staff(
            _users(db, Role.DIRECTOR, Role.OFFICE), "daily_task_summary", f"task-summary-{today}",
            ctx, urgent=True,
        )  # fmt: skip
        sent = run.sent
        db.commit()
    return {"summary_queued": sent}
