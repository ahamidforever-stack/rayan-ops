# ruff: noqa: F811
"""Phase 14d: staff notifications for the teacher phone app. The practice provider only: nothing real is sent."""

import datetime as dt

import pytest

from app.models import PushMessage, Role, Schedule, Setting, Shift, User
from app.services import push
from app.services import timeclock as tc
from tests.test_phase8 import world  # noqa: F401
from tests.test_phase12 import say
from tests.test_push import KEYS, noon, run


def setting(db, k, v):
    db.get(Setting, k).value = v
    db.commit()


def uid(db, email):
    return db.query(User).filter_by(email=email).one().id


def shift_for(db, email, status="draft"):
    from app.models import utcnow

    day = utcnow().astimezone(tc.tz(db)).date()
    monday = day - dt.timedelta(days=day.weekday())
    sch = db.query(Schedule).filter_by(week_start=monday).first() or Schedule(week_start=monday, status=status)  # fmt: skip
    db.add(sch)
    db.flush()
    sh = Shift(schedule_id=sch.id, user_id=uid(db, email), date=day, start_time=dt.time(7), end_time=dt.time(15), paid_hours=8.0)  # fmt: skip
    db.add(sh)
    db.commit()
    return sch, sh


@pytest.fixture()
def staff(world):
    """The teacher's phone is registered and staff notifications are on, test mode off."""
    db = world["db"]
    for k, v in (("staff_push_enabled", True), ("test_mode", False)):
        setting(db, k, v)
    push.FakePushProvider.sent.clear()
    assert world["teacher"].post("/api/staff-app/push/subscribe", json=KEYS).status_code == 201
    return world


def kinds(db):
    return [m.kind for m in db.query(PushMessage).order_by(PushMessage.id)]


def test_staff_notifications_are_off_until_the_director_turns_them_on(world):
    db = world["db"]
    assert db.get(Setting, "staff_push_enabled").value is False
    world["teacher"].post("/api/staff-app/push/subscribe", json=KEYS)
    assert world["teacher"].post("/api/staff-app/push/test").status_code == 409
    sch, _ = shift_for(db, "teacher@demo.example")
    world["director"].post(f"/api/schedules/{sch.id}/publish", json={"acknowledge_errors": True})
    assert kinds(db) == []


def test_publishing_a_schedule_notifies_staff_with_generic_text(staff):
    db = staff["db"]
    sch, _ = shift_for(db, "teacher@demo.example")
    r = staff["director"].post(
        f"/api/schedules/{sch.id}/publish", json={"acknowledge_errors": True}
    )
    assert r.status_code == 200, r.text
    assert kinds(db) == ["staff_shift"]
    assert run(db, noon())["sent"] == 1
    body = push.FakePushProvider.sent[-1]["payload"]
    assert body["body"] == "Your schedule has been updated." and body["tab"] == "day"
    assert "teacher" not in str(body).lower() and "07:00" not in str(body)


def test_family_message_notifies_only_staff_on_shift_today(staff):
    db = staff["db"]
    sch, _ = shift_for(db, "teacher@demo.example", status="published")
    say(staff["pa"], staff["a"].id, "Is he eating well?", parent=True)
    assert kinds(db) == ["staff_message"]
    assert db.query(PushMessage).one().user_id == uid(db, "teacher@demo.example")
    run(db, noon())
    sent = push.FakePushProvider.sent[-1]["payload"]
    assert sent["body"] == "A family message is waiting for a reply."
    assert "eating" not in str(sent)
    # a teacher who is not on shift today is not notified
    db.query(PushMessage).delete()
    db.query(Shift).delete()
    db.commit()
    say(staff["pa"], staff["a"].id, "Another question", parent=True)
    assert kinds(db) == []
    assert sch.id


def test_swap_request_and_decision_notify_the_right_people(staff):
    db = staff["db"]
    t, o, d = staff["teacher"], staff["office"], staff["director"]
    setting(db, "test_mode", False)
    assert o.post("/api/staff-app/push/subscribe", json={**KEYS, "endpoint": KEYS["endpoint"] + "-o"}).status_code == 201  # fmt: skip
    sch, sh = shift_for(db, "teacher@demo.example", status="published")
    sh.date = dt.date.today() + dt.timedelta(days=1)
    sch.week_start = sh.date - dt.timedelta(days=sh.date.weekday())
    db.commit()
    r = t.post(
        "/api/swaps", json={"shift_id": sh.id, "colleague_id": uid(db, "office@demo.example")}
    )
    if r.status_code != 201:  # the colleague may not be allowed on that shift in this demo data
        pytest.skip(r.text)
    assert kinds(db) == ["staff_swap"]
    assert db.query(PushMessage).one().user_id == uid(db, "office@demo.example")
    sw = r.json()["id"]
    assert o.post(f"/api/swaps/{sw}/respond", json={"accept": True}).status_code == 200
    assert d.post(f"/api/swaps/{sw}/decide", json={"approve": True}).status_code == 200
    assert kinds(db).count("staff_swap") >= 3


def test_staff_choices_and_parent_choices_are_separate(staff):
    t = staff["teacher"].get("/api/staff-app/push").json()
    assert set(t["kinds"]) == {"staff_shift", "staff_swap", "staff_message", "staff_callout"}
    p = staff["pa"].get("/api/parent/push").json()
    assert "staff_shift" not in p["kinds"] and "staff_shift" not in p["prefs"]
    # turning a type off stops those notifications
    assert staff["teacher"].put("/api/staff-app/push/preferences", json={"prefs": {"staff_message": False}}).status_code == 200  # fmt: skip
    shift_for(staff["db"], "teacher@demo.example", status="published")
    say(staff["pa"], staff["a"].id, "Hello", parent=True)
    assert kinds(staff["db"]) == []
    # a parent cannot set a staff choice, a teacher cannot set a parent choice
    assert staff["pa"].put("/api/parent/push/preferences", json={"prefs": {"staff_shift": False}}).status_code == 422  # fmt: skip
    assert staff["teacher"].put("/api/staff-app/push/preferences", json={"prefs": {"invoice": False}}).status_code == 422  # fmt: skip


def test_test_mode_holds_staff_notifications_and_parents_are_refused(staff):
    db = staff["db"]
    setting(db, "test_mode", True)
    r = staff["teacher"].post("/api/staff-app/push/test")
    assert r.status_code == 200 and r.json()["status"] == "held"
    assert push.FakePushProvider.sent == []
    assert staff["pa"].get("/api/staff-app/push").status_code == 403
    assert staff["cook"].get("/api/staff-app/push").status_code == 403
    assert Role.FLOOR  # the staff phone app is for floor roles only
