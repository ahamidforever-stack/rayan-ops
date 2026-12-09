"""Online payments and auto-pay on top of the billing service.

Card and bank details are typed on the provider's hosted pages. We keep only the provider's ids
and the card brand and last four digits. Everything that moves money is idempotent: a payment is
keyed by the provider's payment id (unique), an auto-pay charge by invoice and day, and every
webhook event by its event id."""

import datetime as dt
import hashlib
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Config
from ..models import (
    AutoPay,
    AutoPayAttempt,
    Child,
    Guardian,
    Invoice,
    Payment,
    PaymentSession,
    User,
    WebhookEvent,
)
from . import billing
from . import timeclock as tc
from .billing import BillingError, balances
from .payment_providers import PaymentProvider, PaymentProviderError
from .settings_service import get_setting

AUTOPAY_CONSENT = (
    "I authorize Rayan Academy to charge the payment method I save on the secure payment page "
    "for my child's tuition invoices on each invoice's due date, for the full amount I owe on "
    "that invoice (after any payments or credits). I can turn auto-pay off at any time in the "
    "family portal, and I can ask the center to refund a charge made in error. My card or bank "
    "details are held by the payment provider, not by the center."
)
CONSENT_HASH = hashlib.sha256(AUTOPAY_CONSENT.encode()).hexdigest()


def _need_enabled(db: Session) -> None:
    if not get_setting(db, "payments_enabled"):
        raise BillingError("online payments are not turned on yet; please pay at the front desk")


def _cust(db: Session, provider: PaymentProvider, g: Guardian) -> AutoPay:
    ap = db.query(AutoPay).filter_by(guardian_id=g.id).first()
    if ap is None:
        ap = AutoPay(guardian_id=g.id)
        db.add(ap)
    if not ap.customer_id:
        ap.customer_id = provider.create_customer(g.email or "", g.name, g.id)
    db.flush()
    return ap


def _urls(cfg: Config, what: str) -> tuple[str, str]:
    base = cfg.public_base_url.rstrip("/")
    return (
        f"{base}/?pay=done&what={what}&session_id={{CHECKOUT_SESSION_ID}}",
        f"{base}/?pay=cancelled&what={what}",
    )


# ---------------------------------------------------------------- pay an invoice
def start_checkout(
    db: Session, provider: PaymentProvider, cfg: Config, g: Guardian, inv: Invoice
) -> str:
    _need_enabled(db)
    if inv.guardian_id != g.id:
        raise BillingError("invoice not found")
    if inv.status != "open":
        raise BillingError("this invoice cannot be paid online")
    owe = balances(inv)["family_balance"]
    if owe <= 0:
        raise BillingError("nothing is owed on this invoice")
    ap = _cust(db, provider, g)
    child = db.get(Child, inv.child_id)
    ok, cancel = _urls(cfg, "invoice")
    try:
        sid, url = provider.create_payment_session(
            ap.customer_id, g.email or "", f"Tuition {inv.number} for {child.name if child else 'your child'}",
            owe, ok, cancel, f"inv-{inv.id}",
        )  # fmt: skip
    except PaymentProviderError as e:
        raise BillingError(str(e)) from e
    db.add(
        PaymentSession(
            id=sid, kind="payment", guardian_id=g.id, invoice_id=inv.id, amount_cents=owe
        )
    )
    return url


def _record_online(db: Session, inv: Invoice, amount: int, ref: str, now: dt.datetime, method: str = "card") -> Payment | None:  # fmt: skip
    """Idempotent: the provider's payment id can only be recorded once."""
    if db.query(Payment).filter_by(provider_ref=ref).first():
        return None
    b = balances(inv)
    flag = inv.status != "open" or amount > max(b["family_balance"], 0)
    p = Payment(invoice_id=inv.id, payer="family", amount_cents=amount, method=method, received_on=tc.local_date(db, now), provider_ref=ref, reference=ref[-12:], needs_review=flag)  # fmt: skip
    try:
        with db.begin_nested():
            inv.payments.append(p)
            db.flush()
    except IntegrityError:
        return None  # another request recorded it first
    billing._email(db, inv, "parent_payment_received", now, f"receipt-{p.id}")
    return p


# ---------------------------------------------------------------- auto-pay setup
def start_autopay_setup(db: Session, provider: PaymentProvider, cfg: Config, g: Guardian, agreed: bool, ip: str | None, now: dt.datetime) -> str:  # fmt: skip
    _need_enabled(db)
    if not agreed:
        raise BillingError("please tick the box to agree to auto-pay")
    ap = _cust(db, provider, g)
    ok, cancel = _urls(cfg, "autopay")
    try:
        sid, url = provider.create_setup_session(
            ap.customer_id or "", ok, cancel, f"autopay-{g.id}"
        )
    except PaymentProviderError as e:
        raise BillingError(str(e)) from e
    db.add(PaymentSession(id=sid, kind="setup", guardian_id=g.id))
    ap.consent_hash, ap.consent_ip = CONSENT_HASH, (ip or "")[:64]
    return url


