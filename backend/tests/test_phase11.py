"""Phase 11: invoices, payments received, hosted checkout, auto-pay. No network: fake provider."""

import datetime as dt
import hashlib
import hmac
import json
import time

import pytest

from app.config import Config
from app.models import (
    AuditEntry,
    AutoPay,
    AutoPayAttempt,
    ChildBilling,
    Invoice,
    Message,
    Payment,
    Setting,
    TemplateVersion,
    utcnow,
)
from app.services import billing, payments
from app.services.payment_providers import PaymentProviderError, StripeProvider, _fake
from tests.test_phase8 import mk_child
from tests.test_phase8 import world as _world  # noqa: F401

MONDAY = "2026-12-07"  # a Monday in the past of "now" so due dates are today


@pytest.fixture(autouse=True)
def fresh_fake():
    _fake.sessions.clear()
    _fake.charges.clear()
    _fake.refunds.clear()  # noqa: E702
    _fake.fail_charges.clear()
    _fake._idem.clear()
    _fake.async_charges = False  # noqa: E702


@pytest.fixture()
def world(_world):  # noqa: F811
    db = _world["db"]
    for c in (_world["a"], _world["b"]):
        db.add(ChildBilling(child_id=c.id, effective_from=dt.date(2025, 1, 1), payer="cca", state_weekly_cents=20000, parent_weekly_cents=5000))  # fmt: skip
    db.merge(Setting(key="payments_enabled", value=True, scope="operations"))
    db.commit()
    for v in db.query(TemplateVersion):
        v.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    return _world


def open_invoice(world, child=None) -> dict:
    d = world["director"]
    r = d.post("/api/billing/generate", json={"period_start": MONDAY})
    assert r.status_code == 200, r.text
    ids = r.json()["created"]
    assert ids
    d.post("/api/billing/issue-all")
    rows = d.get("/api/billing/invoices").json()
    name = (child or world["a"]).name
    return next(x for x in rows if x["child"] == name)


# ---------------------------------------------------------------- generating
def test_weekly_invoice_splits_family_and_state(world):
    d = world["director"]
    res = d.post("/api/billing/generate", json={"period_start": MONDAY}).json()
    assert len(res["created"]) == 2
    inv = d.get(f"/api/billing/invoices/{res['created'][0]}").json()
    assert inv["family_total"] == 5000 and inv["state_total"] == 20000
    assert inv["raw_status"] == "draft" and inv["number"] is None


def test_generate_is_idempotent_and_needs_a_monday(world):
    d = world["director"]
    d.post("/api/billing/generate", json={"period_start": MONDAY})
    again = d.post("/api/billing/generate", json={"period_start": MONDAY}).json()
    assert again["created"] == [] and len(again["skipped"]) == 2
    assert d.post("/api/billing/generate", json={"period_start": "2026-12-08"}).status_code == 409


def test_part_week_is_prorated_by_scheduled_days(world):
    db, a = world["db"], world["a"]
    a.enrolled_from = dt.date(2026, 12, 9)  # Wednesday: 3 of 5 days
    db.commit()
    fam, st, found = billing.amount_for_period(db, a, dt.date(2026, 12, 7), dt.date(2026, 12, 13))
    assert (fam, st, found) == (3000, 12000, True)


def test_no_rate_or_no_parent_is_skipped_with_a_reason(world):
    db = world["db"]
    c = mk_child(db, "No Rate")
    skipped = world["director"].post("/api/billing/generate", json={"period_start": MONDAY}).json()["skipped"]  # fmt: skip
    assert any(s["child"] == c.name and "tuition" in s["reason"] for s in skipped)
    db.add(ChildBilling(child_id=c.id, effective_from=dt.date(2025, 1, 1), payer="private", state_weekly_cents=0, parent_weekly_cents=9000))  # fmt: skip
    db.commit()
    skipped = world["director"].post("/api/billing/generate", json={"period_start": MONDAY}).json()["skipped"]  # fmt: skip
    assert any(s["child"] == c.name and "parent" in s["reason"] for s in skipped)


