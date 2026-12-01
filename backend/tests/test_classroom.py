"""Phase 6: classroom routines, fair assignment, tick-off, board, daily summary."""

import datetime as dt

import pytest

from app.models import (
    ClosedDay,
    Message,
    MessageTemplate,
    Role,
    Room,
    RoutineTask,
    Schedule,
    Shift,
    StaffProfile,
    TaskAssignment,
    User,
)
from app.security import hash_password
from app.services import classroom
from tests.conftest import PASSWORD

MON = dt.date(2026, 12, 7)


def at(day: dt.date, hh: int, mm: int = 0) -> dt.datetime:
    """A local (Coralville, UTC-6 in winter) time as UTC."""
    return dt.datetime.combine(day, dt.time(hh, mm), tzinfo=dt.UTC) + dt.timedelta(hours=6)


def _staff(db, name, title="lead_teacher", role=Role.TEACHER):
    u = User(email=f"{name.lower()}@demo.example", name=name, role=role, password_hash=hash_password(PASSWORD))  # fmt: skip
    db.add(u)
    db.flush()
    db.add(StaffProfile(user_id=u.id, job_title=title))
    return u


def _shift(db, sched, user, room, day=MON, start=(6, 30), end=(15, 0), brk=None):
    db.add(
        Shift(
            schedule_id=sched.id, user_id=user.id, date=day, room_id=room.id,
            start_time=dt.time(*start), end_time=dt.time(*end), paid_hours=8,
            break_start=dt.time(*brk[0]) if brk else None,
            break_end=dt.time(*brk[1]) if brk else None,
        )
    )  # fmt: skip


@pytest.fixture()
def world(db):
    toddler = db.query(Room).filter_by(name="Toddler").one()
    sched = Schedule(week_start=MON, status="published")
    db.add(sched)
    db.flush()
    people = {n: _staff(db, n) for n in ("Ann", "Bea", "Cal")}
    people["Flo"] = _staff(db, "Flo", title="floater")
    for u in people.values():
        _shift(db, sched, u, toddler, end=(17, 0))
    db.commit()
    return db, toddler, sched, people


def rows(db, name, day=MON):
    t = db.query(RoutineTask).filter(RoutineTask.name == name).join(Room).filter(Room.name == "Toddler").one()  # fmt: skip
    return t, sorted(db.query(TaskAssignment).filter_by(task_id=t.id, date=day), key=lambda a: a.part)  # fmt: skip


def test_sample_routines_exist_for_every_room_and_start_unconfirmed(db):
    for name in ("Infant", "Toddler", "Preschool"):
        tasks = db.query(RoutineTask).join(Room).filter(Room.name == name).all()
        assert len(tasks) >= 10 and not any(t.confirmed for t in tasks)
    diapers = db.query(RoutineTask).join(Room).filter(Room.name == "Toddler", RoutineTask.name.like("Diaper%")).all()  # fmt: skip
    assert sorted(t.time_of_day.strftime("%H:%M") for t in diapers) == ["09:00", "11:00", "13:00"]
    assert {t.parts for t in diapers} == {3}


def test_three_diaper_sets_go_to_three_different_teachers_and_not_the_floater(world):
    db, *_ = world
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Diaper changes (morning)")
    assert [a.part for a in parts] == [1, 2, 3]
    assert len({a.user_id for a in parts}) == 3
    assert "Flo" not in {a.user.name for a in parts}
    assert all(a.flag is None for a in parts)


def test_generation_is_repeatable_and_creates_nothing_new(world):
    db, *_ = world
    first = classroom.generate_day(db, MON)
    ids = {a.id: a.user_id for a in db.query(TaskAssignment)}
    second = classroom.generate_day(db, MON)
    assert first["created"] > 0 and second == {"created": 0, "reassigned": 0, "open_day": True}
    assert ids == {a.id: a.user_id for a in db.query(TaskAssignment)}


def test_nothing_is_assigned_without_a_published_schedule_or_on_a_closed_day(world):
    db, _, sched, _ = world
    sched.status = "draft"
    db.commit()
    assert classroom.generate_day(db, MON)["created"] == 0
    sched.status = "published"
    db.add(ClosedDay(date=MON, reason="holiday"))
    db.commit()
    assert classroom.generate_day(db, MON)["created"] == 0
    assert db.query(TaskAssignment).count() == 0


