"""Payment providers. `fake` never leaves this computer (development, tests, demos).
`stripe` uses Stripe-hosted pages: card and bank details are typed on Stripe's pages and never
reach this system; we only keep Stripe's ids and the card's brand and last four digits.

Only Stripe TEST keys are accepted unless STRIPE_ALLOW_LIVE is deliberately set."""

import itertools
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import Config

log = logging.getLogger("rayan.payments")


class PaymentProviderError(Exception):
    """The provider refused or could not be reached; the message is safe to show."""


@dataclass
class ChargeResult:
    status: str  # succeeded | processing | failed
    payment_intent_id: str | None = None
    error: str | None = None


class PaymentProvider(Protocol):
    name: str
    test_mode: bool

    def create_customer(self, email: str, name: str, guardian_id: int) -> str: ...
    def create_payment_session(self, customer_id: str | None, email: str, description: str, amount_cents: int, success_url: str, cancel_url: str, reference: str) -> tuple[str, str]: ...  # fmt: skip
    def create_setup_session(self, customer_id: str, success_url: str, cancel_url: str, reference: str) -> tuple[str, str]: ...  # fmt: skip
    def retrieve_session(self, session_id: str) -> dict[str, Any]: ...
    def setup_result(self, session: dict[str, Any]) -> dict[str, Any]: ...
    def charge_off_session(self, customer_id: str, payment_method_id: str, amount_cents: int, description: str, idempotency_key: str, reference: str) -> ChargeResult: ...  # fmt: skip
    def refund(self, payment_intent_id: str, amount_cents: int, idempotency_key: str) -> str: ...
    def verify_webhook(self, payload: bytes, signature: str | None) -> dict[str, Any]: ...


# ---------------------------------------------------------------- fake
@dataclass
class FakeProvider:
    """In-memory stand-in. `fail_charges` lets a test or demo make the next charges fail."""

    name: str = "fake"
    test_mode: bool = True
    sessions: dict[str, dict[str, Any]] = field(default_factory=dict)
    charges: list[dict[str, Any]] = field(default_factory=list)
    refunds: list[dict[str, Any]] = field(default_factory=list)
    fail_charges: list[str] = field(default_factory=list)  # error texts, used first-in first-out
    async_charges: bool = False  # make charges "processing" (like a bank debit)
    _ids: Any = field(default_factory=lambda: itertools.count(1))
    _idem: dict[str, ChargeResult] = field(default_factory=dict)

    def _id(self, prefix: str) -> str:
        return f"{prefix}_fake_{next(self._ids)}"

    def create_customer(self, email: str, name: str, guardian_id: int) -> str:
        return self._id("cus")

    def create_payment_session(
        self, customer_id, email, description, amount_cents, success_url, cancel_url, reference
    ):  # type: ignore[no-untyped-def]  # noqa: E501
        sid = self._id("cs")
        self.sessions[sid] = {"id": sid, "mode": "payment", "amount_total": amount_cents, "customer": customer_id, "payment_status": "unpaid", "reference": reference, "success_url": success_url}  # fmt: skip
        return sid, f"/fake-checkout?session={sid}"

    def create_setup_session(self, customer_id, success_url, cancel_url, reference):  # type: ignore[no-untyped-def]
        sid = self._id("cs")
        self.sessions[sid] = {"id": sid, "mode": "setup", "customer": customer_id, "payment_status": "no_payment_required", "status": "open", "reference": reference, "success_url": success_url}  # fmt: skip
        return sid, f"/fake-checkout?session={sid}"

    def complete(self, session_id: str, *, paid: bool = True) -> dict[str, Any]:
        """What the customer pressing "Pay" on the hosted page would cause. Returns the event."""
        s = self.sessions.get(session_id)
        if s is None:
            raise PaymentProviderError("unknown checkout")
        if s["mode"] == "payment":
            s["payment_status"] = "paid" if paid else "unpaid"
            s.setdefault("payment_intent", self._id("pi"))
        else:
            s["status"] = "complete"
            s.setdefault("setup_intent", self._id("seti"))
            s.setdefault("pm", self._id("pm"))
        s["status"] = "complete"
        return {
            "id": self._id("evt"),
            "type": "checkout.session.completed",
            "data": {"object": dict(s)},
        }

    def retrieve_session(self, session_id: str) -> dict[str, Any]:
        if session_id not in self.sessions:
            raise PaymentProviderError("unknown checkout")
        return dict(self.sessions[session_id])

    def setup_result(self, session: dict[str, Any]) -> dict[str, Any]:
        pm = session.get("pm") or self.sessions.get(session["id"], {}).get("pm")
        if not pm:
            raise PaymentProviderError("no payment method was saved")
        return {
            "payment_method_id": pm,
            "brand": "visa",
            "last4": "4242",
            "exp_month": 12,
            "exp_year": 2030,
        }

    def charge_off_session(
        self, customer_id, payment_method_id, amount_cents, description, idempotency_key, reference
    ):  # type: ignore[no-untyped-def]  # noqa: E501
        if idempotency_key in self._idem:
            return self._idem[idempotency_key]
        if self.fail_charges:
            res = ChargeResult("failed", None, self.fail_charges.pop(0))
        else:
            pi = self._id("pi")
            res = ChargeResult("processing" if self.async_charges else "succeeded", pi)
        self._idem[idempotency_key] = res
        self.charges.append({"customer": customer_id, "pm": payment_method_id, "amount": amount_cents, "key": idempotency_key, "result": res.status, "ref": reference})  # fmt: skip
        return res

    def refund(self, payment_intent_id: str, amount_cents: int, idempotency_key: str) -> str:
        for r in self.refunds:
            if r["key"] == idempotency_key:
                return r["id"]
        rid = self._id("re")
        self.refunds.append(
            {"id": rid, "pi": payment_intent_id, "amount": amount_cents, "key": idempotency_key}
        )
        return rid

    def verify_webhook(self, payload: bytes, signature: str | None) -> dict[str, Any]:
        raise PaymentProviderError("the fake provider has no webhooks; use the fake checkout page")


