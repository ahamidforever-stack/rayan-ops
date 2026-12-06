"""Phase 1 acceptance tests. Every time-dependent rule runs against a fake clock."""

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app.models import (
    Lead,
    LeadNote,
    LeadStatus,
    Message,
    MessageTemplate,
    RateSheet,
    Setting,
    Tour,
    User,
)
from app.services import followups
from app.services import leads as svc

CHI = ZoneInfo("America/Chicago")
T0 = dt.datetime(2026, 12, 1, 10, 0, tzinfo=CHI).astimezone(dt.UTC)  # a Tuesday


def days(n, hours=0):
    return T0 + dt.timedelta(days=n, hours=hours)


@pytest.fixture()
def ready(db):
    """All templates approved, test mode off (the memory provider never sends for real)."""
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.get(Setting, "test_mode").value = False
    db.add(
        RateSheet(
            name="2026",
            start_date=dt.date(2026, 1, 1),
            end_date=dt.date(2027, 12, 31),
            body="Infant $300/wk",
        )
    )
    db.commit()
    return db


def mk(db, now=T0, **kw):
    data = dict(
        parent_name="Sam Parent", email="sam@family.example", child_name="Lee", source="website"
    )
    data.update(kw)
    lead = svc.create_lead(db, None, data, now=now)
    db.commit()
    return lead


def move(db, lead, status, now, reason=None):
    svc.change_status(db, lead, status, None, reason=reason, now=now)
    db.commit()


def sent(db, lead=None, prefix=""):
    q = db.query(Message).filter(Message.intended_recipient == "sam@family.example")
    return [m for m in q if (prefix in (m.idempotency_key or ""))]


def keys(db, contains):
    return [m for m in db.query(Message) if contains in (m.idempotency_key or "")]


def run(db, now):
    return followups.run_followups(db, now)


def test_new_lead_gets_thank_you_exactly_once(ready):
    mk(ready)
    run(ready, T0)
    run(ready, T0 + dt.timedelta(minutes=5))
    run(ready, days(1))
    assert len(keys(ready, "thank-you")) == 1


def test_history_only_never_emails(ready):
    lead = mk(ready, history_only=True)
    for status in (LeadStatus.TOURED, LeadStatus.PENDING_PAPERWORK, LeadStatus.WAITLIST):
        lead.status, lead.status_changed_at = status, T0
        ready.commit()
        run(ready, days(40))
    assert ready.query(Message).count() == 0


def test_lead_without_email_is_skipped_quietly(ready):
    mk(ready, email=None)
    run(ready, T0)
    assert ready.query(Message).count() == 0


def test_new_lead_creates_first_call_task_within_one_business_day(ready):
    lead = mk(ready)
    from app.models import LeadTask

    task = ready.query(LeadTask).filter_by(lead_id=lead.id).one()
    assert task.due_date == dt.date(2026, 12, 2)


def test_toured_followups_then_reply_stops_second(ready):
    lead = mk(ready)
    move(ready, lead, LeadStatus.TOURED, T0)
    run(ready, days(0, 23))
    assert not keys(ready, "toured1")
    run(ready, days(1, 1))
    assert len(keys(ready, "toured1")) == 1
    lead.replied = True
    ready.commit()
    run(ready, days(5))
    assert not keys(ready, "toured2")


def test_toured_second_followup_three_days_after_first(ready):
    lead = mk(ready)
    move(ready, lead, LeadStatus.TOURED, T0)
    run(ready, days(1, 1))
    run(ready, days(3))
    assert not keys(ready, "toured2")
    run(ready, days(4, 1))
    run(ready, days(6))
    assert len(keys(ready, "toured2")) == 1 and len(keys(ready, "toured1")) == 1


def test_paperwork_reminder_repeats_every_three_days_and_alerts_director_at_ten(ready):
    lead = mk(ready)
    move(ready, lead, LeadStatus.PENDING_PAPERWORK, T0)
    for d in (0, 1, 2, 3, 4, 6, 9, 10, 11):
        run(ready, days(d))
    assert len(keys(ready, "-paperwork-")) == 4  # day 0, 3, 6, 9
    alerts = keys(ready, "paperwork-alert")
    assert len(alerts) == 1 and alerts[0].intended_recipient == "director@demo.example"
    run(ready, days(12))
    assert len(keys(ready, "paperwork-alert")) == 1


def test_reply_stops_paperwork_repeats(ready):
    lead = mk(ready)
    move(ready, lead, LeadStatus.PENDING_PAPERWORK, T0)
    run(ready, T0)
    lead.replied = True
    ready.commit()
    run(ready, days(7))
    assert len(keys(ready, "-paperwork-")) == 1