def _finish_setup(db: Session, provider: PaymentProvider, ps: PaymentSession, session: dict[str, Any], now: dt.datetime) -> None:  # fmt: skip
    if ps.completed_at:
        return
    ap = db.query(AutoPay).filter_by(guardian_id=ps.guardian_id).first()
    if ap is None or ap.consent_hash != CONSENT_HASH:
        raise BillingError("auto-pay agreement was not recorded")
    info = provider.setup_result(session)
    ap.payment_method_id, ap.brand, ap.last4 = info["payment_method_id"], info.get("brand"), info.get("last4")  # fmt: skip
    ap.exp_month, ap.exp_year = info.get("exp_month"), info.get("exp_year")
    ap.enabled, ap.consented_at, ap.disabled_at = True, now, None
    ps.completed_at = now


def disable_autopay(db: Session, g: Guardian, now: dt.datetime, reason: str | None = None) -> None:
    ap = db.query(AutoPay).filter_by(guardian_id=g.id).first()
    if ap is None or not ap.enabled:
        raise BillingError("auto-pay is not on")
    ap.enabled, ap.disabled_at, ap.disabled_reason = (
        False,
        now,
        (reason or "Turned off by the parent")[:250],
    )


def autopay_view(db: Session, g: Guardian) -> dict:
    ap = db.query(AutoPay).filter_by(guardian_id=g.id).first()
    return {
        "available": bool(get_setting(db, "payments_enabled")),
        "enabled": bool(ap and ap.enabled), "brand": ap.brand if ap and ap.enabled else None,
        "last4": ap.last4 if ap and ap.enabled else None,
        "exp_month": ap.exp_month if ap and ap.enabled else None,
        "exp_year": ap.exp_year if ap and ap.enabled else None, "consent_text": AUTOPAY_CONSENT, "turned_off_by_center": bool(ap and not ap.enabled and ap.disabled_reason and ap.disabled_reason.startswith("Cancelled by the center")),
    }  # fmt: skip


# ---------------------------------------------------------------- webhooks
def handle_event(
    db: Session,
    provider: PaymentProvider,
    event: dict[str, Any],
    now: dt.datetime,
    *,
    record_event: bool = True,
) -> str:
    """Returns what happened. Unknown events are acknowledged and ignored."""
    eid, etype = str(event.get("id", "")), str(event.get("type", ""))
    if not eid:
        raise BillingError("event has no id")
    if record_event:
        try:
            with db.begin_nested():
                db.add(WebhookEvent(event_id=eid, type=etype[:80]))
                db.flush()
        except IntegrityError:
            return "duplicate"
    obj = (event.get("data") or {}).get("object") or {}
    if etype in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        ps = db.get(PaymentSession, str(obj.get("id", "")))
        if ps is None:
            return "unknown session"  # we never started it: ignore, never trust metadata
        if ps.kind == "setup":
            _finish_setup(db, provider, ps, obj, now)
            return "autopay saved"
        if obj.get("payment_status") != "paid":
            return "not paid yet"
        if ps.completed_at:
            return "duplicate payment"
        pi = obj.get("payment_intent")
        pi = pi.get("id") if isinstance(pi, dict) else pi
        inv = db.get(Invoice, ps.invoice_id) if ps.invoice_id else None
        if not pi or inv is None:
            return "ignored"
        paid = int(obj.get("amount_total") or ps.amount_cents or 0)
        ps.completed_at = now
        return "payment recorded" if _record_online(db, inv, paid, str(pi), now) else "duplicate payment"  # fmt: skip
    if etype in ("payment_intent.succeeded", "payment_intent.payment_failed"):
        pi = str(obj.get("id", ""))
        att = db.query(AutoPayAttempt).filter_by(provider_ref=pi).first()
        if att is None:
            return "not ours"  # checkout payments are recorded by the session event
        inv = db.get(Invoice, att.invoice_id)
        if inv is None:
            return "ignored"
        if etype.endswith("succeeded"):
            att.status = "succeeded"
            _record_online(db, inv, att.amount_cents, pi, now)
            return "autopay recorded"
        att.status, att.error = "failed", "the payment did not go through"
        _failed_email(db, inv, now, att.attempt_on)
        return "autopay failed"
    return "ignored"


def _failed_email(db: Session, inv: Invoice, now: dt.datetime, day: dt.date) -> None:
    billing._email(
        db, inv, "parent_payment_failed", now, f"autopay-fail-{inv.id}-{day.isoformat()}"
    )