# ---------------------------------------------------------------- stripe
class StripeProvider:
    name = "stripe"

    def __init__(self, secret_key: str, webhook_secret: str, allow_live: bool = False):
        if secret_key.startswith(("sk_live_", "rk_live_")) and not allow_live:
            raise PaymentProviderError("a live Stripe key was given; only test keys are allowed until live mode is approved")  # fmt: skip
        if not secret_key.startswith(("sk_test_", "rk_test_", "sk_live_", "rk_live_")):
            raise PaymentProviderError("the Stripe key looks wrong")
        import stripe

        self.stripe = stripe
        self.client = stripe.StripeClient(secret_key)
        self.webhook_secret = webhook_secret
        self.test_mode = secret_key.startswith(("sk_test_", "rk_test_"))

    def _wrap(self, fn):  # type: ignore[no-untyped-def]
        try:
            return fn()
        except self.stripe.StripeError as e:
            log.warning("stripe error: %s", type(e).__name__)
            raise PaymentProviderError(getattr(e, "user_message", None) or "the payment service could not complete that") from e  # fmt: skip

    def create_customer(self, email: str, name: str, guardian_id: int) -> str:
        c = self._wrap(lambda: self.client.customers.create(params={"email": email, "name": name, "metadata": {"guardian_id": str(guardian_id)}}))  # fmt: skip
        return c.id

    def create_payment_session(
        self, customer_id, email, description, amount_cents, success_url, cancel_url, reference
    ):  # type: ignore[no-untyped-def]  # noqa: E501
        params: dict[str, Any] = {
            "mode": "payment", "success_url": success_url, "cancel_url": cancel_url,
            "client_reference_id": reference,
            "payment_method_types": ["card", "us_bank_account"],
            "line_items": [{"quantity": 1, "price_data": {"currency": "usd", "unit_amount": amount_cents, "product_data": {"name": description}}}],  # fmt: skip
            "payment_intent_data": {"metadata": {"reference": reference}},
        }  # fmt: skip
        if customer_id:
            params["customer"] = customer_id
        else:
            params["customer_email"] = email
        s = self._wrap(lambda: self.client.checkout.sessions.create(params=params))
        return s.id, s.url

    def create_setup_session(self, customer_id, success_url, cancel_url, reference):  # type: ignore[no-untyped-def]
        params = {"mode": "setup", "customer": customer_id, "success_url": success_url, "cancel_url": cancel_url, "client_reference_id": reference, "payment_method_types": ["card", "us_bank_account"]}  # fmt: skip
        s = self._wrap(lambda: self.client.checkout.sessions.create(params=params))
        return s.id, s.url

    def retrieve_session(self, session_id: str) -> dict[str, Any]:
        s = self._wrap(lambda: self.client.checkout.sessions.retrieve(session_id))
        return json.loads(str(s)) if not hasattr(s, "to_dict") else s.to_dict()

    def setup_result(self, session: dict[str, Any]) -> dict[str, Any]:
        si_id = session.get("setup_intent")
        if isinstance(si_id, dict):
            si_id = si_id.get("id")
        if not si_id:
            raise PaymentProviderError("no payment method was saved")
        si = self._wrap(lambda: self.client.setup_intents.retrieve(si_id))
        pm_id = si.payment_method if isinstance(si.payment_method, str) else si.payment_method.id
        pm = self._wrap(lambda: self.client.payment_methods.retrieve(pm_id))
        if pm.type == "card" and pm.card:
            return {"payment_method_id": pm.id, "brand": pm.card.brand, "last4": pm.card.last4, "exp_month": pm.card.exp_month, "exp_year": pm.card.exp_year}  # fmt: skip
        bank = pm.us_bank_account
        return {"payment_method_id": pm.id, "brand": "bank", "last4": getattr(bank, "last4", None), "exp_month": None, "exp_year": None}  # fmt: skip

    def charge_off_session(
        self, customer_id, payment_method_id, amount_cents, description, idempotency_key, reference
    ):  # type: ignore[no-untyped-def]  # noqa: E501
        try:
            pi = self.client.payment_intents.create(
                params={
                    "amount": amount_cents,
                    "currency": "usd",
                    "customer": customer_id,
                    "payment_method": payment_method_id,
                    "off_session": True,
                    "confirm": True,
                    "description": description,
                    "metadata": {"reference": reference},
                },  # fmt: skip
                options={"idempotency_key": idempotency_key},
            )
        except self.stripe.CardError as e:
            return ChargeResult("failed", getattr(e, "payment_intent", {}) and e.payment_intent.get("id"), (e.user_message or "the card was declined")[:200])  # fmt: skip
        except self.stripe.StripeError as e:
            log.warning("stripe error on charge: %s", type(e).__name__)
            return ChargeResult("failed", None, "the payment service could not complete the charge")
        status = {"succeeded": "succeeded", "processing": "processing"}.get(pi.status, "failed")
        return ChargeResult(status, pi.id, None if status != "failed" else "the payment needs the family's attention")  # fmt: skip

    def refund(self, payment_intent_id: str, amount_cents: int, idempotency_key: str) -> str:
        r = self._wrap(lambda: self.client.refunds.create(params={"payment_intent": payment_intent_id, "amount": amount_cents}, options={"idempotency_key": idempotency_key}))  # fmt: skip
        return r.id

    def verify_webhook(self, payload: bytes, signature: str | None) -> dict[str, Any]:
        if not signature:
            raise PaymentProviderError("missing signature")
        try:
            ev = self.stripe.Webhook.construct_event(payload, signature, self.webhook_secret)
        except (ValueError, self.stripe.SignatureVerificationError) as e:
            raise PaymentProviderError("bad signature") from e
        return json.loads(str(ev)) if not hasattr(ev, "to_dict") else ev.to_dict()


# ---------------------------------------------------------------- choosing
_fake = FakeProvider()


def get_payment_provider(cfg: Config) -> PaymentProvider:
    if cfg.payments_provider == "stripe":
        return StripeProvider(
            cfg.stripe_secret_key, cfg.stripe_webhook_secret, cfg.stripe_allow_live
        )
    if cfg.is_production:
        raise PaymentProviderError("the fake payment provider cannot be used in production")
    return _fake
