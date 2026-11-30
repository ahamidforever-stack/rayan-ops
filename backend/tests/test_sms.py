"""Text messages: off by default, opt-in required, STOP always honored, test mode, quiet hours."""

import datetime as dt

import pytest

from app.config import get_config
from app.models import Message, MessageTemplate, Setting, TemplateVersion
from app.services import notifications as n
from app.services import sms
from app.services.providers import MemoryProvider

PHONE = "319-555-0142"
NOW = dt.datetime(2026, 12, 8, 16, 0, tzinfo=dt.UTC)  # Tuesday 10:00 local


def setting(db, key, value):
    db.merge(Setting(key=key, value=value, scope="system", description=key, needs_director_confirmation=False))  # fmt: skip
    db.commit()


@pytest.fixture()
def texting(db, monkeypatch):
    """Texting switched on (both switches) with one approved family text template."""
    monkeypatch.setattr(get_config(), "sms_enabled", True)
    monkeypatch.setattr(get_config(), "sms_provider", "memory")
    setting(db, "sms_enabled", True)
    setting(db, "sms_webhook_secret", "hook-secret")
    t = MessageTemplate(key="tour_reminder_text", language="en", channel="sms", audience="family")
    db.add(t)
    db.flush()
    db.add(TemplateVersion(template_id=t.id, version=1, subject="", body="Hi {{parent_name}}, your tour is {{tour_date}}.", approved_at=dt.datetime.now(dt.UTC)))  # fmt: skip
    db.commit()
    return db


def queue(db, phone=PHONE, now=NOW):
    return n.enqueue(db, template_key="tour_reminder_text", language="en", recipient_email=phone, recipient_name="Demo Parent", context={"parent_name": "Demo Parent", "tour_date": "Tuesday at 2"}, now=now, channel="sms")  # fmt: skip


def consent(db, phone=PHONE):
    c = sms.record_opt_in(
        db,
        phone,
        "signed_form",
        "Agreed on the enrollment form to texts about my child",
        name="Demo Parent",
    )
    db.commit()
    return c


def test_texting_is_off_by_default(db):
    with pytest.raises(n.ChannelDisabled):
        n.prepare(db, template_key="x", language="en", recipient_email=PHONE, recipient_name="A", context={}, channel="sms")  # fmt: skip
    assert get_config().sms_enabled is False


def test_one_switch_is_not_enough(db, monkeypatch):
    monkeypatch.setattr(get_config(), "sms_enabled", True)  # environment on, setting off
    with pytest.raises(n.ChannelDisabled):
        n.prepare(db, template_key="x", language="en", recipient_email=PHONE, recipient_name="A", context={}, channel="sms")  # fmt: skip


def test_no_recorded_opt_in_means_no_text(texting):
    m = queue(texting)
    assert m.status == "skipped" and "opt-in" in m.error


def test_with_opt_in_test_mode_sends_only_to_test_numbers_and_adds_the_footer(texting):
    consent(texting)
    assert queue(texting, now=NOW).status == "held"  # test mode on, no test numbers yet
    setting(texting, "test_mode_sms_recipients", ["319-555-0100"])
    m = queue(texting, phone="(319) 555-0142")
    assert m.status == "queued" and m.to_addresses == ["13195550100"]
    assert m.body.startswith("[TEST for 13195550142]") and m.body.endswith("Reply STOP to opt out.")
    assert m.intended_recipient == "13195550142"


def test_texts_wait_for_the_next_weekday_morning(texting):
    consent(texting)
    setting(texting, "test_mode_sms_recipients", ["319-555-0100"])
    saturday = dt.datetime(2026, 12, 12, 18, 0, tzinfo=dt.UTC)
    m = queue(texting, now=saturday)
    assert m.send_after > saturday and m.send_after.astimezone(dt.timezone(dt.timedelta(hours=-6))).weekday() == 0  # fmt: skip


def test_stop_opts_out_immediately_and_later_texts_are_skipped(texting, as_user):
    consent(texting)
    setting(texting, "test_mode_sms_recipients", ["319-555-0100"])
    http = as_user("director@demo.example").http
    r = http.post("/api/webhooks/sms-inbound", json={"From": "+13195550142", "Body": " STOP "}, headers={"x-webhook-secret": "hook-secret"})  # fmt: skip
    assert (
        r.status_code == 200 and r.json()["action"] == "opted_out" and "START" in r.json()["reply"]
    )
    assert not sms.has_consent(texting, PHONE)
    assert queue(texting).status == "skipped"


def test_stop_between_queueing_and_sending_cancels_the_text(texting):
    consent(texting)
    setting(texting, "test_mode_sms_recipients", ["319-555-0100"])
    setting(texting, "test_mode", False)  # real recipient path: recheck applies
    m = queue(texting)
    assert m.status == "queued"
    sms.opt_out(texting, PHONE)
    texting.commit()
    provider = sms.MemorySMS()
    sent = n.process_queue(
        texting, MemoryProvider(), now=NOW + dt.timedelta(hours=1), sms_provider=provider
    )
    assert sent == 0 and provider.sent == []
    texting.refresh(m)
    assert m.status == "skipped"


