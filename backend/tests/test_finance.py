"""Phase 7: revenue per child, overheads, payroll, net income, and who may see it."""

import datetime as dt

import pytest

from app.models import (
    AuditEntry,
    Child,
    ChildBilling,
    Expense,
    Role,
    StaffProfile,
    TimeEntry,
    User,
)
from app.security import hash_password
from app.services import finance
from app.services.finance import FinanceError
from tests.conftest import PASSWORD

MON = dt.date(2026, 12, 7)  # a Monday
SUN = MON + dt.timedelta(days=6)


def at(day: dt.date, hh: int, mm: int = 0) -> dt.datetime:
    """A local (UTC-6 in winter) time as UTC."""
    return dt.datetime.combine(day, dt.time(hh, mm), tzinfo=dt.UTC) + dt.timedelta(hours=6)


def child(db, name="Demo Child 01", start=dt.date(2026, 1, 1), end=None, active=True):
    c = Child(name=name, dob=dt.date(2025, 1, 1), enrolled_from=start, enrolled_until=end, active=active)  # fmt: skip
    db.add(c)
    db.flush()
    return c


def bill(db, c, payer="cca", state=0, parent=0, frm=dt.date(2026, 1, 1)):
    b = ChildBilling(child_id=c.id, effective_from=frm, payer=payer, state_weekly_cents=state, parent_weekly_cents=parent)  # fmt: skip
    db.add(b)
    db.flush()
    return b


def summ(db, preset, today, **kw):
    db.flush()
    return finance.summary(db, preset, today, at(today, 18), **kw)


# ---------------------------------------------------------------- revenue
def test_cca_child_adds_state_and_copay_and_private_adds_tuition(db):
    bill(db, child(db, "Demo Child 01"), "cca", 20000, 3000)
    bill(db, child(db, "Demo Child 02"), "private", 0, 30500)
    r = summ(db, "custom", SUN, start=MON, end=SUN)["revenue"]
    assert r == {"total": 53500, "cca_state": 20000, "cca_copay": 3000, "private": 30500}


def test_a_child_starting_midweek_brings_in_part_of_a_week(db):
    bill(db, child(db, start=MON + dt.timedelta(days=2)), "private", 0, 7000)  # starts Wednesday
    assert summ(db, "custom", SUN, start=MON, end=SUN)["revenue"]["total"] == 5000  # 5 of 7 days


def test_a_rate_change_applies_from_its_start_date(db):
    c = child(db)
    bill(db, c, "private", 0, 7000)
    bill(db, c, "private", 0, 14000, frm=MON + dt.timedelta(days=4))  # from Friday
    # Mon-Thu at 7000/7 = 1000 a day, Fri-Sun at 2000 a day
    assert summ(db, "custom", SUN, start=MON, end=SUN)["revenue"]["total"] == 4000 + 6000


def test_a_child_who_left_stops_counting_and_future_days_are_not_counted(db):
    bill(db, child(db, end=MON + dt.timedelta(days=1)), "private", 0, 7000)
    assert summ(db, "custom", SUN, start=MON, end=SUN)["revenue"]["total"] == 2000
    bill(db, child(db, "Demo Child 02"), "private", 0, 7000)
    today = MON + dt.timedelta(days=2)  # Wednesday: only Mon-Wed so far
    got = summ(db, "week", today)
    assert got["through"] == today and got["revenue"]["total"] == 2000 + 3000


def test_voided_and_inactive_children_without_a_last_day_are_ignored(db):
    b = bill(db, child(db), "private", 0, 7000)
    b.voided = True
    bill(db, child(db, "Demo Child 02", active=False), "private", 0, 7000)
    assert summ(db, "custom", SUN, start=MON, end=SUN)["revenue"]["total"] == 0


def test_run_rate_counts_cca_private_and_children_missing_amounts(db):
    bill(db, child(db, "Demo Child 01"), "cca", 20000, 3000)
    bill(db, child(db, "Demo Child 02"), "private", 0, 30500)
    child(db, "Demo Child 03")  # enrolled, no amounts
    rr = finance.run_rate(db, MON)
    assert (rr["cca_children"], rr["private_children"], rr["missing_billing"]) == (1, 1, 1)
    assert rr["weekly"]["total"] == 53500
    rows = finance.children_table(db, MON)["rows"]
    assert [r["weekly_cents"] for r in rows] == [23000, 30500, None]


def test_billing_validation():
    finance.validate_billing("cca", 20000, 3000)
    finance.validate_billing("private", 0, 30500)
    for args in [("cca", 0, 3000), ("private", 100, 30500), ("x", 1, 1), ("private", 0, 0), ("cca", 400000, 0)]:  # fmt: skip
        with pytest.raises(FinanceError):
            finance.validate_billing(*args)


# ---------------------------------------------------------------- expenses
def exp(recurrence="none", start=MON, end=None, amount=10000, cat="Utilities"):
    return Expense(name="x", category=cat, amount_cents=amount, recurrence=recurrence, start_date=start, end_date=end)  # fmt: skip