def test_cca_checkin_weekly_and_waitlist_monthly(ready):
    cca = mk(ready, cca=True)
    move(ready, cca, LeadStatus.WAITING_FOR_CCA, T0)
    wl = mk(ready, email="wait@family.example")
    move(ready, wl, LeadStatus.WAITLIST, T0)
    for d in (0, 3, 7, 10, 14, 30, 31, 61):
        run(ready, days(d))
    assert len(keys(ready, f"lead-{cca.id}-cca")) == 5  # day 0, 7, 14, 30 (n=4), 61 (n=8)
    assert len(keys(ready, f"lead-{wl.id}-waitlist")) == 3  # confirmation, day 30, day 61


def test_no_show_gets_email_next_morning_and_moves_back_to_new(ready, as_user):
    office = as_user("office@demo.example")
    lead = mk(ready)
    r = office.post(f"/api/leads/{lead.id}/tours", json={"scheduled_at": days(2).isoformat()})
    assert r.status_code == 201 and r.json()["status"] == "tour_scheduled"
    tour_id = r.json()["tours"][0]["id"]
    r = office.post(f"/api/tours/{tour_id}/outcome", json={"outcome": "no_show"})
    assert r.json()["status"] == "new"
    ready.get(Lead, lead.id)
    from app.models import Tour

    ready.get(Tour, tour_id).outcome_at = days(2, 1)  # marked the same afternoon
    ready.commit()
    run(ready, days(2, 5))  # still the same day
    assert not keys(ready, "noshow")
    run(ready, days(3, 0))  # next morning, 08:00 Chicago has passed
    run(ready, days(3, 1))
    assert len(keys(ready, "noshow")) == 1


def test_tour_confirmation_and_reminder(ready):
    from app.routers.leads import _schedule_tour

    lead = mk(ready)
    _schedule_tour(ready, lead, days(5))
    for tour in ready.query(Tour):
        tour.created_at = T0  # booked on the test clock, not the real one
    ready.commit()
    run(ready, T0)
    assert len(keys(ready, "confirm")) == 1 and not keys(ready, "remind")
    run(ready, days(4, 1))
    run(ready, days(4, 3))
    assert len(keys(ready, "remind")) == 1


def test_private_pay_skips_waiting_for_cca(ready):
    lead = mk(ready)
    move(ready, lead, LeadStatus.PENDING_PAPERWORK, T0)
    lead.paid = True
    for item in (
        "vaccination_record",
        "enrollment_form",
        "physical_form",
        "permission_form",
        "allergy_form",
    ):
        svc.set_paperwork(ready, lead, item, True, None, T0)
    assert lead.status == LeadStatus.PENDING_PAPERWORK
    svc.set_paperwork(ready, lead, "parent_handbook", True, None, days(1))
    assert lead.status == LeadStatus.ACTIVE
    notes = [n.body for n in ready.query(LeadNote).filter_by(lead_id=lead.id)]
    assert not any("waiting_for_cca" in n for n in notes)


def test_cca_family_goes_through_waiting_then_active(ready):
    lead = mk(ready, cca=True)
    move(ready, lead, LeadStatus.PENDING_PAPERWORK, T0)
    for item in svc.PAPERWORK_ITEMS:
        svc.set_paperwork(ready, lead, item, True, None, T0)
    assert lead.status == LeadStatus.WAITING_FOR_CCA
    lead.cca_approved = True
    svc.evaluate_enrollment(ready, lead, None, days(9))
    assert lead.status == LeadStatus.ACTIVE


def test_status_rules(ready):
    lead = mk(ready)
    with pytest.raises(svc.RuleError):
        svc.change_status(ready, lead, LeadStatus.WAITING_FOR_CCA, None)
    with pytest.raises(svc.RuleError):
        svc.change_status(ready, lead, LeadStatus.NOT_ENROLLED, None)
    with pytest.raises(svc.RuleError):
        svc.change_status(ready, lead, LeadStatus.ACTIVE, None)
    svc.change_status(ready, lead, LeadStatus.NOT_ENROLLED, None, reason="price")
    assert lead.not_enrolled_reason == "price"


def test_full_pipeline_each_email_once(ready):
    lead = mk(ready)
    stages = [
        (LeadStatus.TOURED, 1), (LeadStatus.INTERESTED, 6), (LeadStatus.PENDING_PAPERWORK, 7),
    ]  # fmt: skip
    for status, d in stages:
        move(ready, lead, status, days(d))
        for extra in (0, 0, 1):  # repeated runs must not duplicate
            run(ready, days(d, extra))
    run(ready, days(20))
    all_keys = [m.idempotency_key for m in ready.query(Message)]
    assert len(all_keys) == len(set(all_keys))
    assert len(keys(ready, "thank-you")) == 1
    assert len(keys(ready, "interested")) == 1


