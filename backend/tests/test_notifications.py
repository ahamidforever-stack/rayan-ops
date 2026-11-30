import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app.models import Message, MessageTemplate, Setting
from app.services import notifications as n
from app.services.providers import MemoryProvider

CHI = ZoneInfo("America/Chicago")
CTX = {"parent_name": "Sam", "child_name": "Lee", "director_name": "The Director"}


def chi(y, m, d, h, mi=0):
    return dt.datetime(y, m, d, h, mi, tzinfo=CHI).astimezone(dt.UTC)


def set_setting(db, key, value):
    db.get(Setting, key).value = value
    db.commit()


def approve_all(db, lang="en"):
    for t in db.query(MessageTemplate).filter_by(language=lang):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()


def send(db, **kw):
    args = dict(template_key="lead_thank_you", language="en", recipient_email="family@example.com",
                recipient_name="Sam", context=CTX, now=chi(2026, 12, 1, 10))  # fmt: skip
    args.update(kw)
    return n.enqueue(db, **args)


# ---- approval ----
def test_template_cannot_send_until_approved(db):
    with pytest.raises(n.TemplateNotApproved):
        send(db)
    approve_all(db)
    assert send(db).status in {"queued", "held"}


def test_edit_resets_approval(as_user, db):
    approve_all(db)
    tid = db.query(MessageTemplate).filter_by(key="lead_thank_you", language="en").one().id
    office = as_user("office@demo.example")
    r = office.put(
        f"/api/templates/{tid}", json={"subject": "New subject", "body": "Hi {{parent_name}}"}
    )
    assert r.status_code == 200 and r.json()["approved"] is False and r.json()["version"] == 2
    with pytest.raises(n.TemplateNotApproved):
        send(db)


def test_only_director_approves(as_user, db):
    tid = db.query(MessageTemplate).filter_by(key="lead_thank_you", language="en").one().id
    assert as_user("office@demo.example").post(f"/api/templates/{tid}/approve").status_code == 403
    assert as_user("admin@demo.example").post(f"/api/templates/{tid}/approve").status_code == 403
    r = as_user("director@demo.example").post(f"/api/templates/{tid}/approve")
    assert r.status_code == 200 and r.json()["approved"] is True


def test_unknown_merge_field_rejected(as_user):
    r = as_user("director@demo.example").post(
        "/api/templates", json={"key": "x", "language": "en", "subject": "s", "body": "{{ssn}}"}
    )
    assert r.status_code == 422


def test_missing_merge_value_never_sends_blank(db):
    approve_all(db)
    with pytest.raises(n.MissingMergeField):
        send(db, context={"parent_name": "Sam"})


# ---- test mode ----
def test_test_mode_redirects_every_message(db):
    approve_all(db)
    set_setting(db, "test_mode_recipients", ["staff-test@example.com"])
    m = send(db)
    assert m.to_addresses == ["staff-test@example.com"]
    assert "family@example.com" in m.subject and m.test_mode is True
    provider = MemoryProvider()
    n.process_queue(db, provider, now=chi(2026, 12, 1, 11))
    assert [x.to_addresses for x in provider.sent] == [["staff-test@example.com"]]
    assert all("family@example.com" not in x.to_addresses for x in provider.sent)


def test_test_mode_without_recipients_holds_message(db):
    approve_all(db)
    m = send(db)
    assert m.status == "held"
    provider = MemoryProvider()
    assert n.process_queue(db, provider, now=chi(2026, 12, 1, 11)) == 0 and provider.sent == []


def test_live_mode_sends_to_family(db):
    approve_all(db)
    set_setting(db, "test_mode", False)
    m = send(db)
    assert (
        m.to_addresses == ["family@example.com"] and m.from_address == "admission@rayanacademy.net"
    )


# ---- quiet hours ----
@pytest.mark.parametrize(
    "now,expected",
    [
        (chi(2026, 12, 1, 10), chi(2026, 12, 1, 10)),  # Tuesday 10:00, allowed now
        (chi(2026, 12, 1, 20), chi(2026, 12, 2, 8)),  # Tuesday night waits for morning
        (chi(2026, 12, 1, 6), chi(2026, 12, 1, 8)),  # before opening of the window
        (chi(2026, 12, 4, 19), chi(2026, 12, 7, 8)),  # Friday evening waits for Monday
        (chi(2026, 12, 5, 10), chi(2026, 12, 7, 8)),  # Saturday
        (chi(2026, 12, 6, 12), chi(2026, 12, 7, 8)),  # Sunday
    ],
)
def test_quiet_hours(db, now, expected):
    approve_all(db)
    assert send(db, now=now).send_after == expected


