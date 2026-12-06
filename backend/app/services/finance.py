"""Phase 7: revenue, expenses, payroll and net income (director only).

Revenue comes from each enrolled child's billing record: what the state pays (CCA) plus what
the parent pays (the co-pay, or the whole tuition for a private family). Amounts are weekly and
count day by day (one seventh per calendar day), so a child who starts on a Wednesday brings
in a part week. Payroll is the time clock's hours times each person's hourly rate (overtime
included), plus the employer cost percentage setting. Overheads are the expenses the office
enters, one-off or repeating. All money is whole cents. Figures run only up to today: revenue
and costs for days that have not happened yet are never counted.
"""

import calendar
import datetime as dt
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import Child, ChildBilling, Expense, User
from . import timeclock as tc
from .settings_service import get_setting

PRESETS = ("week", "last_week", "month", "last_month", "six_months", "year", "custom")
PRESET_LABELS = {
    "week": "This week",
    "last_week": "Last week",
    "month": "This month",
    "last_month": "Last month",
    "six_months": "Last 6 months",
    "year": "This year",
    "custom": "Custom dates",
}
MAX_DAYS = 800


class FinanceError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


# ---------------------------------------------------------------- periods
def _months_back(day: dt.date, months: int) -> dt.date:
    m = day.month - 1 - months
    year, month = day.year + m // 12, m % 12 + 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def resolve_period(
    preset: str, today: dt.date, start: dt.date | None = None, end: dt.date | None = None
) -> tuple[dt.date, dt.date]:
    """The asked-for period (it may end in the future; figures are cut off at today)."""
    monday = today - dt.timedelta(days=today.weekday())
    if preset == "week":
        return monday, monday + dt.timedelta(days=6)
    if preset == "last_week":
        return monday - dt.timedelta(days=7), monday - dt.timedelta(days=1)
    if preset == "month":
        return today.replace(day=1), today.replace(day=calendar.monthrange(today.year, today.month)[1])  # fmt: skip
    if preset == "last_month":
        last = today.replace(day=1) - dt.timedelta(days=1)
        return last.replace(day=1), last
    if preset == "six_months":
        return _months_back(today, 6) + dt.timedelta(days=1), today
    if preset == "year":
        return dt.date(today.year, 1, 1), dt.date(today.year, 12, 31)
    if preset == "custom":
        if start is None or end is None:
            raise FinanceError("choose a start and an end date")
        if end < start:
            raise FinanceError("the end date is before the start date")
        if (end - start).days > MAX_DAYS:
            raise FinanceError("choose a period of about two years or less")
        return start, end
    raise FinanceError(f"unknown period {preset!r}")


def by_month(start: dt.date, end: dt.date) -> bool:
    return (end - start).days > 120


def _buckets(start: dt.date, end: dt.date) -> list[tuple[dt.date, dt.date]]:
    """Weeks (Monday to Sunday) for periods up to about four months, else calendar months."""
    out: list[tuple[dt.date, dt.date]] = []
    day = start
    if by_month(start, end):
        while day <= end:
            last = day.replace(day=calendar.monthrange(day.year, day.month)[1])
            out.append((day, min(last, end)))
            day = last + dt.timedelta(days=1)
        return out
    while day <= end:
        sunday = day + dt.timedelta(days=6 - day.weekday())
        out.append((day, min(sunday, end)))
        day = sunday + dt.timedelta(days=1)
    return out


# ---------------------------------------------------------------- revenue
@dataclass
class Segment:
    child_id: int
    start: dt.date
    end: dt.date
    payer: str
    state: int
    parent: int


def _segments(db: Session) -> tuple[list[Segment], dict[int, Child]]:
    """Each billing record, cut to the days the child is enrolled and the next record begins."""
    children = {c.id: c for c in db.query(Child)}
    by_child: dict[int, list[ChildBilling]] = {}
    for b in db.query(ChildBilling).filter(ChildBilling.voided.is_(False)).order_by(ChildBilling.effective_from, ChildBilling.id):  # fmt: skip
        by_child.setdefault(b.child_id, []).append(b)
    out: list[Segment] = []
    for cid, rows in by_child.items():
        child = children.get(cid)
        if child is None:
            continue
        if not child.active and child.enrolled_until is None:
            continue  # left with no last day on file; counted nowhere (see warnings)
        floor = child.enrolled_from or dt.date.min
        ceil = child.enrolled_until or dt.date.max
        for i, b in enumerate(rows):
            end = rows[i + 1].effective_from - dt.timedelta(days=1) if i + 1 < len(rows) else dt.date.max  # fmt: skip
            s, e = max(b.effective_from, floor), min(end, ceil)
            if s <= e:
                out.append(Segment(cid, s, e, b.payer, b.state_weekly_cents, b.parent_weekly_cents))  # fmt: skip
    return out, children