def test_unapproved_template_blocks_with_note_not_crash(db):
    mk(db)
    run(db, T0)
    assert db.query(Message).count() == 0
    assert db.query(LeadNote).filter(LeadNote.body.like("%blocked%")).count() == 1
    run(db, T0)
    assert db.query(LeadNote).filter(LeadNote.body.like("%blocked%")).count() == 1


def test_duplicate_warning_and_override(ready, as_user):
    office = as_user("office@demo.example")
    body = {"parent_name": "Sam", "email": "SAM@family.example", "source": "phone"}
    assert office.post("/api/leads", json=body).status_code == 201
    r = office.post("/api/leads", json=body)
    assert r.status_code == 409
    assert office.post("/api/leads", json={**body, "allow_duplicate": True}).status_code == 201


def test_teachers_cannot_see_leads(as_user):
    assert as_user("teacher@demo.example").get("/api/leads").status_code == 403


def test_webhook_secret_and_idempotency(ready):
    from fastapi.testclient import TestClient

    from app.main import app

    http = TestClient(app)
    payload = {
        "parent_name": "Web Parent",
        "email": "web@family.example",
        "scheduled_at": "2026-12-10T16:00:00Z",
        "booking_id": "b1",
    }
    assert http.post("/api/webhooks/tour-booking", json=payload).status_code == 503
    ready.get(Setting, "tour_webhook_secret").value = "s3cret"
    ready.commit()
    assert (
        http.post(
            "/api/webhooks/tour-booking", json=payload, headers={"X-Webhook-Secret": "no"}
        ).status_code
        == 401
    )
    ok = {"X-Webhook-Secret": "s3cret"}
    assert http.post("/api/webhooks/tour-booking", json=payload, headers=ok).json()["ok"]
    assert http.post("/api/webhooks/tour-booking", json=payload, headers=ok).json()["duplicate"]
    lead = ready.query(Lead).filter_by(email="web@family.example").one()
    assert lead.status == LeadStatus.TOUR_SCHEDULED and len(lead.tours) == 1


def test_waitlist_order_and_report(ready, as_user):
    office = as_user("office@demo.example")
    a, b = mk(ready, program="infant"), mk(ready, email="b@family.example", program="infant")
    move(ready, a, LeadStatus.WAITLIST, T0)
    move(ready, b, LeadStatus.WAITLIST, T0)
    wl = office.get("/api/waitlist").json()
    assert [w["lead_id"] for w in wl] == [a.id, b.id]
    room = wl[0]["room_id"]
    assert (
        office.put(
            "/api/waitlist/order", json={"room_id": room, "lead_ids": [b.id, a.id]}
        ).status_code
        == 200
    )
    assert office.get("/api/waitlist").json()[0]["lead_id"] == b.id
    rep = office.get("/api/reports/leads").json()
    assert rep["total"] == 2 and rep["by_status"]["waitlist"] == 2


def test_rate_sheet_expiry_reminder(ready):
    ready.query(RateSheet).delete()
    ready.add(
        RateSheet(
            name="Fall", start_date=dt.date(2026, 1, 1), end_date=dt.date(2026, 12, 20), body="x"
        )
    )
    ready.commit()
    run(ready, T0)
    assert not keys(ready, "rates-")
    run(ready, days(10))
    assert (
        len([m for m in keys(ready, "rates-") if "-early-" in m.idempotency_key]) == 2
    )  # director + office
    run(ready, days(10))
    assert len([m for m in keys(ready, "rates-") if "-early-" in m.idempotency_key]) == 2


def test_monday_digest_once_per_week(ready):
    monday = dt.datetime(2026, 12, 7, 9, 0, tzinfo=CHI).astimezone(dt.UTC)
    run(ready, monday)
    run(ready, monday + dt.timedelta(hours=2))
    assert len(keys(ready, "digest-")) == 2  # director + office, once each
    assert ready.query(User).count() >= 2


def test_task_list_shows_family_and_can_be_finished(ready, as_user):
    office = as_user("office@demo.example")
    lead = mk(ready)
    tasks = office.get("/api/tasks").json()
    assert tasks[0]["parent_name"] == lead.parent_name
    assert office.post(f"/api/tasks/{tasks[0]['id']}/done").status_code == 200
    assert office.get("/api/tasks").json() == []