def test_queued_texts_stay_queued_without_an_sms_provider_and_send_with_one(texting):
    consent(texting)
    setting(texting, "test_mode_sms_recipients", ["319-555-0100"])
    m = queue(texting)
    email = MemoryProvider()
    assert n.process_queue(texting, email, now=NOW + dt.timedelta(hours=1)) == 0
    assert email.sent == []  # a text is never handed to the email provider
    texting.refresh(m)
    assert m.status == "queued"
    provider = sms.MemorySMS()
    assert (
        n.process_queue(texting, email, now=NOW + dt.timedelta(hours=1), sms_provider=provider) == 1
    )
    assert provider.sent[0].id == m.id


def test_start_help_and_ordinary_replies(texting, as_user):
    http = as_user("director@demo.example").http
    hdr = {"x-webhook-secret": "hook-secret"}
    start = http.post(
        "/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "START"}, headers=hdr
    ).json()
    assert (
        start["action"] == "ignored"
    )  # never opted in through us: staff must record consent first
    consent(texting)
    http.post("/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "stop"}, headers=hdr)
    back = http.post(
        "/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "Start"}, headers=hdr
    ).json()
    assert back["action"] == "opted_in" and sms.has_consent(texting, PHONE)
    help_ = http.post(
        "/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "HELP"}, headers=hdr
    ).json()
    assert help_["action"] == "help" and "STOP" in help_["reply"]
    other = http.post(
        "/api/webhooks/sms-inbound",
        json={"From": PHONE, "Body": "Can we move the tour?"},
        headers=hdr,
    ).json()
    assert other == {"action": "ignored", "reply": None}


def test_stop_is_honored_even_while_texting_is_off(db, as_user):
    setting(db, "sms_webhook_secret", "hook-secret")
    c = sms.record_opt_in(db, PHONE, "signed_form", "Agreed on the enrollment form to texts")
    db.commit()
    r = as_user("director@demo.example").http.post("/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "STOP"}, headers={"x-webhook-secret": "hook-secret"})  # fmt: skip
    assert r.json()["action"] == "opted_out"
    db.refresh(c)
    assert c.opted_out_at is not None


def test_webhook_needs_the_secret(db, as_user):
    http = as_user("director@demo.example").http
    assert (
        http.post("/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "STOP"}).status_code
        == 503
    )
    setting(db, "sms_webhook_secret", "hook-secret")
    assert http.post("/api/webhooks/sms-inbound", json={"From": PHONE, "Body": "STOP"}, headers={"x-webhook-secret": "wrong"}).status_code == 401  # fmt: skip


def test_webhook_accepts_the_providers_form_encoding(db):
    from fastapi.testclient import TestClient

    from app.main import app

    setting(db, "sms_webhook_secret", "hook-secret")
    sms.record_opt_in(db, PHONE, "signed_form", "Agreed on the enrollment form to texts")
    db.commit()
    r = TestClient(app).post("/api/webhooks/sms-inbound", data={"From": "+13195550142", "Body": "STOP"}, headers={"x-webhook-secret": "hook-secret"})  # fmt: skip
    assert r.status_code == 200 and r.json()["action"] == "opted_out"


def test_recording_consent_needs_wording_source_and_a_real_number(db):
    for kwargs in ({"phone": "12", "source": "signed_form", "wording": "agreed to texts about enrollment"}, {"phone": PHONE, "source": "guess", "wording": "agreed to texts about enrollment"}, {"phone": PHONE, "source": "signed_form", "wording": "yes"}):  # fmt: skip
        with pytest.raises(ValueError):
            sms.record_opt_in(db, **kwargs)
    assert (
        sms.normalize("(319) 555-0142") == "13195550142"
        and sms.normalize("+44 20 7946 0958") == "442079460958"
    )


def test_consent_endpoints_are_managers_only_and_work_while_texting_is_off(db, as_user):
    d = as_user("director@demo.example")
    r = d.post("/api/sms/consents", json={"phone": PHONE, "source": "verbal_logged", "wording": "Parent agreed by phone to texts about enrollment", "name": "Demo Parent"})  # fmt: skip
    assert r.status_code == 201 and r.json()["phone_ending"] == "0142" and "phone" not in r.json()
    assert d.get("/api/sms/status").json()["switched_on"] is False
    assert d.get("/api/sms/status").json()["opted_in"] == 1
    cid = r.json()["id"]
    assert d.post(f"/api/sms/consents/{cid}/opt-out").json()["active"] is False
    assert as_user("teacher@demo.example").get("/api/sms/consents").status_code == 403
    assert d.post("/api/sms/consents", json={"phone": PHONE, "source": "signed_form", "wording": "short"}).status_code == 422  # fmt: skip


def test_no_text_rows_are_created_when_texting_is_off(db):
    assert db.query(Message).filter_by(channel="sms").count() == 0
