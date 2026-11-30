"""Phase 5 extras: live ratio, CCA board, substitute call-out board, auto waitlist offers, calendar sync."""

import datetime as dt

import pytest

from app.models import (
    Lead,
    LeadStatus,
    Message,
    MessageTemplate,
    Room,
    Schedule,
    Setting,
    Shift,
    StaffProfile,
    Tour,
    User,
    WaitlistEntry,
)
from app.security import hash_password
from app.seed_demo import seed_demo_center
from app.services import calendar_sync, extras
from app.services.calendar_sync import MemoryCalendar
from tests.conftest import PASSWORD

MON = dt.date(2026, 12, 7)
NOW = dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.UTC)  # 9:00 Monday in Coralville


@pytest.fixture()
def demo(db):
    seed_demo_center(db, MON)
    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    return db


def setting(db, key, value):
    db.merge(Setting(key=key, value=value, scope="system", description=key, needs_director_confirmation=False))  # fmt: skip
    db.commit()


def test_cca_board_lists_unapproved_families_oldest_first_and_flags_stale(demo):
    old = Lead(parent_name="Demo Old", source="website", status=LeadStatus.WAITING_FOR_CCA, cca=True, status_changed_at=NOW - dt.timedelta(days=10))  # fmt: skip
    new = Lead(parent_name="Demo New", source="website", status=LeadStatus.WAITING_FOR_CCA, cca=True, status_changed_at=NOW - dt.timedelta(days=2))  # fmt: skip
    done = Lead(parent_name="Demo Done", source="website", status=LeadStatus.WAITING_FOR_CCA, cca=True, cca_approved=True, status_changed_at=NOW)  # fmt: skip
    demo.add_all([old, new, done])
    demo.commit()
    board = extras.cca_board(demo, NOW)
    names = [f["parent_name"] for f in board["families"]]
    assert names[:2] == ["Demo Old", "Demo New"] and "Demo Done" not in names
    assert [f["needs_follow_up"] for f in board["families"][:2]] == [True, False]


def test_auto_waitlist_offers_are_off_by_default_then_offer_one_family_per_open_place(demo):
    room = demo.query(Room).filter_by(name="Preschool").one()
    leads = []
    for i in range(3):
        lead = Lead(parent_name=f"Demo Wait {i}", email=f"wait{i}@demo.example", source="website", status=LeadStatus.WAITLIST, program="preschool")  # fmt: skip
        demo.add(lead)
        demo.flush()
        demo.add(WaitlistEntry(lead_id=lead.id, room_id=room.id, position=i + 1))
        leads.append(lead)
    demo.commit()
    assert extras.auto_waitlist_offers(demo, MON, NOW) == []  # setting is off
    setting(demo, "waitlist_auto_offers", True)
    from app.services import metrics

    free = next(r["open_places"] for r in metrics.occupancy(demo, MON) if r["room_id"] == room.id)
    got = extras.auto_waitlist_offers(demo, MON, NOW)
    assert got == [x.id for x in leads][: min(free, 3)]
    again = extras.auto_waitlist_offers(demo, MON, NOW)
    assert not set(again) & set(got)  # nobody is offered twice
    offers = demo.query(Message).filter(Message.related_type == "lead", Message.idempotency_key.like("waitlist-offer-%")).all()  # fmt: skip
    assert offers and all(
        m.status in ("needs_review", "held") for m in offers
    )  # director releases offers


def test_callout_board_shows_open_shifts_with_substitutes_first_and_hides_covered_ones(demo):
    teachers = demo.query(StaffProfile).filter(StaffProfile.job_title.in_(("lead_teacher", "assistant_teacher"))).all()  # fmt: skip
    room = demo.query(Room).filter_by(name="Preschool").one()
    sched = Schedule(week_start=MON, status="published")
    demo.add(sched)
    demo.flush()
    shift = Shift(schedule_id=sched.id, user_id=teachers[0].user_id, date=MON, start_time=dt.time(8), end_time=dt.time(16), room_id=room.id, paid_hours=7.5, status="called_out")  # fmt: skip
    demo.add(shift)
    demo.commit()
    board = extras.callout_board(demo, MON)
    row = next(r for r in board["open"] if r["shift_id"] == shift.id)
    assert row["called_out"] == shift.user.name and shift.user_id not in [c["user_id"] for c in row["substitutes_first"]]  # fmt: skip
    if row["substitutes_first"]:
        sub = row["substitutes_first"][0]["user_id"]
        sched.shifts.append(Shift(schedule_id=sched.id, user_id=sub, date=shift.date, start_time=shift.start_time, end_time=shift.end_time, room_id=shift.room_id, paid_hours=shift.paid_hours, source="manual", locked=True))  # fmt: skip
        demo.commit()
        assert shift.id not in [r["shift_id"] for r in extras.callout_board(demo, MON)["open"]]


def test_live_ratio_is_closed_on_weekends_and_reports_rooms_on_a_weekday(demo):
    assert extras.live_ratio(demo, dt.datetime(2026, 12, 12, 16, tzinfo=dt.UTC))["open"] is False
    out = extras.live_ratio(demo, NOW + dt.timedelta(hours=1))
    assert out["open"] is True and {r["room"] for r in out["rooms"]} >= {
        "Infant",
        "Toddler",
        "Preschool",
    }
    assert all(r["status"] in ("ok", "short", "empty") for r in out["rooms"])


def test_calendar_push_then_move_and_cancel_on_the_calendar_come_back_only_when_two_way_is_on(demo):
    lead = Lead(parent_name="Demo Tour Parent", source="website", status=LeadStatus.TOUR_SCHEDULED)
    demo.add(lead)
    demo.flush()
    tour = Tour(lead_id=lead.id, scheduled_at=NOW + dt.timedelta(days=2))
    demo.add(tour)
    demo.commit()
    cal = MemoryCalendar()
    assert calendar_sync.push(demo, cal, NOW) == {"pushed": 1, "removed": 0}
    ev = cal.events[tour.calendar_event_id]
    assert ev.summary == "Tour: Demo"  # first name only, no child details
    ev.start = tour.scheduled_at + dt.timedelta(hours=3)
    assert calendar_sync.pull(demo, cal, NOW)["skipped"]  # two-way off: calendar edits ignored
    setting(demo, "calendar_two_way", True)
    assert calendar_sync.pull(demo, cal, NOW) == {"moved": 1, "cancelled": 0}
    assert tour.scheduled_at.replace(tzinfo=dt.UTC) == ev.start
    ev.cancelled = True
    assert calendar_sync.pull(demo, cal, NOW) == {"moved": 0, "cancelled": 1}
    assert tour.outcome == "cancelled"
    assert calendar_sync.push(demo, cal, NOW)["removed"] == 1 and tour.calendar_event_id is None


def test_calendar_provider_is_never_built_outside_production(demo):
    from app.config import get_config

    setting(demo, "google_calendar_id", "abc@group.calendar.google.com")
    assert calendar_sync.get_provider(get_config(), demo) is None


def test_extras_endpoints_are_managers_only(demo, as_user):
    d = as_user("director@demo.example")
    for url in ("/api/extras/live-ratio", "/api/extras/cca", "/api/extras/callouts"):
        assert d.get(url).status_code == 200, url
    assert d.post("/api/extras/calendar/sync").status_code == 409  # not connected
    assert d.post("/api/extras/waitlist-offers/run").json() == {"offered_lead_ids": []}
    t = as_user("teacher@demo.example")
    assert t.get("/api/extras/cca").status_code == 403