def test_issue_numbers_invoice_and_queues_generic_email(world):
    inv = open_invoice(world)
    assert inv["number"].startswith("INV-") and inv["raw_status"] == "open"
    msgs = world["db"].query(Message).filter(Message.related_type == "invoice").all()
    assert msgs and all("$" not in (m.body or "") and "50" not in (m.body or "") for m in msgs)
    again = world["director"].post(f"/api/billing/invoices/{inv['id']}/issue")
    assert again.status_code == 409


def test_manual_invoice_with_fee_and_credit(world):
    d = world["director"]
    r = d.post("/api/billing/invoices", json={"child_id": world["a"].id, "lines": [
        {"description": "Registration fee", "amount_cents": 7500},
        {"description": "Sibling credit", "amount_cents": -1500}]})  # fmt: skip
    assert r.status_code == 200 and r.json()["family_total"] == 6000
    bad = d.post("/api/billing/invoices", json={"child_id": world["a"].id, "lines": [{"description": "x", "amount_cents": 0}]})  # fmt: skip
    assert bad.status_code == 409


def test_draft_can_be_edited_but_issued_invoice_cannot(world):
    d = world["director"]
    iid = d.post("/api/billing/generate", json={"period_start": MONDAY}).json()["created"][0]
    r = d.post(f"/api/billing/invoices/{iid}/lines", json={"description": "Late pickup", "amount_cents": 2000})  # fmt: skip
    assert r.json()["family_total"] == 7000
    d.post(f"/api/billing/invoices/{iid}/issue")
    assert d.post(f"/api/billing/invoices/{iid}/lines", json={"description": "x", "amount_cents": 100}).status_code == 409  # fmt: skip


# ---------------------------------------------------------------- manual payments
def test_record_payments_and_status(world):
    d = world["director"]
    inv = open_invoice(world)
    p = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 2000, "method": "cash"})  # fmt: skip
    assert p.json()["status"] in ("partial", "overdue") and p.json()["family_balance"] == 3000
    over = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 3001, "method": "check"})  # fmt: skip
    assert over.status_code == 409
    done = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 3000, "method": "check", "reference": "1042"})  # fmt: skip
    assert done.json()["status"] == "paid"
    st = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 20000, "method": "state"})  # fmt: skip
    assert st.json()["state_outstanding"] == 0 and st.json()["family_balance"] == 0


def test_void_payment_and_void_invoice_rules(world):
    d = world["director"]
    inv = open_invoice(world)
    pid = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 1000, "method": "cash"}).json()["payments"][0]["id"]  # fmt: skip
    assert d.post(f"/api/billing/invoices/{inv['id']}/void", json={"reason": "mistake"}).status_code == 409  # fmt: skip
    assert d.post(f"/api/billing/payments/{pid}/void", json={"reason": "wrong child"}).status_code == 200  # fmt: skip
    assert d.post(f"/api/billing/invoices/{inv['id']}/void", json={"reason": "duplicate"}).json()["status"] == "void"  # fmt: skip


def test_money_screens_are_director_and_admin_only(world):
    for who in ("office", "teacher", "cook"):
        assert world[who].get("/api/billing/summary").status_code == 403
        assert world[who].post("/api/billing/generate", json={"period_start": MONDAY}).status_code == 403  # fmt: skip
    assert world["pa"].get("/api/billing/summary").status_code in (401, 403)


# ---------------------------------------------------------------- parent view and hosted checkout
def test_parent_sees_only_own_open_invoices(world):
    inv_a = open_invoice(world)
    d = world["director"]
    d.post("/api/billing/invoices", json={"child_id": world["a"].id, "lines": [{"description": "Draft only", "amount_cents": 100}]})  # fmt: skip
    mine = world["pa"].get("/api/parent/invoices").json()
    assert [i["id"] for i in mine] == [inv_a["id"]]
    assert "state_total" in mine[0]
    other = next(x for x in d.get("/api/billing/invoices").json() if x["child"] == world["b"].name)
    assert world["pa"].get(f"/api/parent/invoices/{other['id']}").status_code == 404
    assert world["pa"].post(f"/api/parent/invoices/{other['id']}/pay").status_code == 404