def test_one_off_and_weekly_expenses():
    assert finance.occurrences(exp(), MON, SUN) == [MON]
    assert finance.occurrences(exp(start=MON - dt.timedelta(days=1)), MON, SUN) == []
    weekly = exp("weekly", start=dt.date(2026, 11, 20))  # Fridays
    assert finance.occurrences(weekly, MON, SUN) == [dt.date(2026, 12, 11)]
    assert len(finance.occurrences(weekly, dt.date(2026, 12, 1), dt.date(2026, 12, 31))) == 4


def test_monthly_expense_on_the_31st_lands_on_each_months_last_day():
    e = exp("monthly", start=dt.date(2026, 1, 31))
    days = finance.occurrences(e, dt.date(2026, 1, 1), dt.date(2026, 4, 30))
    assert days == [dt.date(2026, 1, 31), dt.date(2026, 2, 28), dt.date(2026, 3, 31), dt.date(2026, 4, 30)]  # fmt: skip


def test_yearly_and_end_date():
    y = exp("yearly", start=dt.date(2024, 2, 29))
    assert finance.occurrences(y, dt.date(2026, 1, 1), dt.date(2026, 12, 31)) == [dt.date(2026, 2, 28)]  # fmt: skip
    m = exp("monthly", start=dt.date(2026, 1, 5), end=dt.date(2026, 3, 10))
    assert len(finance.occurrences(m, dt.date(2026, 1, 1), dt.date(2026, 12, 31))) == 3


def test_expense_validation():
    finance.validate_expense(500, "monthly", MON, None)
    for args in [(0, "none", MON, None), (500, "daily", MON, None), (500, "none", MON, SUN), (500, "weekly", SUN, MON)]:  # fmt: skip
        with pytest.raises(FinanceError):
            finance.validate_expense(*args)


def test_overheads_group_by_category(db):
    db.add_all([exp(cat="Utilities", amount=20000), exp(cat="Food and kitchen", amount=5000), exp("weekly", cat="Food and kitchen", amount=1000)])  # fmt: skip
    got = summ(db, "custom", SUN, start=MON, end=SUN)["expenses"]["overheads"]
    assert got["by_category"] == {"Utilities": 20000, "Food and kitchen": 6000}
    assert got["total"] == 26000


# ---------------------------------------------------------------- payroll
def worker(db, rate=2000, name="Pat Demo", clock=True):
    u = User(email=f"{name.split()[0].lower()}@demo.example", name=name, role=Role.TEACHER, password_hash=hash_password(PASSWORD))  # fmt: skip
    db.add(u)
    db.flush()
    db.add(StaffProfile(user_id=u.id, job_title="lead_teacher", hourly_rate_cents=rate, clock_required=clock))  # fmt: skip
    return u


def punch(db, u, day, hours):
    db.add(TimeEntry(user_id=u.id, clock_in=at(day, 7), clock_out=at(day, 7) + dt.timedelta(hours=hours)))  # fmt: skip


def test_payroll_is_hours_times_rate_plus_employer_cost(db):
    u = worker(db, rate=2000)
    for i in range(5):
        punch(db, u, MON + dt.timedelta(days=i), 8)  # 40 hours, no overtime
    p = summ(db, "custom", SUN, start=MON, end=SUN)["expenses"]["payroll"]
    assert p["wages"] == 80000
    assert p["employer_cost"] == round(80000 * 7.65 / 100)
    assert p["total"] == p["wages"] + p["employer_cost"]
    assert p["people"][0]["hours"] == 40.0


def test_overtime_over_forty_hours_pays_time_and_a_half(db):
    u = worker(db, rate=2000)
    for i in range(5):
        punch(db, u, MON + dt.timedelta(days=i), 9)  # 45 hours
    assert summ(db, "custom", SUN, start=MON, end=SUN)["expenses"]["payroll"]["wages"] == 40 * 2000 + 5 * 3000  # fmt: skip


def test_missing_rate_is_flagged_and_not_clocked_staff_are_left_out(db):
    a = worker(db, rate=None, name="Quinn Demo")
    punch(db, a, MON, 8)
    b = worker(db, rate=2500, name="Sam Demo", clock=False)
    punch(db, b, MON, 8)
    got = summ(db, "custom", SUN, start=MON, end=SUN)
    assert got["expenses"]["payroll"]["wages"] == 0
    assert any("Quinn Demo" in w for w in got["warnings"])


# ---------------------------------------------------------------- net and periods
def test_net_income_is_revenue_minus_payroll_and_overheads(db):
    bill(db, child(db), "cca", 20000, 3000)
    u = worker(db, rate=2000)
    for i in range(5):
        punch(db, u, MON + dt.timedelta(days=i), 4)  # 20 hours = 40000
    db.add(exp(amount=5000))
    got = summ(db, "custom", SUN, start=MON, end=SUN)
    wages = 40000
    employer = round(wages * 0.0765)
    assert got["revenue"]["total"] == 23000
    assert got["expenses"]["total"] == wages + employer + 5000
    assert got["net"] == 23000 - (wages + employer + 5000)
    assert got["series"][0]["net"] == got["net"]


