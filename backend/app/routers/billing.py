"""Phase 11: invoices, payments received, refunds and auto-pay status (director and admin only)."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import require_roles
from ..models import AutoPay, AutoPayAttempt, Child, Guardian, Invoice, Payment, Role, User, utcnow
from ..services import audit, billing, payments
from ..services import timeclock as tc
from ..services.billing import BillingError
from ..services.payment_providers import PaymentProviderError, get_payment_provider

router = APIRouter(prefix="/api/billing", tags=["billing"])
DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except BillingError as e:
        raise HTTPException(409, str(e)) from e


def _inv(db: Session, invoice_id: int) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(404, "invoice not found")
    return inv


def _today(db: Session) -> dt.date:
    return tc.local_date(db, utcnow())


class LineIn(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    amount_cents: int
    payer: str = "family"


class GenerateIn(BaseModel):
    period_start: dt.date
    frequency: str | None = Field(default=None, pattern="^(weekly|monthly)$")


class FrequencyIn(BaseModel):
    frequency: str | None = Field(
        default=None, pattern="^(weekly|monthly)$"
    )  # none = center default


class ManualIn(BaseModel):
    child_id: int
    guardian_id: int | None = None
    lines: list[LineIn]
    due_date: dt.date | None = None
    memo: str | None = Field(default=None, max_length=300)


class PayIn(BaseModel):
    amount_cents: int
    method: str
    received_on: dt.date | None = None
    reference: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=250)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=250)


class RefundIn(BaseModel):
    amount_cents: int
    note: str | None = Field(default=None, max_length=250)


@router.get("/summary")
def summary(db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> dict:
    return billing.summary(db, _today(db)) | {"payments_provider": get_config().payments_provider}


@router.get("/invoices")
def invoices(status: str | None = None, child_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> list[dict]:  # fmt: skip
    today = _today(db)
    q = db.query(Invoice)
    if child_id:
        q = q.filter(Invoice.child_id == child_id)
    rows = [billing.row(db, i, today) for i in q.order_by(Invoice.id.desc()).limit(500)]
    return [r for r in rows if not status or r["status"] == status]


@router.get("/invoices/{invoice_id}")
def invoice(invoice_id: int, db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> dict:
    inv = _inv(db, invoice_id)
    d = billing.row(db, inv, _today(db), detail=True)
    d["autopay_attempts"] = [
        {"on": a.attempt_on, "status": a.status, "amount_cents": a.amount_cents, "error": a.error}
        for a in db.query(AutoPayAttempt).filter_by(invoice_id=inv.id).order_by(AutoPayAttempt.id)
    ]
    return d


@router.post("/generate")
def generate(
    body: GenerateIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)
) -> dict:
    res = _run(billing.generate, db, user, utcnow(), body.period_start, body.frequency)
    audit.log(db, user, "billing.generate", "invoice", None, after={"period_start": str(res["period_start"]), "frequency": res["frequency"], "created": len(res["created"])})  # fmt: skip
    db.commit()
    return res


@router.post("/invoices")
def create_manual(body: ManualIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    child = db.get(Child, body.child_id)
    if child is None:
        raise HTTPException(404, "child not found")
    inv = _run(billing.create_manual, db, user, utcnow(), child, body.guardian_id, [x.model_dump() for x in body.lines], body.due_date, body.memo)  # fmt: skip
    audit.log(db, user, "billing.create", "invoice", inv.id, after={"lines": len(inv.lines)})
    db.commit()
    return billing.row(db, inv, _today(db), detail=True)


@router.post("/invoices/{invoice_id}/lines")
def add_line(invoice_id: int, body: LineIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    inv = _inv(db, invoice_id)
    _run(billing.add_line, inv, body.description, body.amount_cents, body.payer)
    audit.log(db, user, "billing.line_add", "invoice", inv.id, after={"payer": body.payer})
    db.commit()
    return billing.row(db, inv, _today(db), detail=True)


@router.delete("/invoices/{invoice_id}/lines/{line_id}")
def remove_line(invoice_id: int, line_id: int, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    inv = _inv(db, invoice_id)
    _run(billing.remove_line, inv, line_id)
    audit.log(db, user, "billing.line_remove", "invoice", inv.id)
    db.commit()
    return billing.row(db, inv, _today(db), detail=True)


@router.post("/invoices/{invoice_id}/issue")
def issue(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:
    inv = _inv(db, invoice_id)
    emailed = _run(billing.issue, db, inv, utcnow())
    audit.log(db, user, "billing.issue", "invoice", inv.id, after={"emailed": emailed})
    db.commit()
    return billing.row(db, inv, _today(db), detail=True) | {"emailed": emailed}


@router.post("/issue-all")
def issue_all(db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:
    n = 0
    for inv in db.query(Invoice).filter(Invoice.status == "draft").all():
        if inv.lines and sum(x.amount_cents for x in inv.lines if x.payer == "family") >= 0:
            billing.issue(db, inv, utcnow())
            n += 1
    audit.log(db, user, "billing.issue_all", "invoice", None, after={"count": n})
    db.commit()
    return {"issued": n}


@router.post("/invoices/{invoice_id}/void")
def void(invoice_id: int, body: ReasonIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    inv = _inv(db, invoice_id)
    _run(billing.void, inv, body.reason)
    audit.log(db, user, "billing.void", "invoice", inv.id)
    db.commit()
    return billing.row(db, inv, _today(db), detail=True)


@router.post("/invoices/{invoice_id}/payments")
def record(invoice_id: int, body: PayIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    inv = _inv(db, invoice_id)
    p = _run(billing.record_payment, db, inv, user, utcnow(), body.amount_cents, body.method, body.received_on, body.reference, body.note)  # fmt: skip
    audit.log(db, user, "billing.payment", "payment", p.id, after={"invoice": inv.id, "method": body.method})  # fmt: skip
    db.commit()
    return billing.row(db, inv, _today(db), detail=True)


@router.post("/payments/{payment_id}/void")
def void_payment(payment_id: int, body: ReasonIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    p = db.get(Payment, payment_id)
    if p is None:
        raise HTTPException(404, "payment not found")
    _run(billing.void_payment, p, body.reason)
    audit.log(db, user, "billing.payment_void", "payment", p.id)
    db.commit()
    return billing.row(db, p.invoice, _today(db), detail=True)


@router.post("/payments/{payment_id}/clear-review")
def clear_review(payment_id: int, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    p = db.get(Payment, payment_id)
    if p is None:
        raise HTTPException(404, "payment not found")
    p.needs_review = False
    audit.log(db, user, "billing.review_cleared", "payment", p.id)
    db.commit()
    return billing.row(db, p.invoice, _today(db), detail=True)


@router.post("/payments/{payment_id}/refund")
def refund(payment_id: int, body: RefundIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    p = db.get(Payment, payment_id)
    if p is None:
        raise HTTPException(404, "payment not found")
    try:
        provider = get_payment_provider(get_config())
    except PaymentProviderError as e:
        raise HTTPException(503, str(e)) from e
    r = _run(payments.refund, db, provider, user, utcnow(), p, body.amount_cents, body.note)
    audit.log(db, user, "billing.refund", "payment", r.id, after={"of": p.id, "cents": body.amount_cents})  # fmt: skip
    db.commit()
    return billing.row(db, p.invoice, _today(db), detail=True)


@router.get("/needs-review")
def needs_review(db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> list[dict]:
    out = []
    for p in db.query(Payment).filter(Payment.needs_review.is_(True), Payment.voided.is_(False)):
        out.append(
            billing.payment_dict(p)
            | {"invoice_id": p.invoice_id, "invoice_number": p.invoice.number}
        )
    return out


@router.get("/autopay")
def autopay_list(db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> list[dict]:
    out = []
    for ap in db.query(AutoPay).filter(AutoPay.enabled.is_(True)):
        g = db.get(Guardian, ap.guardian_id)
        out.append({"guardian_id": ap.guardian_id, "guardian": g.name if g else "", "brand": ap.brand, "last4": ap.last4, "since": ap.consented_at})  # fmt: skip
    return out


# ---------------------------------------------------------------- Stripe's webhook (public, signed)
public = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@public.post("/stripe")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    cfg = get_config()
    if cfg.payments_provider != "stripe":
        raise HTTPException(404, "not found")
    body = await request.body()
    try:
        provider = get_payment_provider(cfg)
        event = provider.verify_webhook(body, request.headers.get("stripe-signature"))
    except PaymentProviderError as e:
        raise HTTPException(400, "invalid signature") from e
    try:
        result = payments.handle_event(db, provider, event, utcnow())
    except (BillingError, PaymentProviderError):
        db.rollback()
        raise HTTPException(500, "could not process event") from None  # Stripe will retry
    db.commit()
    return {"ok": True, "result": result}


@router.get("/schedules")
def schedules(db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> dict:
    kids = db.query(Child).filter(Child.active.is_(True)).order_by(Child.name).all()
    return {
        "default": billing.default_frequency(db),
        "children": [
            {
                "id": c.id,
                "name": c.name,
                "frequency": c.invoice_frequency,
                "effective": billing.child_frequency(db, c),
            }
            for c in kids
        ],  # fmt: skip
    }


@router.put("/children/{child_id}/frequency")
def set_frequency(child_id: int, body: FrequencyIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    c = db.get(Child, child_id)
    if c is None:
        raise HTTPException(404, "child not found")
    c.invoice_frequency = body.frequency
    audit.log(db, user, "billing.schedule", "child", c.id, after={"frequency": body.frequency})
    db.commit()
    return {
        "id": c.id,
        "frequency": c.invoice_frequency,
        "effective": billing.child_frequency(db, c),
    }


class CancelAutoPayIn(BaseModel):
    reason: str = Field(min_length=3, max_length=250)


@router.post("/autopay/{guardian_id}/cancel")
def cancel_autopay(guardian_id: int, body: CancelAutoPayIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    """The director or admin can switch off any family's auto-pay. Nothing is charged after this."""
    g = db.get(Guardian, guardian_id)
    ap = db.query(AutoPay).filter_by(guardian_id=guardian_id).first()
    if g is None or ap is None or not ap.enabled:
        raise HTTPException(404, "auto-pay is not on for this parent")
    _run(payments.disable_autopay, db, g, utcnow(), f"Cancelled by the center: {body.reason}")
    audit.log(
        db, user, "billing.autopay_cancelled_by_staff", "guardian", g.id, after={"by_staff": True}
    )
    db.commit()
    return {"ok": True}