def test_checkout_payment_via_fake_page_records_once(world):
    inv = open_invoice(world)
    pa = world["pa"]
    url = pa.post(f"/api/parent/invoices/{inv['id']}/pay").json()["url"]
    sid = url.split("session=")[1]
    assert pa.post("/api/parent/dev/fake-complete", json={"session_id": sid}).json()["result"] == "payment recorded"  # fmt: skip
    again = pa.post("/api/parent/dev/fake-complete", json={"session_id": sid}).json()["result"]
    assert again in ("duplicate payment", "duplicate")
    after = world["director"].get(f"/api/billing/invoices/{inv['id']}").json()
    assert after["family_paid"] == 5000 and after["status"] == "paid"
    assert len([p for p in after["payments"] if p["online"]]) == 1


def test_payments_switch_blocks_checkout(world):
    inv = open_invoice(world)
    world["db"].merge(Setting(key="payments_enabled", value=False, scope="operations"))
    world["db"].commit()
    r = world["pa"].post(f"/api/parent/invoices/{inv['id']}/pay")
    assert r.status_code == 409 and "not turned on" in r.json()["detail"]


def test_sync_after_return_catches_up_without_double_counting(world):
    inv = open_invoice(world)
    pa = world["pa"]
    sid = pa.post(f"/api/parent/invoices/{inv['id']}/pay").json()["url"].split("session=")[1]
    _fake.complete(sid)  # customer paid, webhook not here yet
    assert pa.post(f"/api/parent/checkout/{sid}/sync").json()["result"] == "payment recorded"
    assert pa.post(f"/api/parent/checkout/{sid}/sync").json()["result"] == "duplicate payment"
    assert world["director"].get(f"/api/billing/invoices/{inv['id']}").json()["family_paid"] == 5000


def test_overpayment_and_late_payment_on_void_invoice_are_flagged(world):
    db = world["db"]
    inv_row = open_invoice(world)
    inv = db.get(Invoice, inv_row["id"])
    world["director"].post(f"/api/billing/invoices/{inv.id}/payments", json={"amount_cents": 5000, "method": "cash"})  # fmt: skip
    db.refresh(inv)
    p = payments._record_online(db, inv, 5000, "pi_late_1", utcnow())
    assert p is not None and p.needs_review is True
    db.commit()
    assert world["director"].get("/api/billing/needs-review").json()[0]["amount_cents"] == 5000
    pid = p.id
    assert world["director"].post(f"/api/billing/payments/{pid}/clear-review").status_code == 200


# ---------------------------------------------------------------- webhook
def stripe_cfg(monkeypatch):
    cfg = Config(payments_provider="stripe", stripe_secret_key="sk_test_abc", stripe_webhook_secret="whsec_test", env="development")  # fmt: skip
    monkeypatch.setattr("app.routers.billing.get_config", lambda: cfg)
    return cfg


def signed(payload: dict, secret="whsec_test") -> tuple[bytes, str]:
    body = json.dumps(payload).encode()
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
    return body, f"t={ts},v1={sig}"


def test_webhook_is_404_unless_stripe_is_on_and_rejects_bad_signature(world, monkeypatch):
    c = world["pa"]
    assert c.http.post("/api/webhooks/stripe", content=b"{}").status_code == 404
    stripe_cfg(monkeypatch)
    body, sig = signed({"id": "evt_1", "type": "x"})
    bad = c.http.post("/api/webhooks/stripe", content=body, headers={"stripe-signature": sig.replace("v1=", "v1=00")})  # fmt: skip
    assert bad.status_code == 400
    assert c.http.post("/api/webhooks/stripe", content=body).status_code == 400
    ok = c.http.post("/api/webhooks/stripe", content=body, headers={"stripe-signature": sig})
    assert ok.status_code == 200 and ok.json()["result"] == "ignored"


def test_webhook_ignores_sessions_we_never_started(world, monkeypatch):
    stripe_cfg(monkeypatch)
    ev = {"id": "evt_2", "type": "checkout.session.completed", "data": {"object": {"id": "cs_forged", "payment_status": "paid", "payment_intent": "pi_x", "amount_total": 999999, "metadata": {"invoice_id": "1"}}}}  # fmt: skip
    body, sig = signed(ev)
    r = world["pa"].http.post("/api/webhooks/stripe", content=body, headers={"stripe-signature": sig})  # fmt: skip
    assert r.json()["result"] == "unknown session"
    assert world["db"].query(Payment).count() == 0


