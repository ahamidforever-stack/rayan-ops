# ruff: noqa: F811
"""Phase 14a: teacher phone app, today view. Fake data only."""

import datetime as dt

from app.models import Room, Schedule, Setting, Shift, User
from app.services import timeclock as tc
from tests.test_phase8 import world  # noqa: F401


def _today(db):
    from app.models import utcnow

    return utcnow().astimezone(tc.tz(db)).date()


def _publish_shift(db, email, status="published", shift_status="scheduled"):
    day = _today(db)
    monday = day - dt.timedelta(days=day.weekday())
    sch = db.query(Schedule).filter_by(week_start=monday).first()
    if sch is None:
        sch = Schedule(week_start=monday, status=status)
        db.add(sch)
        db.flush()
    room = db.query(Room).order_by(Room.id).first()
    user = db.query(User).filter_by(email=email).one()
    db.add(
        Shift(
            schedule_id=sch.id, user_id=user.id, date=day, start_time=dt.time(7),
            end_time=dt.time(15), room_id=room.id, paid_hours=8.0, status=shift_status,
        )
    )  # fmt: skip
    db.commit()
    return room.name


def test_teacher_sees_own_room_shift_and_counts_only(world):
    db = world["db"]
    room = _publish_shift(db, "teacher@demo.example")
    r = world["teacher"].get("/api/staff-app/today")
    assert r.status_code == 200
    d = r.json()
    assert d["my_rooms"] == [room]
    assert d["my_shifts"][0]["start"] == "07:00"
    assert d["idle_lock_minutes"] == 10
    assert "rooms" in d["ratio"]
    # counts only: no person names anywhere in the answer
    blob = r.text
    assert "Demo Child" not in blob and "teacher@demo.example" not in blob


def test_draft_schedule_and_called_out_shifts_are_not_shown(world):
    db = world["db"]
    _publish_shift(db, "teacher@demo.example", status="draft")
    assert world["teacher"].get("/api/staff-app/today").json()["my_shifts"] == []
    db.query(Shift).delete()
    db.query(Schedule).delete()
    db.commit()
    _publish_shift(db, "teacher@demo.example", shift_status="called_out")
    assert world["teacher"].get("/api/staff-app/today").json()["my_shifts"] == []


def test_other_teachers_shifts_are_not_in_my_view(world):
    db = world["db"]
    _publish_shift(db, "office@demo.example")
    assert world["teacher"].get("/api/staff-app/today").json()["my_shifts"] == []


def test_parents_and_signed_out_are_refused(world):
    assert world["pa"].get("/api/staff-app/today").status_code == 403
    from tests.conftest import Client

    assert Client(world["db"]).get("/api/staff-app/today").status_code == 401


def test_idle_lock_is_a_setting(world):
    db = world["db"]
    db.get(Setting, "staff_idle_lock_minutes").value = 3
    db.commit()
    assert world["teacher"].get("/api/staff-app/today").json()["idle_lock_minutes"] == 3