def test_quiet_hours_hold_message_until_due(db):
    approve_all(db)
    set_setting(db, "test_mode_recipients", ["t@example.com"])
    send(db, now=chi(2026, 12, 5, 10))  # Saturday
    provider = MemoryProvider()
    assert n.process_queue(db, provider, now=chi(2026, 12, 5, 12)) == 0
    assert n.process_queue(db, provider, now=chi(2026, 12, 7, 9)) == 1


def test_urgent_alert_bypasses_quiet_hours(db):
    approve_all(db)
    sat = chi(2026, 12, 5, 10)
    assert send(db, now=sat, urgent=True).send_after == sat
    set_setting(db, "urgent_bypasses_quiet_hours", False)
    assert send(db, now=sat, urgent=True, idempotency_key="b").send_after == chi(2026, 12, 7, 8)


def test_dst_change_keeps_local_morning(db):
    approve_all(db)  # Saturday 14 March 2026, clocks go forward on Sunday 15 March
    assert send(db, now=chi(2026, 3, 14, 10)).send_after == chi(2026, 3, 16, 8)


# ---- idempotency, unsubscribe, sms, retries, rate limit ----
def test_same_event_never_sends_twice(db):
    approve_all(db)
    a = send(db, idempotency_key="lead-1-created")
    b = send(db, idempotency_key="lead-1-created")
    assert a.id == b.id and db.query(Message).count() == 1


def test_unsubscribe_link_stops_family_emails(as_user, db):
    approve_all(db)
    set_setting(db, "test_mode", False)
    token = n.unsubscribe_url(db, "family@example.com").rsplit("/u/", 1)[1]
    assert as_user("teacher@demo.example").get(f"/u/{token}").status_code == 200
    assert send(db).status == "skipped"
    assert as_user("teacher@demo.example").get("/u/not-a-token").status_code == 404


def test_family_email_carries_unsubscribe_link(db):
    approve_all(db)
    assert "/u/" in send(db).body


def test_sms_refused_while_switch_off(db):
    with pytest.raises(n.ChannelDisabled):
        send(db, channel="sms")


def test_failed_send_retries_with_backoff_then_fails(db):
    approve_all(db)
    set_setting(db, "test_mode_recipients", ["t@example.com"])
    m = send(db)
    provider = MemoryProvider(fail_next=99)
    now = chi(2026, 12, 1, 11)
    for i in range(n.MAX_ATTEMPTS):
        n.process_queue(db, provider, now=now)
        db.refresh(m)
        if i < n.MAX_ATTEMPTS - 1:
            assert m.status == "queued" and m.send_after > now
            now = m.send_after
    assert m.status == "failed" and m.attempts == n.MAX_ATTEMPTS and provider.sent == []


def test_rate_limit_per_run(db):
    approve_all(db)
    set_setting(db, "test_mode_recipients", ["t@example.com"])
    set_setting(db, "max_messages_per_run", 2)
    for i in range(5):
        send(db, idempotency_key=f"k{i}")
    provider = MemoryProvider()
    assert n.process_queue(db, provider, now=chi(2026, 12, 1, 11)) == 2


def test_dry_run_saves_nothing_and_shows_arabic_rtl(as_user, db):
    approve_all(db, "ar")
    tid = db.query(MessageTemplate).filter_by(key="lead_thank_you", language="ar").one().id
    r = as_user("office@demo.example").post(
        f"/api/templates/{tid}/dry-run",
        json={"context": CTX, "now": chi(2026, 12, 5, 10).isoformat()},
    )
    body = r.json()
    assert r.status_code == 200 and body["rtl"] is True and "Sam" in body["body"]
    assert body["send_after"].startswith("2026-12-07T14:00")  # Monday 08:00 Chicago in UTC
    assert db.query(Message).count() == 0