def test_webhook_event_replay_is_a_duplicate(world, monkeypatch):
    stripe_cfg(monkeypatch)
    body, sig = signed({"id": "evt_3", "type": "payment_intent.succeeded", "data": {"object": {"id": "pi_none"}}})  # fmt: skip
    h = {"stripe-signature": sig}
    assert world["pa"].http.post("/api/webhooks/stripe", content=body, headers=h).json()["result"] == "not ours"  # fmt: skip
    assert world["pa"].http.post("/api/webhooks/stripe", content=body, headers=h).json()["result"] == "duplicate"  # fmt: skip


# ---------------------------------------------------------------- auto-pay
def enable_autopay(world) -> None:
    pa = world["pa"]
    assert pa.post("/api/parent/autopay/setup", json={"agree": False}).status_code == 409
    sid = (
        pa.post("/api/parent/autopay/setup", json={"agree": True})
        .json()["url"]
        .split("session=")[1]
    )
    assert pa.post("/api/parent/dev/fake-complete", json={"session_id": sid}).json()["result"] == "autopay saved"  # fmt: skip
    v = pa.get("/api/parent/autopay").json()
    assert v["enabled"] and v["last4"] == "4242" and "number" not in json.dumps(v).lower()


def later(db, days=3):
    """3 pm center time, a few days on: after the notice period and the charge hour."""
    from app.services import timeclock as tc

    day = tc.local_date(db, utcnow()) + dt.timedelta(days=days)
    return dt.datetime.combine(day, dt.time(15), tzinfo=tc.tz(db)).astimezone(dt.UTC)


def test_autopay_charges_once_on_due_date_after_notice(world):
    db = world["db"]
    inv = open_invoice(world)
    enable_autopay(world)
    now = later(db)
    out = payments.run_autopay(db, _fake, now)
    db.commit()
    assert out["charged"] == 1 and len(_fake.charges) == 1 and _fake.charges[0]["amount"] == 5000
    assert payments.run_autopay(db, _fake, now)["charged"] == 0  # same day again: nothing
    assert (
        payments.run_autopay(db, _fake, now + dt.timedelta(days=1))["charged"] == 0
    )  # already paid
    assert world["director"].get(f"/api/billing/invoices/{inv['id']}").json()["status"] == "paid"


def test_autopay_waits_out_the_notice_period_and_the_charge_hour(world):
    db = world["db"]
    open_invoice(world)
    enable_autopay(world)
    db.merge(Setting(key="autopay_notice_days", value=5, scope="operations"))
    db.commit()
    assert payments.run_autopay(db, _fake, later(db, 3)) == {"charged": 0, "failed": 0, "waiting": 1}  # fmt: skip
    assert not _fake.charges
    db.merge(Setting(key="autopay_notice_days", value=0, scope="operations"))
    db.commit()
    from app.services import timeclock as tc

    before_hour = dt.datetime.combine(tc.local_date(db, utcnow()), dt.time(6), tzinfo=tc.tz(db)).astimezone(dt.UTC)  # fmt: skip
    assert payments.run_autopay(db, _fake, before_hour)["charged"] == 0


def test_autopay_off_stops_charges(world):
    db = world["db"]
    open_invoice(world)
    enable_autopay(world)
    off = world["pa"].post("/api/parent/autopay/off").json()
    assert off["enabled"] is False
    assert payments.run_autopay(db, _fake, later(db))["charged"] == 0 and not _fake.charges


def test_autopay_failure_retries_daily_up_to_the_limit_then_stops(world):
    db = world["db"]
    open_invoice(world)
    enable_autopay(world)
    _fake.fail_charges.extend(["card declined"] * 5)
    t0 = later(db)
    for i in range(5):
        payments.run_autopay(db, _fake, t0 + dt.timedelta(days=i))
        db.commit()
    attempts = db.query(AutoPayAttempt).all()
    assert len(attempts) == 3 and all(a.status == "failed" for a in attempts)  # max 3 tries
    assert len(_fake.charges) == 3