def _revenue(segments: list[Segment], start: dt.date, end: dt.date) -> dict[str, int]:
    state = copay = private = 0
    for s in segments:
        a, b = max(s.start, start), min(s.end, end)
        if a > b:
            continue
        days = (b - a).days + 1
        if s.payer == "cca":
            state += s.state * days
            copay += s.parent * days
        else:
            private += (s.state + s.parent) * days
    return {
        "cca_state": round(state / 7),
        "cca_copay": round(copay / 7),
        "private": round(private / 7),
    }


# ---------------------------------------------------------------- expenses
def occurrences(e: Expense, start: dt.date, end: dt.date) -> list[dt.date]:
    """Dates inside [start, end] on which an expense falls."""
    last = min(end, e.end_date) if e.end_date else end
    if e.start_date > last:
        return []
    out: list[dt.date] = []
    if e.recurrence == "none":
        if start <= e.start_date <= last:
            out.append(e.start_date)
    elif e.recurrence == "weekly":
        day = e.start_date
        if day < start:
            day += dt.timedelta(days=7 * ((start - day).days // 7))
            if day < start:
                day += dt.timedelta(days=7)
        while day <= last:
            out.append(day)
            day += dt.timedelta(days=7)
    elif e.recurrence in ("monthly", "yearly"):
        step = 1 if e.recurrence == "monthly" else 12
        n = 0
        while True:
            day = _months_back(e.start_date, -n * step)
            # a 31st stays on the month's last day, never skips a month
            want = e.start_date.day
            day = day.replace(day=min(want, calendar.monthrange(day.year, day.month)[1]))
            if day > last:
                break
            if day >= start:
                out.append(day)
            n += 1
    return out


def _overheads(rows: list[Expense], start: dt.date, end: dt.date) -> dict[str, int]:
    totals: dict[str, int] = {}
    for e in rows:
        n = len(occurrences(e, start, end))
        if n:
            totals[e.category] = totals.get(e.category, 0) + n * e.amount_cents
    return totals


# ---------------------------------------------------------------- payroll
@dataclass
class PayrollData:
    # user_id -> (name, job_title, rate_cents, {monday: (hours, wage_cents)})
    people: dict[int, tuple[str, str, int | None, dict[dt.date, tuple[float, float]]]] = field(default_factory=dict)  # fmt: skip
    employer_pct: float = 0.0
    missing_rate: set[str] = field(default_factory=set)

    def between(self, start: dt.date, end: dt.date) -> dict[int, tuple[float, float]]:
        """Hours and wages per person inside the range; each week counts by its days in range."""
        out: dict[int, tuple[float, float]] = {}
        for uid, (_, _, _, weeks) in self.people.items():
            h = w = 0.0
            for monday, (hrs, wage) in weeks.items():
                a, b = max(monday, start), min(monday + dt.timedelta(days=6), end)
                if a <= b:
                    share = ((b - a).days + 1) / 7
                    h += hrs * share
                    w += wage * share
            if h or w:
                out[uid] = (h, w)
        return out


def payroll_data(db: Session, start: dt.date, end: dt.date, now: dt.datetime) -> PayrollData:
    data = PayrollData(employer_pct=float(get_setting(db, "payroll_employer_cost_pct")))
    if end < start:
        return data
    limit = float(get_setting(db, "overtime_after_hours"))
    mult = float(get_setting(db, "overtime_multiplier"))
    first = start - dt.timedelta(days=start.weekday())
    last = end + dt.timedelta(days=6 - end.weekday())
    for row in tc.hours(db, first, last, now):
        weeks: dict[dt.date, tuple[float, float]] = {}
        for monday, h in row.weeks.items():
            reg, ot = min(h, limit), max(0.0, h - limit)
            rate = row.rate_cents or 0
            weeks[monday] = (h, reg * rate + ot * rate * mult)
        if row.rate_cents is None and any(h for h, _ in weeks.values()):
            data.missing_rate.add(row.name)
        data.people[row.user_id] = (row.name, row.job_title, row.rate_cents, weeks)
    return data


# ---------------------------------------------------------------- the report
def summary(db: Session, preset: str, today: dt.date, now: dt.datetime, start: dt.date | None = None, end: dt.date | None = None) -> dict:  # fmt: skip
    p_start, p_end = resolve_period(preset, today, start, end)
    through = min(p_end, today)
    segments, _children = _segments(db)
    expenses = db.query(Expense).filter(Expense.voided.is_(False)).all()
    pay = payroll_data(db, p_start, through, now)
    series: list[dict] = []
    if p_start <= through:
        for a, b in _buckets(p_start, through):
            rev = _revenue(segments, a, b)
            over = _overheads(expenses, a, b)
            wages = round(sum(w for _, w in pay.between(a, b).values()))
            employer = round(wages * pay.employer_pct / 100)
            series.append({"start": a, "end": b, "revenue": rev, "overheads": over, "wages": wages, "employer_cost": employer})  # fmt: skip

    def total(key: str) -> int:
        return sum(s["revenue"][key] for s in series)

    state, copay, private = total("cca_state"), total("cca_copay"), total("private")
    revenue = state + copay + private
    overheads: dict[str, int] = {}
    for s in series:
        for cat, amt in s["overheads"].items():
            overheads[cat] = overheads.get(cat, 0) + amt
    wages = sum(s["wages"] for s in series)
    employer = sum(s["employer_cost"] for s in series)
    overhead_total = sum(overheads.values())
    expenses_total = wages + employer + overhead_total
    for s in series:
        r = sum(s["revenue"].values())
        c = s["wages"] + s["employer_cost"] + sum(s["overheads"].values())
        s["revenue_total"], s["expense_total"], s["net"] = r, c, r - c

    people = []
    if p_start <= through:
        for uid, (h, w) in sorted(pay.between(p_start, through).items(), key=lambda kv: pay.people[kv[0]][0]):  # fmt: skip
            name, title, rate, _ = pay.people[uid]
            people.append({"user_id": uid, "name": name, "job_title": title, "rate_cents": rate, "hours": round(h, 1), "wages_cents": round(w)})  # fmt: skip

    warnings = []
    if pay.missing_rate:
        warnings.append(f"No hourly rate on file for {', '.join(sorted(pay.missing_rate))}; their hours are counted as $0.")  # fmt: skip
    run = run_rate(db, today, segments)
    if run["missing_billing"]:
        warnings.append(f"{run['missing_billing']} enrolled children have no billing amounts yet, so their revenue is missing.")  # fmt: skip
    if not overheads and expenses_total == wages + employer:
        warnings.append("No overheads entered for this period. Add rent, utilities and other costs for a true total.")  # fmt: skip
    if p_end > today and p_start <= today:
        warnings.append(f"Figures run through today ({today}); days still to come are not counted.")
    if p_start > today:
        warnings.append("This period has not started yet, so there is nothing to show.")
    return {
        "preset": preset,
        "label": PRESET_LABELS.get(preset, preset),
        "start": p_start,
        "end": p_end,
        "through": through if p_start <= through else None,
        "revenue": {"total": revenue, "cca_state": state, "cca_copay": copay, "private": private},
        "expenses": {
            "total": expenses_total,
            "payroll": {
                "wages": wages,
                "employer_cost": employer,
                "total": wages + employer,
                "employer_pct": pay.employer_pct,
                "people": people,
            },  # fmt: skip
            "overheads": {
                "total": overhead_total,
                "by_category": dict(sorted(overheads.items(), key=lambda kv: -kv[1])),
            },  # fmt: skip
        },
        "net": revenue - expenses_total,
        "run_rate": run,
        "series": series,
        "bucket": "month" if by_month(p_start, through) else "week",
        "warnings": warnings,
    }


def run_rate(db: Session, day: dt.date, segments: list[Segment] | None = None) -> dict:
    """What the children enrolled on a day bring in per week."""
    if segments is None:
        segments, _ = _segments(db)
    active = [s for s in segments if s.start <= day <= s.end]
    enrolled = _enrolled(db, day)
    billed = {s.child_id for s in active}
    cca = [s for s in active if s.payer == "cca"]
    private = [s for s in active if s.payer != "cca"]
    return {
        "date": day,
        "children_enrolled": len(enrolled),
        "children_billed": len(billed),
        "missing_billing": len([c for c in enrolled if c.id not in billed]),
        "cca_children": len(cca),
        "private_children": len(private),
        "weekly": {
            "cca_state": sum(s.state for s in cca),
            "cca_copay": sum(s.parent for s in cca),
            "private": sum(s.state + s.parent for s in private),
            "total": sum(s.state + s.parent for s in active),
        },
    }


def _enrolled(db: Session, day: dt.date) -> list[Child]:
    out = []
    for c in db.query(Child).filter(Child.active.is_(True)).order_by(Child.name):
        if c.enrolled_from and day < c.enrolled_from:
            continue
        if c.enrolled_until and day > c.enrolled_until:
            continue
        out.append(c)
    return out


def children_table(db: Session, day: dt.date) -> dict:
    """Weekly revenue for each enrolled child on a day, with totals."""
    segments, _ = _segments(db)
    now_by_child = {s.child_id: s for s in segments if s.start <= day <= s.end}
    rows = []
    for c in _enrolled(db, day):
        s = now_by_child.get(c.id)
        rows.append({
            "child_id": c.id, "name": c.name,
            "payer": s.payer if s else None,
            "state_cents": s.state if s else None,
            "parent_cents": s.parent if s else None,
            "weekly_cents": (s.state + s.parent) if s else None,
            "since": s.start if s else None,
        })  # fmt: skip
    rate = run_rate(db, day, segments)
    return {"date": day, "rows": rows, "totals": rate}


def billing_history(db: Session, child_id: int) -> list[dict]:
    rows = db.query(ChildBilling).filter_by(child_id=child_id, voided=False).order_by(ChildBilling.effective_from.desc(), ChildBilling.id.desc())  # fmt: skip
    return [billing_dict(b) for b in rows]


def billing_dict(b: ChildBilling) -> dict:
    return {
        "id": b.id, "child_id": b.child_id, "effective_from": b.effective_from, "payer": b.payer,
        "state_weekly_cents": b.state_weekly_cents, "parent_weekly_cents": b.parent_weekly_cents,
        "weekly_cents": b.state_weekly_cents + b.parent_weekly_cents, "note": b.note,
    }  # fmt: skip


def expense_dict(e: Expense) -> dict:
    return {
        "id": e.id, "name": e.name, "category": e.category, "amount_cents": e.amount_cents,
        "recurrence": e.recurrence, "start_date": e.start_date, "end_date": e.end_date,
        "note": e.note, "voided": e.voided,
    }  # fmt: skip


def validate_billing(payer: str, state: int, parent: int) -> None:
    if payer not in ("cca", "private"):
        raise FinanceError("payer must be cca or private")
    if state < 0 or parent < 0 or state > 300_000 or parent > 300_000:
        raise FinanceError("weekly amounts must be between $0 and $3,000")
    if payer == "private" and state:
        raise FinanceError("a privately paying family has no state amount; put the tuition in the parent amount")  # fmt: skip
    if state + parent <= 0:
        raise FinanceError("enter a weekly amount")
    if payer == "cca" and not state:
        raise FinanceError("a CCA child needs the state weekly amount (use private pay if there is none)")  # fmt: skip


def validate_expense(amount: int, recurrence: str, start: dt.date, end: dt.date | None) -> None:
    if not 0 < amount <= 100_000_000:
        raise FinanceError("the amount must be more than $0")
    if recurrence not in ("none", "weekly", "monthly", "yearly"):
        raise FinanceError("repeat must be none, weekly, monthly or yearly")
    if end and end < start:
        raise FinanceError("the end date is before the start date")
    if recurrence == "none" and end:
        raise FinanceError("a one-off expense has no end date")


def user_name(db: Session, user_id: int | None) -> str:
    u = db.get(User, user_id) if user_id else None
    return u.name if u else ""


def local_today(db: Session, now: dt.datetime) -> dt.date:
    return tc.local_date(db, now)
