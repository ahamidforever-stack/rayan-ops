"""Phase 7: finance (director and admin only; the office assistant never sees money)."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Child, ChildBilling, Expense, Role, User, utcnow
from ..services import audit, finance
from ..services.finance import FinanceError
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/finance", tags=["finance"])
DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)


def _guard(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except FinanceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def _today(db: Session) -> dt.date:
    return finance.local_today(db, utcnow())


@router.get("/summary")
def summary(
    preset: str = "month",
    start: dt.date | None = None,
    end: dt.date | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(DIRECTOR),
) -> dict:
    return _guard(finance.summary, db, preset, _today(db), utcnow(), start, end)


@router.get("/children")
def children(
    date: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(DIRECTOR)
) -> dict:
    return finance.children_table(db, date or _today(db))


@router.get("/children/{child_id}/billing")
def history(child_id: int, db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> list[dict]:  # fmt: skip
    if not db.get(Child, child_id):
        raise HTTPException(404, "child not found")
    return finance.billing_history(db, child_id)


class BillingIn(BaseModel):
    child_id: int
    effective_from: dt.date
    payer: str
    state_weekly_cents: int = Field(default=0, ge=0)
    parent_weekly_cents: int = Field(default=0, ge=0)
    note: str | None = Field(default=None, max_length=300)


@router.post("/billing", status_code=201)
def add_billing(body: BillingIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    if not db.get(Child, body.child_id):
        raise HTTPException(404, "child not found")
    _guard(finance.validate_billing, body.payer, body.state_weekly_cents, body.parent_weekly_cents)  # fmt: skip
    clash = db.query(ChildBilling).filter_by(child_id=body.child_id, effective_from=body.effective_from, voided=False).first()  # fmt: skip
    if clash:
        raise HTTPException(409, "this child already has a record starting that day; edit or remove it")  # fmt: skip
    row = ChildBilling(**body.model_dump(), created_by_id=user.id)
    db.add(row)
    db.flush()
    audit.log(db, user, "finance.billing.add", "child_billing", row.id, None, finance.billing_dict(row))  # fmt: skip
    db.commit()
    return finance.billing_dict(row)


@router.put("/billing/{billing_id}")
def edit_billing(billing_id: int, body: BillingIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    row = db.get(ChildBilling, billing_id)
    if not row or row.voided or row.child_id != body.child_id:
        raise HTTPException(404, "billing record not found")
    _guard(finance.validate_billing, body.payer, body.state_weekly_cents, body.parent_weekly_cents)  # fmt: skip
    clash = db.query(ChildBilling).filter(ChildBilling.child_id == row.child_id, ChildBilling.effective_from == body.effective_from, ChildBilling.voided.is_(False), ChildBilling.id != row.id).first()  # fmt: skip
    if clash:
        raise HTTPException(409, "this child already has a record starting that day")
    before = finance.billing_dict(row)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    audit.log(db, user, "finance.billing.edit", "child_billing", row.id, before, finance.billing_dict(row))  # fmt: skip
    db.commit()
    return finance.billing_dict(row)


@router.delete("/billing/{billing_id}", status_code=204)
def void_billing(billing_id: int, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> None:  # fmt: skip
    row = db.get(ChildBilling, billing_id)
    if not row or row.voided:
        raise HTTPException(404, "billing record not found")
    row.voided = True
    audit.log(db, user, "finance.billing.void", "child_billing", row.id, finance.billing_dict(row), None)  # fmt: skip
    db.commit()


# ---------------------------------------------------------------- expenses
class ExpenseIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=60)
    amount_cents: int
    recurrence: str = "none"
    start_date: dt.date
    end_date: dt.date | None = None
    note: str | None = Field(default=None, max_length=300)


@router.get("/expenses")
def list_expenses(db: Session = Depends(get_db), _: User = Depends(DIRECTOR)) -> dict:
    rows = db.query(Expense).filter(Expense.voided.is_(False)).order_by(Expense.start_date.desc(), Expense.id.desc())  # fmt: skip
    return {
        "items": [finance.expense_dict(e) for e in rows],
        "categories": get_setting(db, "expense_categories"),
    }


@router.post("/expenses", status_code=201)
def add_expense(body: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    _guard(finance.validate_expense, body.amount_cents, body.recurrence, body.start_date, body.end_date)  # fmt: skip
    row = Expense(**body.model_dump(), created_by_id=user.id)
    db.add(row)
    db.flush()
    audit.log(db, user, "finance.expense.add", "expense", row.id, None, finance.expense_dict(row))
    db.commit()
    return finance.expense_dict(row)


@router.put("/expenses/{expense_id}")
def edit_expense(expense_id: int, body: ExpenseIn, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> dict:  # fmt: skip
    row = db.get(Expense, expense_id)
    if not row or row.voided:
        raise HTTPException(404, "expense not found")
    _guard(finance.validate_expense, body.amount_cents, body.recurrence, body.start_date, body.end_date)  # fmt: skip
    before = finance.expense_dict(row)
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    audit.log(db, user, "finance.expense.edit", "expense", row.id, before, finance.expense_dict(row))  # fmt: skip
    db.commit()
    return finance.expense_dict(row)


@router.delete("/expenses/{expense_id}", status_code=204)
def void_expense(expense_id: int, db: Session = Depends(get_db), user: User = Depends(DIRECTOR)) -> None:  # fmt: skip
    row = db.get(Expense, expense_id)
    if not row or row.voided:
        raise HTTPException(404, "expense not found")
    row.voided = True
    audit.log(db, user, "finance.expense.void", "expense", row.id, finance.expense_dict(row), None)
    db.commit()