def test_async_bank_charge_stays_processing_until_the_event(world, monkeypatch):
    db = world["db"]
    inv = open_invoice(world)
    enable_autopay(world)
    _fake.async_charges = True
    payments.run_autopay(db, _fake, later(db))
    db.commit()
    att = db.query(AutoPayAttempt).one()
    assert att.status == "processing"
    assert world["director"].get(f"/api/billing/invoices/{inv['id']}").json()["family_paid"] == 0
    stripe_cfg(monkeypatch)
    ev = {"id": "evt_ok", "type": "payment_intent.succeeded", "data": {"object": {"id": att.provider_ref}}}  # fmt: skip
    body, sig = signed(ev)
    r = world["pa"].http.post("/api/webhooks/stripe", content=body, headers={"stripe-signature": sig})  # fmt: skip
    assert r.json()["result"] == "autopay recorded"
    assert world["director"].get(f"/api/billing/invoices/{inv['id']}").json()["family_paid"] == 5000


def test_autopay_never_charges_when_payments_are_switched_off(world):
    db = world["db"]
    open_invoice(world)
    enable_autopay(world)
    db.merge(Setting(key="payments_enabled", value=False, scope="operations"))
    db.commit()
    assert payments.run_autopay(db, _fake, later(db)) == {"charged": 0, "failed": 0, "waiting": 0}


def test_autopay_records_consent_and_keeps_no_card_numbers(world):
    enable_autopay(world)
    ap = world["db"].query(AutoPay).one()
    assert ap.consent_hash == payments.CONSENT_HASH and ap.consented_at and ap.last4 == "4242"


# ---------------------------------------------------------------- refunds
def paid_online(world):
    inv = open_invoice(world)
    sid = (
        world["pa"].post(f"/api/parent/invoices/{inv['id']}/pay").json()["url"].split("session=")[1]
    )
    world["pa"].post("/api/parent/dev/fake-complete", json={"session_id": sid})
    return inv, world["director"].get(f"/api/billing/invoices/{inv['id']}").json()["payments"][0]


def test_refund_online_payment_partially_then_not_beyond(world, monkeypatch):
    monkeypatch.setattr("app.routers.billing.get_payment_provider", lambda cfg: _fake)
    inv, pay = paid_online(world)
    d = world["director"]
    r = d.post(f"/api/billing/payments/{pay['id']}/refund", json={"amount_cents": 1500, "note": "billing error"})  # fmt: skip
    assert r.status_code == 200 and r.json()["family_paid"] == 3500
    assert d.post(f"/api/billing/payments/{pay['id']}/refund", json={"amount_cents": 3501}).status_code == 409  # fmt: skip
    assert d.post(f"/api/billing/payments/{pay['id']}/void", json={"reason": "no way"}).status_code == 409  # fmt: skip
    assert world["office"].post(f"/api/billing/payments/{pay['id']}/refund", json={"amount_cents": 1}).status_code == 403  # fmt: skip
    assert len(_fake.refunds) == 1


def test_desk_payment_cannot_be_refunded_through_the_provider(world):
    d = world["director"]
    inv = open_invoice(world)
    pid = d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 1000, "method": "cash"}).json()["payments"][0]["id"]  # fmt: skip
    r = d.post(f"/api/billing/payments/{pid}/refund", json={"amount_cents": 1000})
    assert r.status_code == 409


# ---------------------------------------------------------------- provider safety and privacy
def test_live_stripe_keys_are_refused_by_default():
    with pytest.raises(PaymentProviderError):
        StripeProvider("sk_live_abc", "whsec_x")
    with pytest.raises(PaymentProviderError):
        StripeProvider("garbage", "whsec_x")
    assert StripeProvider("sk_test_abc", "whsec_x").test_mode is True


def test_production_checks_cover_stripe_settings():
    base = dict(
        env="production", payments_provider="stripe", public_base_url="https://ops.example.org"
    )
    cfg = Config(**base, stripe_secret_key="sk_live_abc", stripe_webhook_secret="")
    text = " ".join(cfg.production_problems())
    assert "STRIPE_WEBHOOK_SECRET" in text and "live Stripe key" in text
    assert "fake" not in " ".join(Config(env="development").production_problems())


def test_fake_provider_is_refused_in_production():
    from app.services.payment_providers import get_payment_provider

    with pytest.raises(PaymentProviderError):
        get_payment_provider(Config(env="production", payments_provider="fake"))


