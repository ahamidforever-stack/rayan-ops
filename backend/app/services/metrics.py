"""Numbers for the dashboard, reports and Monday digest. Read-only; no business choices here."""

from __future__ import annotations

import datetime as dt
import statistics
from collections import Counter

from sqlalchemy.orm import Session

from ..models import (
    ChangeRequest,
    Child,
    Lead,
    LeadStatus,
    Message,
    Schedule,
    ShiftSwap,
    StaffProfile,
    Tour,
    WaitlistEntry,
)
from . import requirements as req
from . import scheduling as sch
from . import timeclock as tc
from . import training

PIPELINE = (
    LeadStatus.NEW, LeadStatus.TOUR_SCHEDULED, LeadStatus.TOURED, LeadStatus.INTERESTED,
    LeadStatus.PENDING_PAPERWORK, LeadStatus.WAITING_FOR_CCA, LeadStatus.ACTIVE,
)  # fmt: skip
ENROLLING = (
    LeadStatus.INTERESTED, LeadStatus.PENDING_PAPERWORK, LeadStatus.WAITING_FOR_CCA, LeadStatus.ACTIVE,
)  # fmt: skip


def _hours(a: dt.datetime, b: dt.datetime) -> float:
    return (b - a).total_seconds() / 3600


# ---------------------------------------------------------------- leads
def lead_metrics(db: Session, start: dt.date | None = None, end: dt.date | None = None, now: dt.datetime | None = None) -> dict:  # fmt: skip
    """Leads created in the date range (all leads when no range). History-only leads are left out."""
    q = db.query(Lead).filter(Lead.history_only.is_(False))
    if start:
        q = q.filter(Lead.created_at >= dt.datetime.combine(start, dt.time.min, tzinfo=dt.UTC))
    if end:
        q = q.filter(
            Lead.created_at
            < dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, tzinfo=dt.UTC)
        )
    leads = q.all()
    ids = {x.id for x in leads}
    tours = [t for t in db.query(Tour) if t.lead_id in ids]
    toured_ids = {t.lead_id for t in tours if t.outcome == "attended"}
    booked_ids = {t.lead_id for t in tours if t.outcome != "cancelled"}
    by_status = Counter(x.status for x in leads)
    funnel = [
        ("Enquiries", len(leads)),
        (
            "Tour booked",
            sum(
                1
                for x in leads
                if x.id in booked_ids or x.status in PIPELINE[1:] or x.id in toured_ids
            ),
        ),
        ("Toured", sum(1 for x in leads if x.id in toured_ids or x.status in PIPELINE[2:])),
        ("Ready to enroll", sum(1 for x in leads if x.status in ENROLLING or x.activated_at)),
        ("Enrolled", sum(1 for x in leads if x.status == LeadStatus.ACTIVE)),
    ]
    sources: dict[str, dict] = {}
    for x in leads:
        s = sources.setdefault(x.source, {"leads": 0, "toured": 0, "enrolled": 0})
        s["leads"] += 1
        s["toured"] += x.id in toured_ids
        s["enrolled"] += x.status == LeadStatus.ACTIVE
    for s in sources.values():
        s["conversion"] = round(s["enrolled"] / s["leads"], 3) if s["leads"] else None
    waits = sorted(_hours(x.created_at, x.first_response_at) for x in leads if x.first_response_at)
    now = now or dt.datetime.now(dt.UTC)
    awaiting = [x for x in leads if not x.first_response_at and x.status == LeadStatus.NEW]
    decided = [t for t in tours if t.outcome in ("attended", "no_show")]
    lost = Counter(
        x.not_enrolled_reason
        for x in leads
        if x.status == LeadStatus.NOT_ENROLLED and x.not_enrolled_reason
    )
    return {
        "total": len(leads),
        "by_status": dict(by_status),
        "funnel": [{"stage": k, "count": v} for k, v in funnel],
        "by_source": sources,
        "lost_reasons": dict(lost),
        "conversion_rate": round(by_status[LeadStatus.ACTIVE] / len(leads), 3) if leads else None,
        "response": {
            "answered": len(waits),
            "avg_hours": round(sum(waits) / len(waits), 1) if waits else None,
            "median_hours": round(statistics.median(waits), 1) if waits else None,
            "within_24h_pct": round(100 * sum(w <= 24 for w in waits) / len(waits))
            if waits
            else None,
            "waiting_now": len(awaiting),
            "longest_wait_hours": round(
                max((_hours(x.created_at, now) for x in awaiting), default=0), 1
            ),
        },
        "tour_no_show_rate": round(sum(t.outcome == "no_show" for t in decided) / len(decided), 3)
        if decided
        else None,
        "tours_attended": len(toured_ids),
    }


