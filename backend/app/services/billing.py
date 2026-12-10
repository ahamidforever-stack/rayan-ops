"""Tuition and fee invoices, balances, and payments recorded by the office.

Money is whole cents everywhere. A family owes the "family" lines; the "state" lines are what
Child Care Assistance is expected to pay and are tracked separately (the family never owes them).
Invoices and payments are never deleted, only voided."""

import datetime as dt
from fractions import Fraction
from typing import Any

from sqlalchemy.orm import Session

from ..models import (
    Child,
    ChildBilling,
    ChildGuardian,
    Guardian,
    Invoice,
    InvoiceLine,
    Payment,
    User,
)
from . import notifications, push
from . import timeclock as tc
from .settings_service import get_setting

MANUAL_METHODS = ("cash", "check", "other", "state")
MAX_LINE_CENTS = 2_000_000  # $20,000: bigger is almost certainly a typing slip


class BillingError(Exception):
    """A problem the person can fix; the message is safe to show."""


def money(cents: int) -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}${abs(cents) / 100:,.2f}"


def round_cents(x: Fraction) -> int:
    """Round half up to a whole cent."""
    return int((x * 2 + 1) // 2) if x >= 0 else -int((-x * 2 + 1) // 2)


# ---------------------------------------------------------------- amounts
def balances(inv: Invoice) -> dict[str, int]:
    fam_total = sum(line.amount_cents for line in inv.lines if line.payer == "family")
    st_total = sum(line.amount_cents for line in inv.lines if line.payer == "state")
    live = [p for p in inv.payments if not p.voided]
    fam_paid = sum(p.amount_cents for p in live if p.payer == "family")
    st_paid = sum(p.amount_cents for p in live if p.payer == "state")
    return {
        "family_total": fam_total, "family_paid": fam_paid, "family_balance": fam_total - fam_paid,
        "state_total": st_total, "state_received": st_paid, "state_outstanding": st_total - st_paid,
    }  # fmt: skip


def shown_status(inv: Invoice, today: dt.date) -> str:
    if inv.status in ("draft", "void"):
        return inv.status
    b = balances(inv)
    if b["family_balance"] <= 0:
        return "paid"
    if inv.due_date < today:
        return "overdue"
    return "partial" if b["family_paid"] > 0 else "open"


# ---------------------------------------------------------------- generating
def billing_guardian(db: Session, child: Child) -> Guardian | None:
    return (
        db.query(Guardian)
        .join(ChildGuardian, ChildGuardian.guardian_id == Guardian.id)
        .filter(
            ChildGuardian.child_id == child.id,
            ChildGuardian.active.is_(True),
            Guardian.active.is_(True),
        )  # fmt: skip
        .order_by(ChildGuardian.is_primary.desc(), ChildGuardian.id)
        .first()
    )


def _rate_rows(db: Session, child_id: int) -> list[ChildBilling]:
    return (
        db.query(ChildBilling)
        .filter(ChildBilling.child_id == child_id, ChildBilling.voided.is_(False))
        .order_by(ChildBilling.effective_from, ChildBilling.id)
        .all()
    )


def amount_for_period(
    db: Session, child: Child, start: dt.date, end: dt.date
) -> tuple[int, int, bool]:
    """(family cents, state cents, found_rate). Each scheduled day the child is enrolled earns
    its share of the weekly amount in force that day, so a full week equals the weekly amount
    and a part week is prorated by scheduled days."""
    n = len(child.slots)
    if n == 0:
        return 0, 0, False
    weekdays = {s.weekday for s in child.slots}
    rows = _rate_rows(db, child.id)
    fam, st, found = Fraction(0), Fraction(0), False
    day = start
    while day <= end:
        enrolled = (child.enrolled_from is None or day >= child.enrolled_from) and (child.enrolled_until is None or day <= child.enrolled_until)  # fmt: skip
        if day.weekday() in weekdays and enrolled:
            rate = None
            for r in rows:
                if r.effective_from <= day:
                    rate = r
            if rate is not None:
                found = True
                fam += Fraction(rate.parent_weekly_cents, n)
                st += Fraction(rate.state_weekly_cents, n)
        day += dt.timedelta(days=1)
    return round_cents(fam), round_cents(st), found


def default_frequency(db: Session) -> str:
    return "monthly" if str(get_setting(db, "invoice_frequency")) == "monthly" else "weekly"


def child_frequency(db: Session, child: Child) -> str:
    return child.invoice_frequency or default_frequency(db)


def period_for(db: Session, start: dt.date, freq: str | None = None) -> tuple[dt.date, dt.date]:
    freq = freq or default_frequency(db)
    if freq not in ("weekly", "monthly"):
        raise BillingError("billing is weekly or monthly")
    if freq == "monthly":
        if start.day != 1:
            raise BillingError("monthly invoices start on the first of a month")
        nxt = (start.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return start, nxt - dt.timedelta(days=1)
    if start.weekday() != 0:
        raise BillingError("weekly invoices start on a Monday")
    return start, start + dt.timedelta(days=6)


def _label(a: dt.date, b: dt.date) -> str:
    return f"{a.strftime('%b %d')} to {b.strftime('%b %d, %Y')}"


def _due(db: Session, start: dt.date, today: dt.date) -> dt.date:
    return max(start + dt.timedelta(days=int(get_setting(db, "invoice_due_offset_days") or 0)), today)  # fmt: skip


def generate(db: Session, user: User, now: dt.datetime, start: dt.date, frequency: str | None = None) -> dict:  # fmt: skip
    """Makes draft invoices for children billed on this schedule. Each child is billed weekly or
    monthly (their own choice, else the center default), so run it once for each schedule in use."""
    frequency = frequency or default_frequency(db)
    s, e = period_for(db, start, frequency)
    today = tc.local_date(db, now)
    created, skipped, other = [], [], 0
    for child in db.query(Child).filter(Child.active.is_(True)).order_by(Child.name):
        if child_frequency(db, child) != frequency:
            other += 1  # billed on the other schedule
            continue
        if db.query(Invoice).filter(Invoice.child_id == child.id, Invoice.period_start == s, Invoice.status != "void").first():  # fmt: skip
            skipped.append({"child": child.name, "reason": "already invoiced for this period"})
            continue
        fam, st, found = amount_for_period(db, child, s, e)
        if not found:
            skipped.append({"child": child.name, "reason": "no tuition on file or not enrolled in this period"})  # fmt: skip
            continue
        if fam == 0 and st == 0:
            skipped.append({"child": child.name, "reason": "nothing to charge"})
            continue
        g = billing_guardian(db, child)
        if g is None:
            skipped.append({"child": child.name, "reason": "no parent is linked to this child"})
            continue
        inv = Invoice(child_id=child.id, guardian_id=g.id, period_start=s, period_end=e, due_date=_due(db, s, today), created_by_id=user.id)  # fmt: skip
        if fam:
            inv.lines.append(InvoiceLine(description=f"Tuition, {_label(s, e)} (family portion)", amount_cents=fam, payer="family"))  # fmt: skip
        if st:
            inv.lines.append(InvoiceLine(description=f"Child Care Assistance, {_label(s, e)} (state portion)", amount_cents=st, payer="state"))  # fmt: skip
        db.add(inv)
        db.flush()
        created.append(inv.id)
    return {"period_start": s, "period_end": e, "frequency": frequency, "created": created, "skipped": skipped, "billed_on_other_schedule": other}  # fmt: skip


def create_manual(db: Session, user: User, now: dt.datetime, child: Child, guardian_id: int | None, lines: list[dict], due: dt.date | None, memo: str | None) -> Invoice:  # fmt: skip
    g = db.get(Guardian, guardian_id) if guardian_id else billing_guardian(db, child)
    if g is None:
        raise BillingError("choose which parent this is billed to")
    if not db.query(ChildGuardian).filter_by(child_id=child.id, guardian_id=g.id, active=True).first():  # fmt: skip
        raise BillingError("that parent is not linked to this child")
    if not lines:
        raise BillingError("add at least one line")
    inv = Invoice(child_id=child.id, guardian_id=g.id, due_date=due or tc.local_date(db, now), memo=memo, created_by_id=user.id)  # fmt: skip
    for ln in lines:
        inv.lines.append(_line(ln["description"], ln["amount_cents"], ln.get("payer", "family")))
    db.add(inv)
    db.flush()
    return inv


def _line(description: str, amount_cents: int, payer: str) -> InvoiceLine:
    if payer not in ("family", "state"):
        raise BillingError("a line is for the family or for the state")
    if not description.strip():
        raise BillingError("describe the line")
    if amount_cents == 0 or abs(amount_cents) > MAX_LINE_CENTS:
        raise BillingError("check the amount (it cannot be zero or more than $20,000)")
    return InvoiceLine(
        description=description.strip()[:200], amount_cents=amount_cents, payer=payer
    )


def add_line(inv: Invoice, description: str, amount_cents: int, payer: str) -> InvoiceLine:
    if inv.status != "draft":
        raise BillingError("only a draft invoice can be changed; void it and make a new one")
    ln = _line(description, amount_cents, payer)
    inv.lines.append(ln)
    return ln


def remove_line(inv: Invoice, line_id: int) -> None:
    if inv.status != "draft":
        raise BillingError("only a draft invoice can be changed")
    ln = next((x for x in inv.lines if x.id == line_id), None)
    if ln is None:
        raise BillingError("line not found")
    inv.lines.remove(ln)


# ---------------------------------------------------------------- lifecycle
def _email(db: Session, inv: Invoice, template: str, now: dt.datetime, key: str) -> bool:
    g, child = db.get(Guardian, inv.guardian_id), db.get(Child, inv.child_id)
    if g is not None:
        push.notify_guardians(db, [g], "invoice", now, f"inv-{template}-{key}")
    if g is None or child is None or not g.email:
        return False
    try:
        notifications.enqueue(
            db, template_key=template, language=g.language, recipient_email=g.email, recipient_name=g.name,
            context={"parent_name": g.name, "child_name": child.name, "director_name": str(get_setting(db, "director_display_name"))},  # fmt: skip
            now=now, idempotency_key=key, related_type="invoice", related_id=str(inv.id),
        )  # fmt: skip
        return True
    except notifications.NotificationError:
        return False  # template not approved yet: the portal still shows the invoice


def issue(db: Session, inv: Invoice, now: dt.datetime) -> bool:
    if inv.status != "draft":
        raise BillingError("this invoice was already issued")
    if not inv.lines:
        raise BillingError("add at least one line first")
    if sum(x.amount_cents for x in inv.lines if x.payer == "family") < 0:
        raise BillingError("the family total cannot be negative")
    inv.number = f"INV-{tc.local_date(db, now).year}-{inv.id:06d}"
    inv.status, inv.issued_at = "open", now
    return _email(db, inv, "parent_invoice_ready", now, f"invoice-{inv.id}")


def void(inv: Invoice, reason: str) -> None:
    if inv.status == "void":
        raise BillingError("already void")
    if len(reason.strip()) < 3:
        raise BillingError("say why it is being voided")
    if any(not p.voided for p in inv.payments):
        raise BillingError("this invoice has payments; refund or void them first")
    inv.status, inv.void_reason = "void", reason.strip()


def record_payment(db: Session, inv: Invoice, user: User, now: dt.datetime, amount_cents: int, method: str, received_on: dt.date | None, reference: str | None, note: str | None) -> Payment:  # fmt: skip
    if inv.status != "open":
        raise BillingError("payments go against an issued invoice")
    if method not in MANUAL_METHODS:
        raise BillingError("choose cash, check, state payment or other")
    if amount_cents <= 0 or amount_cents > MAX_LINE_CENTS:
        raise BillingError("check the amount")
    today = tc.local_date(db, now)
    day = received_on or today
    if day > today:
        raise BillingError("the date cannot be in the future")
    payer = "state" if method == "state" else "family"
    b = balances(inv)
    room = b["state_outstanding"] if payer == "state" else b["family_balance"]
    if amount_cents > room:
        raise BillingError(f"that is more than is owed ({money(max(room, 0))})")
    p = Payment(invoice_id=inv.id, payer=payer, amount_cents=amount_cents, method=method, received_on=day, reference=(reference or None), note=note, recorded_by_id=user.id)  # fmt: skip
    inv.payments.append(p)
    db.flush()
    if payer == "family":
        _email(db, inv, "parent_payment_received", now, f"receipt-{p.id}")
    return p


def void_payment(p: Payment, reason: str) -> None:
    if p.voided:
        raise BillingError("already void")
    if p.provider_ref:
        raise BillingError("an online payment is reversed with a refund, not voided")
    if p.kind == "payment" and any(r.refunds_payment_id == p.id and not r.voided for r in p.invoice.payments):  # fmt: skip
        raise BillingError("this payment has refunds; void those first")
    if len(reason.strip()) < 3:
        raise BillingError("say why it is being voided")
    p.voided, p.void_reason = True, reason.strip()


# ---------------------------------------------------------------- views
def row(db: Session, inv: Invoice, today: dt.date, *, detail: bool = False) -> dict:
    child, g = db.get(Child, inv.child_id), db.get(Guardian, inv.guardian_id)
    d: dict[str, Any] = {
        "id": inv.id, "number": inv.number, "child_id": inv.child_id, "child": child.name if child else "",
        "guardian_id": inv.guardian_id, "billed_to": g.name if g else "", "status": shown_status(inv, today),
        "raw_status": inv.status, "period_start": inv.period_start, "period_end": inv.period_end,
        "due_date": inv.due_date, "issued_at": inv.issued_at, "memo": inv.memo, "void_reason": inv.void_reason,
    } | balances(inv)  # fmt: skip
    if detail:
        d["lines"] = [{"id": x.id, "description": x.description, "amount_cents": x.amount_cents, "payer": x.payer} for x in inv.lines]  # fmt: skip
        d["payments"] = [payment_dict(p) for p in inv.payments]
    return d


def payment_dict(p: Payment) -> dict:
    return {
        "id": p.id, "kind": p.kind, "payer": p.payer, "amount_cents": p.amount_cents, "method": p.method,
        "received_on": p.received_on, "reference": p.reference, "note": p.note, "needs_review": p.needs_review,
        "voided": p.voided, "online": p.provider_ref is not None, "refunds_payment_id": p.refunds_payment_id,
    }  # fmt: skip


def parent_row(db: Session, inv: Invoice, today: dt.date, *, detail: bool = False) -> dict:
    b = balances(inv)
    d: dict[str, Any] = {
        "id": inv.id, "number": inv.number, "child": (db.get(Child, inv.child_id) or Child()).name,
        "status": shown_status(inv, today), "period_start": inv.period_start, "period_end": inv.period_end,
        "due_date": inv.due_date, "family_total": b["family_total"], "family_paid": b["family_paid"],
        "family_balance": b["family_balance"], "state_total": b["state_total"], "memo": inv.memo,
    }  # fmt: skip
    if detail:
        d["lines"] = [{"description": x.description, "amount_cents": x.amount_cents, "payer": x.payer} for x in inv.lines]  # fmt: skip
        d["payments"] = [{"amount_cents": p.amount_cents, "kind": p.kind, "method": p.method, "received_on": p.received_on} for p in inv.payments if not p.voided and p.payer == "family"]  # fmt: skip
    return d


def summary(db: Session, today: dt.date) -> dict:
    invs = db.query(Invoice).filter(Invoice.status == "open").all()
    out = {"open_invoices": len(invs), "family_outstanding": 0, "family_overdue": 0, "state_outstanding": 0, "collected_30_days": 0}  # fmt: skip
    for i in invs:
        b = balances(i)
        out["family_outstanding"] += max(b["family_balance"], 0)
        out["state_outstanding"] += max(b["state_outstanding"], 0)
        if i.due_date < today:
            out["family_overdue"] += max(b["family_balance"], 0)
    since = today - dt.timedelta(days=30)
    out["collected_30_days"] = sum(
        p.amount_cents
        for p in db.query(Payment).filter(
            Payment.voided.is_(False), Payment.payer == "family", Payment.received_on >= since
        )  # fmt: skip
    )
    return out