def test_audit_trail_has_ids_and_amounts_but_no_card_data(world):
    inv = open_invoice(world)
    pa = world["pa"]
    pa.post(f"/api/parent/invoices/{inv['id']}/pay")
    enable_autopay(world)
    blob = " ".join(f"{a.action} {a.before} {a.after}" for a in world["db"].query(AuditEntry))
    for bad in ("4242", "pm_fake", "cus_fake", "visa"):
        assert bad not in blob
    assert "billing.checkout_started" in blob


def test_summary_counts_outstanding_overdue_and_collected(world):
    d = world["director"]
    inv = open_invoice(world)
    s = d.get("/api/billing/summary").json()
    assert s["open_invoices"] == 2 and s["family_outstanding"] == 10000 and s["state_outstanding"] == 40000  # fmt: skip
    d.post(f"/api/billing/invoices/{inv['id']}/payments", json={"amount_cents": 5000, "method": "cash"})  # fmt: skip
    s = d.get("/api/billing/summary").json()
    assert s["family_outstanding"] == 5000 and s["collected_30_days"] == 5000


# ---------------------------------------------------------------- weekly and monthly side by side
def test_each_child_can_be_billed_weekly_or_monthly(world):
    d, a, b = world["director"], world["a"], world["b"]
    assert d.put(f"/api/billing/children/{b.id}/frequency", json={"frequency": "monthly"}).json()["effective"] == "monthly"  # fmt: skip
    wk = d.post("/api/billing/generate", json={"period_start": MONDAY}).json()
    assert len(wk["created"]) == 1 and wk["billed_on_other_schedule"] == 1
    mo = d.post("/api/billing/generate", json={"period_start": "2026-12-01", "frequency": "monthly"}).json()  # fmt: skip
    assert len(mo["created"]) == 1 and mo["period_end"] == "2026-12-31"
    inv = d.get(f"/api/billing/invoices/{mo['created'][0]}").json()
    assert inv["child"] == b.name and inv["family_total"] == 23000  # 23 weekdays x $10
    bad = d.post(
        "/api/billing/generate", json={"period_start": "2026-12-07", "frequency": "monthly"}
    )
    assert bad.status_code == 409
    sched = d.get("/api/billing/schedules").json()
    assert sched["default"] == "weekly" and {c["name"]: c["effective"] for c in sched["children"]}[a.name] == "weekly"  # fmt: skip
    assert d.put(f"/api/billing/children/{b.id}/frequency", json={"frequency": None}).json()["effective"] == "weekly"  # fmt: skip
    assert world["office"].put(f"/api/billing/children/{b.id}/frequency", json={"frequency": "weekly"}).status_code == 403  # fmt: skip
    assert d.put(f"/api/billing/children/{b.id}/frequency", json={"frequency": "daily"}).status_code == 422  # fmt: skip


def test_legal_name_default():
    from app.services.settings_service import DEFAULTS

    assert DEFAULTS["center_legal_name"][0] == "Rayan Academy"


# ---------------------------------------------------------------- director cancels auto-pay
def test_director_can_cancel_any_autopay_and_charges_stop(world):
    db = world["db"]
    open_invoice(world)
    enable_autopay(world)
    d = world["director"]
    listed = d.get("/api/billing/autopay").json()
    assert len(listed) == 1
    gid = listed[0]["guardian_id"]
    assert world["office"].post(f"/api/billing/autopay/{gid}/cancel", json={"reason": "family request"}).status_code == 403  # fmt: skip
    assert d.post(f"/api/billing/autopay/{gid}/cancel", json={"reason": "x"}).status_code == 422
    assert d.post(f"/api/billing/autopay/{gid}/cancel", json={"reason": "Family asked by phone"}).status_code == 200  # fmt: skip
    assert d.get("/api/billing/autopay").json() == []
    assert d.post(f"/api/billing/autopay/{gid}/cancel", json={"reason": "again please"}).status_code == 404  # fmt: skip
    view = world["pa"].get("/api/parent/autopay").json()
    assert view["enabled"] is False and view["turned_off_by_center"] is True
    assert payments.run_autopay(db, _fake, later(db))["charged"] == 0 and not _fake.charges
    blob = " ".join(f"{a.action} {a.after}" for a in db.query(AuditEntry))
    assert "billing.autopay_cancelled_by_staff" in blob and "Family asked by phone" not in blob