# ---------------------------------------------------------------- the daily auto-pay run
def run_autopay(db: Session, provider: PaymentProvider, now: dt.datetime) -> dict[str, int]:
    out = {"charged": 0, "failed": 0, "waiting": 0}
    if not get_setting(db, "payments_enabled"):
        return out
    today = tc.local_date(db, now)
    if tc.local_hour(db, now) < int(get_setting(db, "autopay_charge_hour")):
        return out
    notice = dt.timedelta(days=int(get_setting(db, "autopay_notice_days")))
    max_tries = int(get_setting(db, "autopay_max_attempts"))
    q = db.query(Invoice).filter(Invoice.status == "open", Invoice.due_date <= today)
    for inv in q.order_by(Invoice.id):
        ap = db.query(AutoPay).filter_by(guardian_id=inv.guardian_id, enabled=True).first()
        if ap is None or not ap.payment_method_id or not ap.customer_id or inv.issued_at is None:
            continue
        if tc.local_date(db, inv.issued_at) + notice > today:
            out["waiting"] += 1
            continue
        owe = balances(inv)["family_balance"]
        tries = db.query(AutoPayAttempt).filter_by(invoice_id=inv.id).all()
        if owe <= 0 or any(t.status in ("processing", "succeeded") for t in tries):
            continue
        if len(tries) >= max_tries or any(t.attempt_on == today for t in tries):
            continue
        key = f"autopay-{inv.id}-{today.isoformat()}"
        att = AutoPayAttempt(
            invoice_id=inv.id, attempt_on=today, amount_cents=owe, status="processing"
        )
        try:
            with db.begin_nested():
                db.add(att)
                db.flush()  # the unique (invoice, day) row is our lock
        except IntegrityError:
            continue
        child = db.get(Child, inv.child_id)
        res = provider.charge_off_session(ap.customer_id, ap.payment_method_id, owe, f"Tuition {inv.number} for {child.name if child else ''}", key, f"inv-{inv.id}")  # fmt: skip
        att.provider_ref = res.payment_intent_id
        if res.status == "succeeded" and res.payment_intent_id:
            att.status = "succeeded"
            _record_online(db, inv, owe, res.payment_intent_id, now)
            out["charged"] += 1
        elif res.status == "processing":
            att.status = "processing"  # a bank debit settles later; the webhook finishes it
            out["charged"] += 1
        else:
            att.status, att.error = "failed", (res.error or "declined")[:200]
            _failed_email(db, inv, now, today)
            out["failed"] += 1
    return out


# ---------------------------------------------------------------- refunds
def refund(db: Session, provider: PaymentProvider, user: User, now: dt.datetime, pay: Payment, amount_cents: int, note: str | None) -> Payment:  # fmt: skip
    if pay.kind != "payment" or pay.voided or pay.payer != "family":
        raise BillingError("only a received family payment can be refunded")
    if not pay.provider_ref:
        raise BillingError("a payment taken at the desk is corrected by voiding it")
    already = sum(-r.amount_cents for r in pay.invoice.payments if r.refunds_payment_id == pay.id and not r.voided)  # fmt: skip
    if amount_cents <= 0 or amount_cents > pay.amount_cents - already:
        raise BillingError(f"that is more than can be refunded ({billing.money(pay.amount_cents - already)})")  # fmt: skip
    key = f"refund-{pay.id}-{already}-{amount_cents}"
    try:
        rid = provider.refund(pay.provider_ref, amount_cents, key)
    except PaymentProviderError as e:
        raise BillingError(str(e)) from e
    r = Payment(invoice_id=pay.invoice_id, kind="refund", payer="family", amount_cents=-amount_cents, method=pay.method, received_on=tc.local_date(db, now), provider_ref=rid, reference=rid[-12:], refunds_payment_id=pay.id, note=note, recorded_by_id=user.id)  # fmt: skip
    pay.invoice.payments.append(r)
    db.flush()
    return r


def sync_session(
    db: Session, provider: PaymentProvider, g: Guardian, session_id: str, now: dt.datetime
) -> str:
    """When a family comes back from the hosted page before the webhook has arrived, ask the
    provider directly. Safe to repeat: payments and setups are recorded once."""
    ps = db.get(PaymentSession, session_id)
    if ps is None or ps.guardian_id != g.id:
        raise BillingError("checkout not found")
    try:
        obj = provider.retrieve_session(session_id)
    except PaymentProviderError as e:
        raise BillingError(str(e)) from e
    if obj.get("status") != "complete":
        return "not finished"
    ev = {"id": f"sync-{session_id}", "type": "checkout.session.completed", "data": {"object": obj}}
    return handle_event(db, provider, ev, now, record_event=False)
