"""Shift pattern editing, room combining, held-for-review emails, private calendar link."""

import datetime as dt

import pytest

from app.models import MessageTemplate, Schedule, Setting, User
from app.security import hash_password
from app.seed_demo import seed_demo_center
from app.services import notifications
from app.services import requirements as req
from app.services import scheduling as sch
from tests.conftest import PASSWORD

TODAY = dt.date.today()
WEEK = TODAY + dt.timedelta(days=7 - TODAY.weekday())


@pytest.fixture()
def demo(db):
    seed_demo_center(db, TODAY)
    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    return db


# ---------------------------------------------------------------- shift patterns
def test_patterns_can_be_changed_and_are_validated(demo, as_user):
    director = as_user("director@demo.example")
    current = director.get("/api/shift-patterns").json()
    assert {p["name"] for p in current} >= {"opening", "closing"}
    assert all("ends" in p for p in current)
    custom = [{"name": "Early", "start": "07:00", "paid_hours": 6}, {"name": "Late", "start": "11:30", "paid_hours": 6}]  # fmt: skip
    r = director.put("/api/shift-patterns", json=custom)
    assert r.status_code == 200 and [p["name"] for p in r.json()] == ["Early", "Late"]
    assert r.json()[0]["unpaid_break_minutes"] == 30 and r.json()[0]["ends"] == "13:30"
    bad = director.put("/api/shift-patterns", json=[{"name": "Too early", "start": "05:00", "paid_hours": 8}])  # fmt: skip
    assert bad.status_code == 422 and "opening hours" in bad.json()["detail"]
    assert director.put("/api/shift-patterns", json=[{"name": "A", "start": "07:10", "paid_hours": 8}]).status_code == 422  # fmt: skip
    assert director.put("/api/shift-patterns", json=[{"name": "A", "start": "07:00", "paid_hours": 8}, {"name": "a", "start": "08:00", "paid_hours": 8}]).status_code == 422  # fmt: skip
    assert director.put("/api/shift-patterns", json=[]).status_code == 422
    assert as_user("office@demo.example").put("/api/shift-patterns", json=custom).status_code == 403
    assert as_user("teacher@demo.example").get("/api/shift-patterns").status_code == 403


def test_solver_uses_the_changed_patterns(demo, as_user):
    as_user("director@demo.example").put("/api/shift-patterns", json=[{"name": "Early", "start": "06:30", "paid_hours": 8}, {"name": "Late", "start": "09:30", "paid_hours": 8}])  # fmt: skip
    demo.get(Setting, "solver_deterministic_seconds").value = 3
    demo.commit()
    s = Schedule(week_start=WEEK)
    demo.add(s)
    demo.flush()
    sch.solve(demo, s)
    labels = {x.label for x in s.shifts if x.source == "solver"}
    assert labels and labels <= {"Early", "Late"}