def test_a_teacher_on_break_or_outside_her_shift_gets_no_task(world):
    db, toddler, sched, people = world
    shift = db.query(Shift).filter_by(user_id=people["Ann"].id).one()
    shift.break_start, shift.break_end = dt.time(12, 0), dt.time(12, 30)
    db.query(Shift).filter_by(user_id=people["Bea"].id).one().end_time = dt.time(12, 0)
    db.commit()
    classroom.generate_day(db, MON)
    _, nap = rows(db, "Nap-time preparation")  # 12:15: Ann on break, Bea gone
    assert nap[0].user.name == "Cal"


def test_fewer_teachers_than_parts_doubles_up_and_no_teacher_is_flagged(world):
    db, toddler, sched, people = world
    for n in ("Bea", "Cal"):
        db.query(Shift).filter_by(user_id=people[n].id).one().status = "called_out"
    db.commit()
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Diaper changes (morning)")
    assert {a.user.name for a in parts} == {"Ann"}
    assert [a.flag for a in parts] == ["doubled_up"] * 3
    db.query(Shift).filter_by(user_id=people["Ann"].id).one().status = "called_out"
    db.commit()
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Diaper changes (morning)")
    assert all(a.user_id is None and a.flag == "no_teacher" for a in parts)
    board = classroom.day_board(db, MON, at(MON, 18))
    assert board["totals"]["unstaffed"] > 0