def test_presets():
    today = dt.date(2026, 12, 9)  # Wednesday
    assert finance.resolve_period("week", today) == (MON, SUN)
    assert finance.resolve_period("last_week", today) == (MON - dt.timedelta(days=7), MON - dt.timedelta(days=1))  # fmt: skip
    assert finance.resolve_period("month", today) == (dt.date(2026, 12, 1), dt.date(2026, 12, 31))
    assert finance.resolve_period("last_month", today) == (dt.date(2026, 11, 1), dt.date(2026, 11, 30))  # fmt: skip
    assert finance.resolve_period("six_months", today) == (dt.date(2026, 6, 10), today)
    assert finance.resolve_period("year", today) == (dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    with pytest.raises(FinanceError):
        finance.resolve_period("custom", today)
    with pytest.raises(FinanceError):
        finance.resolve_period("custom", today, today, today - dt.timedelta(days=1))
    with pytest.raises(FinanceError):
        finance.resolve_period("custom", today, dt.date(2020, 1, 1), today)
    with pytest.raises(FinanceError):
        finance.resolve_period("nope", today)


def test_six_months_is_shown_by_month_and_adds_up(db):
    bill(db, child(db), "private", 0, 7000)
    today = dt.date(2026, 12, 9)
    got = summ(db, "six_months", today)
    assert got["bucket"] == "month" and len(got["series"]) == 7
    assert sum(s["revenue_total"] for s in got["series"]) == got["revenue"]["total"]
    days = (today - dt.date(2026, 6, 10)).days + 1
    assert got["revenue"]["total"] == days * 1000


def test_a_period_that_has_not_started_is_empty(db):
    bill(db, child(db), "private", 0, 7000)
    got = summ(db, "custom", dt.date(2026, 12, 9), start=dt.date(2027, 1, 1), end=dt.date(2027, 1, 31))  # fmt: skip
    assert got["revenue"]["total"] == 0 and got["through"] is None and got["series"] == []


# ---------------------------------------------------------------- the screens' API
def test_only_director_and_admin_can_see_finance(as_user, db):
    for url in ("/api/finance/summary", "/api/finance/children", "/api/finance/expenses"):
        assert as_user("director@demo.example").get(url).status_code == 200
        assert as_user("admin@demo.example").get(url).status_code == 200
        assert as_user("office@demo.example").get(url).status_code == 403
        assert as_user("teacher@demo.example").get(url).status_code == 403
    assert as_user("office@demo.example").post("/api/finance/expenses", json={}).status_code == 403


def test_billing_api_add_edit_clash_void_and_audit(as_user, db):
    c = child(db)
    db.commit()
    d = as_user("director@demo.example")
    body = {"child_id": c.id, "effective_from": "2026-12-01", "payer": "cca", "state_weekly_cents": 20000, "parent_weekly_cents": 3000}  # fmt: skip
    r = d.post("/api/finance/billing", json=body)
    assert r.status_code == 201 and r.json()["weekly_cents"] == 23000
    assert d.post("/api/finance/billing", json=body).status_code == 409
    assert d.post("/api/finance/billing", json={**body, "payer": "private"}).status_code == 422
    bid = r.json()["id"]
    assert d.put(f"/api/finance/billing/{bid}", json={**body, "parent_weekly_cents": 4000}).json()["weekly_cents"] == 24000  # fmt: skip
    assert len(d.get(f"/api/finance/children/{c.id}/billing").json()) == 1
    assert d.delete(f"/api/finance/billing/{bid}").status_code == 204
    assert d.get(f"/api/finance/children/{c.id}/billing").json() == []
    assert d.delete(f"/api/finance/billing/{bid}").status_code == 404
    actions = [a.action for a in db.query(AuditEntry).filter(AuditEntry.action.like("finance.%"))]
    assert actions == ["finance.billing.add", "finance.billing.edit", "finance.billing.void"]


def test_expense_api_add_edit_void_and_summary(as_user, db):
    d = as_user("director@demo.example")
    body = {"name": "Rent", "category": "Rent or mortgage", "amount_cents": 350000, "recurrence": "monthly", "start_date": "2026-01-01"}  # fmt: skip
    r = d.post("/api/finance/expenses", json=body)
    assert r.status_code == 201
    eid = r.json()["id"]
    assert d.post("/api/finance/expenses", json={**body, "amount_cents": 0}).status_code == 422
    out = d.get("/api/finance/expenses").json()
    assert len(out["items"]) == 1 and "Utilities" in out["categories"]
    assert d.put(f"/api/finance/expenses/{eid}", json={**body, "amount_cents": 360000}).json()["amount_cents"] == 360000  # fmt: skip
    s = d.get("/api/finance/summary?preset=six_months").json()
    assert s["expenses"]["overheads"]["by_category"]["Rent or mortgage"] >= 360000
    assert d.get("/api/finance/summary?preset=custom").status_code == 422
    assert d.delete(f"/api/finance/expenses/{eid}").status_code == 204
    assert d.get("/api/finance/expenses").json()["items"] == []


def test_the_dashboard_endpoint_carries_no_money_for_the_office(as_user):
    got = as_user("office@demo.example").get("/api/dashboard").json()
    assert "finance" not in got and "revenue" not in got