# ---------------------------------------------------------------- mixed ages together
def test_combined_rooms_use_youngest_ratio_and_pool_teachers(demo, as_user):
    director = as_user("director@demo.example")
    rooms = {r.name: r.id for r in req.ordered_rooms(demo)}
    body = {"room_ids": [rooms["Infant"], rooms["Toddler"]], "weekdays": [0, 1, 2, 3, 4], "start_time": "06:30", "end_time": "08:00"}  # fmt: skip
    created = director.post("/api/room-combinations", json=body).json()
    needs = req.day_needs(demo, WEEK)
    first = next(n for n in needs.needs if n.block == 0 and rooms["Infant"] in n.rooms)
    assert set(first.rooms) == {rooms["Infant"], rooms["Toddler"]}
    assert first.ratio == 4 and first.required == -(-first.children // 4)
    later = next(n for n in needs.needs if n.block == 10 and rooms["Infant"] in n.rooms)
    assert later.rooms == (rooms["Infant"],)  # rooms are separate again after 08:00
    assert director.delete(f"/api/room-combinations/{created['id']}").status_code == 200
    assert director.delete(f"/api/room-combinations/{created['id']}").status_code == 404


# ---------------------------------------------------------------- review before sending
CTX = {"parent_name": "Demo Parent", "child_name": "Demo Child", "tour_date": "Dec 1", "director_name": "Director", "rate_sheet": "Infant $300/week", "start_date": "Jan 5"}  # fmt: skip


TUESDAY_MORNING = dt.datetime(2026, 12, 8, 16, 0, tzinfo=dt.UTC)  # 10:00 local, never quiet hours


def enqueue(db, key):
    return notifications.enqueue(db, template_key=key, language="en", recipient_email="family@example.test", recipient_name="Demo Parent", context=CTX, now=TUESDAY_MORNING)  # fmt: skip


def test_rate_quoting_and_offer_emails_wait_for_the_director(demo, as_user):
    demo.get(Setting, "test_mode").value = False
    demo.commit()
    rates = enqueue(demo, "toured_followup_1")
    offer = enqueue(demo, "waitlist_spot_offer")
    plain = enqueue(demo, "tour_confirmation")
    assert (rates.status, offer.status, plain.status) == ("needs_review", "needs_review", "queued")
    from app.services.providers import MemoryProvider

    notifications.process_queue(demo, MemoryProvider(), TUESDAY_MORNING + dt.timedelta(hours=1))  # fmt: skip
    demo.refresh(rates), demo.refresh(plain)
    assert rates.status == "needs_review" and plain.status == "sent"
    office = as_user("office@demo.example")
    assert office.get(f"/api/messages/{rates.id}").json()["body"].count("Infant $300/week") == 1
    assert office.post(f"/api/messages/{rates.id}/release").status_code == 403
    director = as_user("director@demo.example")
    assert director.post(f"/api/messages/{rates.id}/release").json()["status"] == "queued"
    assert director.post(f"/api/messages/{rates.id}/release").status_code == 409
    assert director.post(f"/api/messages/{offer.id}/discard").json()["status"] == "skipped"
    # a release is stamped with the real clock, so send at a working-hours time after it
    later = dt.datetime.now(dt.UTC) + dt.timedelta(days=1)
    later = (later + dt.timedelta(days=(1 - later.weekday()) % 7)).replace(hour=16, minute=0, second=0, microsecond=0)  # fmt: skip
    notifications.process_queue(demo, MemoryProvider(), later)
    demo.refresh(rates), demo.refresh(offer)
    assert rates.status == "sent" and offer.status == "skipped"


def test_review_rules_can_be_switched_off(demo):
    demo.get(Setting, "test_mode").value = False
    demo.get(Setting, "review_when_quoting_rates").value = False
    demo.get(Setting, "review_each_send_templates").value = []
    demo.commit()
    assert enqueue(demo, "toured_followup_1").status == "queued"
    assert enqueue(demo, "waitlist_spot_offer").status == "queued"


# ---------------------------------------------------------------- calendar link
def test_private_calendar_link(demo, as_user):
    director = as_user("director@demo.example")
    assert director.get("/api/me/calendar-link").json()["url"] is None
    url = director.post("/api/me/calendar-link").json()["url"]
    token = url.rsplit("/", 1)[1].removesuffix(".ics")
    feed = director.http.get(f"/calendar/{token}.ics")
    assert feed.status_code == 200 and feed.text.startswith("BEGIN:VCALENDAR") and feed.text.rstrip().endswith("END:VCALENDAR")  # fmt: skip
    assert "Demo Child" not in feed.text  # no child names in the feed
    assert director.http.get("/calendar/not-a-real-token.ics").status_code == 404
    new = director.post("/api/me/calendar-link").json()["url"]
    assert new != url and director.http.get(f"/calendar/{token}.ics").status_code == 404
    director.delete("/api/me/calendar-link")
    assert director.http.get(f"/calendar/{new.rsplit('/', 1)[1]}").status_code == 404
    assert as_user("teacher@demo.example").post("/api/me/calendar-link").status_code == 403