def test_single_tasks_rotate_so_everyone_shares_the_work(world):
    db, *_ = world
    for d in range(10):  # ten consecutive open days
        day = MON + dt.timedelta(days=d + (2 * (d // 5)))
        sched = db.query(Schedule).filter_by(week_start=day - dt.timedelta(days=day.weekday())).first()  # fmt: skip
        if sched is None:
            sched = Schedule(week_start=day - dt.timedelta(days=day.weekday()), status="published")
            db.add(sched)
            db.flush()
        for u in db.query(User).filter(User.email.in_(["ann@demo.example", "bea@demo.example", "cal@demo.example"])):  # fmt: skip
            if not db.query(Shift).filter_by(user_id=u.id, date=day).first():
                _shift(db, sched, u, db.query(Room).filter_by(name="Toddler").one(), day=day, end=(17, 0))  # fmt: skip
        db.commit()
        classroom.generate_day(db, day)
    task = db.query(RoutineTask).filter_by(name="Lunch clean-up").join(Room).filter(Room.name == "Toddler").one()  # fmt: skip
    counts: dict[int, int] = {}
    for a in db.query(TaskAssignment).filter_by(task_id=task.id):
        counts[a.user_id] = counts.get(a.user_id, 0) + 1
    assert sorted(counts.values()) in ([3, 3, 4], [3, 3, 4][::-1]) and len(counts) == 3


def test_a_call_out_moves_unfinished_tasks_but_keeps_finished_ones(world):
    db, _, _, people = world
    classroom.generate_day(db, MON)
    t, parts = rows(db, "Lunch clean-up")
    owner = parts[0].user
    done_t, done_parts = rows(db, "Diaper changes (morning)")
    mine = next(a for a in done_parts if a.user_id == owner.id)
    classroom.mark_done(db, mine.id, owner, "all good", at(MON, 9, 5))
    db.query(Shift).filter_by(user_id=owner.id).one().status = "called_out"
    db.commit()
    result = classroom.generate_day(db, MON)
    db.refresh(parts[0])
    assert result["reassigned"] > 0 and parts[0].user_id != owner.id
    db.refresh(mine)
    assert mine.user_id == owner.id and mine.done_at is not None


def test_ticking_records_who_and_when_and_only_the_owner_or_a_manager_can(world):
    db, _, _, people = world
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Lunch clean-up")
    a = parts[0]
    other = next(u for n, u in people.items() if u.id != a.user_id and n != "Flo")
    with pytest.raises(classroom.TaskForbidden):
        classroom.mark_done(db, a.id, other, None, at(MON, 12))
    row = classroom.mark_done(db, a.id, a.user, "wiped tables", at(MON, 12))
    assert (
        row["status"] == "done" and row["done_by"] == a.user.name and row["note"] == "wiped tables"
    )
    assert row["done_at"].hour == 12
    with pytest.raises(classroom.TaskForbidden):
        classroom.undo(db, a.id, other, at(MON, 12, 5))
    director = db.query(User).filter_by(role=Role.DIRECTOR).first()
    assert classroom.undo(db, a.id, director, at(MON, 12, 5))["status"] != "done"


def test_a_task_for_a_later_day_cannot_be_ticked_early(world):
    db, _, _, people = world
    classroom.generate_day(db, MON)
    a = db.query(TaskAssignment).filter(TaskAssignment.user_id.isnot(None)).first()
    with pytest.raises(classroom.TaskError):
        classroom.mark_done(db, a.id, a.user, None, at(MON - dt.timedelta(days=1), 12))


def test_status_moves_from_upcoming_to_due_to_overdue_after_the_grace_period(world):
    db, *_ = world
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Lunch clean-up")  # 11:45
    a = parts[0]
    assert classroom.status_of(db, a, at(MON, 11, 30)) == "upcoming"
    assert classroom.status_of(db, a, at(MON, 11, 50)) == "due"
    assert classroom.status_of(db, a, at(MON, 12, 14)) == "due"
    assert classroom.status_of(db, a, at(MON, 12, 15)) == "overdue"


def test_a_teacher_can_take_over_a_task_only_if_scheduled_in_the_room(world):
    db, toddler, sched, people = world
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Lunch clean-up")
    a = parts[0]
    taker = next(u for n, u in people.items() if u.id != a.user_id and n != "Flo")
    assert classroom.take(db, a.id, taker, at(MON, 11, 50))["user_id"] == taker.id
    outsider = _staff(db, "Zed")
    db.commit()
    with pytest.raises(classroom.TaskForbidden):
        classroom.take(db, a.id, outsider, at(MON, 11, 50))
    classroom.generate_day(db, MON)
    db.refresh(a)
    assert a.user_id == taker.id  # a hand-over is kept when the day is refreshed


def test_manager_reassign_is_kept_and_flags_someone_not_in_the_room(world):
    db, *_ = world
    classroom.generate_day(db, MON)
    _, parts = rows(db, "Lunch clean-up")
    director = db.query(User).filter_by(role=Role.DIRECTOR).first()
    flo = db.query(User).filter_by(name="Flo").one()
    outsider = _staff(db, "Zed")
    db.commit()
    assert (
        classroom.reassign(db, parts[0].id, flo.id, director, at(MON, 9))["flag"] == "not_in_room"
    )
    row = classroom.reassign(db, parts[0].id, outsider.id, director, at(MON, 9))
    assert row["flag"] == "not_in_room" and row["assigned_by"] == "manager"
    classroom.generate_day(db, MON)
    db.refresh(parts[0])
    assert parts[0].user_id == outsider.id


def test_daily_summary_is_queued_once_after_the_summary_time_and_lists_missed_tasks(world):
    db, *_ = world
    for t in db.query(MessageTemplate).filter_by(key="daily_task_summary"):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    assert classroom.run_classroom(db, at(MON, 17, 0))["summary_queued"] == 0  # too early
    first = classroom.run_classroom(db, at(MON, 18, 31))
    again = classroom.run_classroom(db, at(MON, 18, 40))
    assert first["summary_queued"] >= 1 and again["summary_queued"] == 0
    msg = db.query(Message).filter(Message.idempotency_key.like("task-summary-%")).first()
    assert "NOT DONE" in msg.body and "Toddler" in msg.body
    assert "Classroom tasks for Monday, December 7, 2026" in msg.subject


def test_summary_has_no_missed_line_when_everything_is_done(world):
    db, *_ = world
    for shift in db.query(Shift):
        shift.end_time = dt.time(18, 0)
    db.commit()
    classroom.generate_day(db, MON)
    for a in db.query(TaskAssignment).filter(TaskAssignment.user_id.isnot(None)):
        classroom.mark_done(db, a.id, a.user, None, at(MON, 17, 45))
    text = classroom.summary_text(db, MON, at(MON, 18, 30))
    assert "NOT DONE" not in text and "16 of 16 done" in text


# ------------------------------------------------------------------ API and permissions
def test_teacher_sees_only_her_tasks_and_cannot_open_the_board(world, as_user):
    db, *_ = world
    ann = as_user("ann@demo.example")
    me = ann.get(f"/api/tasks/me?date={MON}").json()
    assert me["total"] >= 5 and all(t["user_id"] is not None for t in me["tasks"])
    assert {t["user"] for t in me["tasks"]} == {"Ann"}
    assert ann.get("/api/tasks/board").status_code == 403
    assert ann.get("/api/tasks/routines").status_code == 403
    assert ann.post("/api/tasks/routines/confirm-room/1").status_code == 403


def test_teacher_ticks_through_the_api_and_the_board_shows_it(world, as_user):
    db, *_ = world
    ann = as_user("ann@demo.example")
    first = ann.get(f"/api/tasks/me?date={MON}").json()["tasks"][0]
    # the API uses today's real date, so tick through the service-level time for MON
    classroom.mark_done(db, first["id"], db.query(User).filter_by(name="Ann").one(), "ok", at(MON, 12))  # fmt: skip
    director = as_user("director@demo.example")
    board = director.get(f"/api/tasks/board?date={MON}").json()
    assert board["totals"]["done"] == 1
    toddler = next(r for r in board["rooms"] if r["room"] == "Toddler")
    done = [t for t in toddler["tasks"] if t["status"] == "done"]
    assert done[0]["done_by"] == "Ann" and done[0]["note"] == "ok"


def test_routine_editor_office_edit_needs_director_confirmation_again(world, as_user):
    db, toddler, *_ = world
    office = as_user("office@demo.example")
    director = as_user("director@demo.example")
    body = {"room_id": toddler.id, "name": "Wash cups", "time_of_day": "10:15", "parts": 2, "part_label": "set"}  # fmt: skip
    created = director.post("/api/tasks/routines", json=body)
    assert created.status_code == 201 and created.json()["confirmed"] is True
    tid = created.json()["id"]
    edited = office.put(f"/api/tasks/routines/{tid}", json={**body, "time_of_day": "10:30"})
    assert edited.status_code == 200 and edited.json()["confirmed"] is False
    assert office.post(f"/api/tasks/routines/{tid}/confirm").status_code == 403
    assert director.post(f"/api/tasks/routines/{tid}/confirm").json()["confirmed"] is True
    assert director.post("/api/tasks/routines", json={**body, "time_of_day": "25:00"}).status_code == 422  # fmt: skip
    assert director.post(f"/api/tasks/routines/confirm-room/{toddler.id}").json()["confirmed"] >= 10


def test_deleting_a_task_with_history_only_switches_it_off(world, as_user):
    db, *_ = world
    classroom.generate_day(db, MON)
    task = db.query(RoutineTask).filter_by(name="Snack clean-up").one()
    director = as_user("director@demo.example")
    assert director.delete(f"/api/tasks/routines/{task.id}").status_code == 204
    db.refresh(task)
    assert task.active is False and db.get(RoutineTask, task.id) is not None


def test_changing_parts_and_time_is_applied_to_the_days_assignments(world, as_user):
    db, toddler, *_ = world
    classroom.generate_day(db, MON)
    task, _ = rows(db, "Diaper changes (morning)")
    director = as_user("director@demo.example")
    director.put(
        f"/api/tasks/routines/{task.id}",
        json={"room_id": toddler.id, "name": task.name, "time_of_day": "09:00", "parts": 2},
    )
    _, parts = rows(db, "Diaper changes (morning)", day=dt.date.today())
    # today's assignments depend on a published schedule for today; the Monday rows are untouched
    _, monday = rows(db, "Diaper changes (morning)")
    assert len(monday) == 3 and parts == []
    classroom.generate_day(db, MON)
    _, monday = rows(db, "Diaper changes (morning)")
    assert len(monday) == 2


def test_attention_counts_overdue_for_the_dashboard(world):
    db, *_ = world
    classroom.generate_day(db, MON)
    info = classroom.attention(db, MON, at(MON, 12, 45))
    assert info["overdue"] > 0 and info["items"][0]["status"] == "overdue"