# ---------------------------------------------------------------- enrollment and occupancy
def occupancy(db: Session, today: dt.date) -> list[dict]:
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    counts: Counter = Counter()
    children = db.query(Child).filter_by(active=True).all()
    for c in children:
        p = req.placement(rooms, c, today, cfg)
        if p:
            counts[p.room_id] += 1
    wait = Counter(w.room_id for w in db.query(WaitlistEntry))
    out = []
    for r in rooms:
        n = counts[r.id]
        out.append({
            "room_id": r.id, "room": r.name, "capacity": r.capacity, "enrolled": n,
            "open_places": max(0, r.capacity - n), "occupancy_pct": round(100 * n / r.capacity) if r.capacity else None,
            "waitlist": wait[r.id],
        })  # fmt: skip
    return out


def next_open_day(db: Session, today: dt.date) -> dt.date:
    d = today
    for _ in range(14):
        if req.is_open_day(db, d):
            return d
        d += dt.timedelta(days=1)
    return today


def ratio_check(db: Session, day: dt.date) -> dict:
    """At each room's busiest block: children present, teachers scheduled, children per teacher vs the limit."""
    ctx = sch.load_context(db)
    needs = req.day_needs(db, day)
    sched = db.query(Schedule).filter_by(week_start=day - dt.timedelta(days=day.weekday())).first()
    shifts = [s for s in (sch.active_shifts(sched) if sched else []) if s.date == day]
    rows = []
    for r in ctx.rooms:
        best = None
        for n in needs.needs:
            if r.id in n.rooms and n.children and (best is None or n.children > best.children):
                best = n
        if best is None:
            rows.append({"room": r.name, "children": 0, "teachers": None, "ratio_limit": r.ratio_children, "children_per_teacher": None, "status": "empty"})  # fmt: skip
            continue
        teachers = None
        if sched is not None:
            teachers = sum(
                1
                for s in shifts
                if s.room_id in best.rooms and best.block in sch.shift_blocks(s, ctx.grid)
            )
        cpt = round(best.children / teachers, 1) if teachers else None
        limit = best.ratio or r.ratio_children
        status = (
            "no_schedule" if teachers is None else ("over" if teachers < best.required else "ok")
        )
        rows.append({
            "room": r.name, "children": best.children, "busiest_time": f"{ctx.grid.start_of(best.block):%H:%M}",
            "required": best.required, "teachers": teachers, "ratio_limit": limit,
            "children_per_teacher": cpt, "status": status,
        })  # fmt: skip
    return {"date": day, "schedule": sched.status if sched else None, "rooms": rows}


# ---------------------------------------------------------------- labor
def labor_weeks(db: Session, first_monday: dt.date, weeks: int) -> list[dict]:
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    children = db.query(Child).filter_by(active=True).all()
    rates = {p.user_id: p.hourly_rate_cents for p in db.query(StaffProfile)}
    out = []
    for w in range(weeks):
        monday = first_monday + dt.timedelta(days=7 * w)
        days = req.open_dates(db, monday)
        enrolled = sum(1 for c in children if any(req.placement(rooms, c, d, cfg) for d in days))
        sched = db.query(Schedule).filter_by(week_start=monday).first()
        hours, cents, missing = 0.0, 0, False
        if sched:
            for s in sch.active_shifts(sched):
                hours += s.paid_hours
                if rates.get(s.user_id) is None:
                    missing = True
                else:
                    cents += round(s.paid_hours * rates[s.user_id])  # type: ignore[operator]
        out.append({
            "week_start": monday, "schedule": sched.status if sched else None, "children": enrolled,
            "scheduled_hours": round(hours, 2), "scheduled_cents": cents, "missing_rate": missing,
            "hours_per_child": round(hours / enrolled, 2) if enrolled and hours else None,
            "cents_per_child": round(cents / enrolled) if enrolled and cents else None,
        })  # fmt: skip
    return out


# ---------------------------------------------------------------- people
def training_summary(db: Session, today: dt.date) -> dict:
    m = training.matrix(db, today)
    c: Counter = Counter()
    for row in m["rows"]:
        for cell in row["cells"].values():
            if cell:
                c[cell["status"]] += 1
    return {k: c[k] for k in ("current", "expiring", "expired", "missing")}


def approvals(db: Session) -> dict:
    return {
        "time_off_and_availability": db.query(ChangeRequest).filter_by(status="pending").count(),
        "shift_swaps": db.query(ShiftSwap).filter_by(status="pending_manager").count(),
        "emails_to_review": db.query(Message).filter_by(status="needs_review").count(),
    }


def clock_today(db: Session, today: dt.date, now: dt.datetime) -> dict:
    rows = tc.board(db, today, now)
    return {
        "clocked_in_now": sum(1 for r in rows if r["status"].startswith("in")),
        "late_or_no_show": sum(
            1 for r in rows if r["status"] in ("no_punch",) or r["status"].endswith("_late")
        ),
        "forgot_to_clock_out": sum(1 for r in rows if "missing_clock_out" in r["flags"]),
    }


def next_schedule_status(db: Session, today: dt.date) -> dict:
    out = []
    for w in range(1, 3):
        monday = today - dt.timedelta(days=today.weekday()) + dt.timedelta(days=7 * w)
        s = db.query(Schedule).filter_by(week_start=monday).first()
        out.append({"week_start": monday, "status": s.status if s else "none"})
    return {"weeks": out}
