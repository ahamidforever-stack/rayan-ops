"""Staffing forecast: 12 weeks, three scenarios, shortfall and overstaffing alerts.

Plain arithmetic on the same ratio and room rules the scheduler uses (services/requirements.py).
No AI model is involved. Every number that is a business choice lives in the settings table.

Scenarios:
  confirmed  : enrolled children only.
  expected   : plus leads, each counted as a fraction (their chance of enrolling) from their start date.
  optimistic : plus leads at the higher optimistic chances.
Required teachers per room group and 30-minute block = ceil(children / ratio), the same rule as
Phase 3. Fractions of a child are added up before rounding up.
"""

from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..models import (
    Child,
    ChildSlot,
    Lead,
    Role,
    RoomCombination,
    Schedule,
    StaffProfile,
)
from . import requirements as req
from . import scheduling as sch
from .followups import EmailRun, _users
from .settings_service import get_setting

SCENARIOS = ("confirmed", "expected", "optimistic")
DAY_NAMES = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
ALLOWED_OVERSTAFF_ACTIONS = ("shorter_shifts", "move_teacher", "unpaid_time_off")


def monday_of(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def _days(value) -> set[int]:
    out: set[int] = set()
    for d in value or []:
        if isinstance(d, int):
            out.add(d)
        elif str(d).strip()[:3].lower() in DAY_NAMES:
            out.add(DAY_NAMES[str(d).strip()[:3].lower()])
    return out


@dataclass
class Acc:
    """Running totals for one scenario in one week."""

    rooms: dict[int, dict[str, float]] = field(
        default_factory=lambda: defaultdict(
            lambda: {"children_peak": 0.0, "required_peak": 0.0, "needed_hours": 0.0}
        )
    )
    needed_hours: float = 0.0
    required_peak: int = 0
    short_blocks: int = 0
    short_max: int = 0
    first_short_date: dt.date | None = None


@dataclass
class Entry:
    child: Child
    weights: tuple[float, float, float]  # chance the child is there, per scenario
    lead_id: int | None = None


def load_entries(db: Session, today: dt.date) -> tuple[list[Entry], list[dict]]:
    """Enrolled children (weight 1) and weighted leads placed on their wanted start date."""
    children = db.query(Child).filter_by(active=True).order_by(Child.id).all()
    entries = [Entry(c, (1.0, 1.0, 1.0)) for c in children]
    linked = {c.lead_id for c in children if c.lead_id}
    expected = get_setting(db, "forecast_lead_weights_expected")
    optimistic = get_setting(db, "forecast_lead_weights_optimistic")
    hours = get_setting(db, "forecast_lead_hours")
    open_t, close_t = req.hm(hours["start"]), req.hm(hours["end"])
    ages = get_setting(db, "forecast_program_age_months")
    skipped: list[dict] = []
    q = db.query(Lead).filter(
        Lead.history_only.is_(False), Lead.status.in_(sorted(set(expected) | set(optimistic)))
    )
    for lead in q.order_by(Lead.id):
        if lead.id in linked:
            continue
        if lead.start_date_wanted is None:
            skipped.append(
                {"lead_id": lead.id, "name": lead.parent_name, "reason": "no start date"}
            )
            continue
        start = max(lead.start_date_wanted, today)
        dob = lead.child_dob
        if dob is None and lead.program in ages:
            dob = start - dt.timedelta(days=int(float(ages[lead.program]) * 30.44))
        if dob is None:
            skipped.append(
                {"lead_id": lead.id, "name": lead.parent_name, "reason": "no birth date or program"}
            )
            continue
        child = Child(name=f"lead {lead.id}", dob=dob, enrolled_from=start, active=True)
        days = sorted(d for d in (_days(lead.schedule_days) or {0, 1, 2, 3, 4}) if d < 5)
        child.slots = [ChildSlot(weekday=d, start_time=open_t, end_time=close_t) for d in days]
        entries.append(
            Entry(
                child,
                (0.0, float(expected.get(lead.status, 0)), float(optimistic.get(lead.status, 0))),
                lead.id,
            )
        )
    return entries, skipped


def _lead_factor(db_factors: dict, day: dt.date) -> float:
    return float(db_factors.get(str(day.month), 1.0))


def build(db: Session, today: dt.date) -> dict:
    ctx = sch.load_context(db)
    grid = ctx.grid
    rooms = ctx.rooms
    by_id = {r.id: r for r in rooms}
    cfg = req.settings_cfg(db)
    combos = list(db.query(RoomCombination))
    entries, skipped = load_entries(db, today)
    factors = get_setting(db, "forecast_seasonal_factors")
    horizon = int(get_setting(db, "forecast_horizon_weeks"))
    start_dates = {p.user_id: p.start_date for p in db.query(StaffProfile)}
    teachers = [s for s in ctx.staff.values() if s.is_teacher]
    everyone = list(ctx.staff.values())
    block_h = grid.block_min / 60
    first_monday = monday_of(today)
    weeks: list[dict] = []

    for w in range(horizon):
        week_start = first_monday + dt.timedelta(days=7 * w)
        sc = {s: Acc() for s in SCENARIOS}
        avail_blocks: dict[int, int] = defaultdict(int)
        adult_short_blocks, adult_hours_needed, adult_hours_avail = 0, 0.0, 0.0
        open_days = []
        for day in req.week_dates(week_start):
            if not req.is_open_day(db, day):
                continue
            open_days.append(day)
            factor = _lead_factor(factors, day)
            buckets: list[list[tuple[req.Placement, tuple[float, float, float]]]] = [
                [] for _ in range(grid.count)
            ]
            for e in entries:
                p = req.placement(rooms, e.child, day, cfg)
                if p is None:
                    continue
                wts = e.weights if e.lead_id is None else (e.weights[0], min(1.0, e.weights[1] * factor), min(1.0, e.weights[2] * factor))  # fmt: skip
                for slot in e.child.slots:
                    if slot.weekday != day.weekday():
                        continue
                    s0 = slot.start_time.hour * 60 + slot.start_time.minute
                    e0 = slot.end_time.hour * 60 + slot.end_time.minute
                    for i in range(grid.count):
                        b0 = grid.minutes_of(i)
                        if s0 < b0 + grid.block_min and e0 > b0:
                            buckets[i].append((p, wts))
            for i in range(grid.count):
                teachers_here = sum(
                    1
                    for t in teachers
                    if (start_dates.get(t.user_id) or dt.date.min) <= day
                    and ctx.available(t.user_id, day, i)
                )
                for t in teachers:
                    if (start_dates.get(t.user_id) or dt.date.min) <= day and ctx.available(
                        t.user_id, day, i
                    ):
                        avail_blocks[t.user_id] += 1
                adults_here = sum(
                    1
                    for t in everyone
                    if (start_dates.get(t.user_id) or dt.date.min) <= day
                    and ctx.available(t.user_id, day, i)
                )
                adult_hours_avail += adults_here * block_h
                adult_hours_needed += ctx.min_adults * block_h
                adult_short_blocks += adults_here < ctx.min_adults
                groups = req._groups(db, day, grid.start_of(i), rooms, combos)
                total_required = {s: 0 for s in SCENARIOS}
                for group in groups:
                    for si, name in enumerate(SCENARIOS):
                        members = [
                            (p, wt[si]) for p, wt in buckets[i] if p.room_id in group and wt[si] > 0
                        ]
                        n = sum(wt for _, wt in members)
                        if n <= 1e-9:
                            continue
                        mixed = by_id[group[0]].mixed_ratio_children if len(group) == 1 else None
                        if mixed and cfg["toddler_mode"] == "split_group":
                            room = by_id[group[0]]
                            t_n = sum(wt for p, wt in members if p.transition)
                            required = math.ceil(round(t_n / mixed, 6)) + math.ceil(
                                round((n - t_n) / room.ratio_children, 6)
                            )
                        else:
                            used = min(req._child_ratio(by_id, p) for p, _ in members)
                            required = math.ceil(round(n / used, 6))
                        total_required[name] += required
                        key = group[0]
                        r = sc[name].rooms[key]
                        r["required_peak"] = max(r["required_peak"], required)
                        r["needed_hours"] += required * block_h
                        for rid in group:
                            r2 = sc[name].rooms[rid]
                            r2["children_peak"] = max(
                                r2["children_peak"],
                                sum(wt for p, wt in members if p.room_id == rid),
                            )
                for name in SCENARIOS:
                    need = total_required[name]
                    sc[name].needed_hours += need * block_h
                    sc[name].required_peak = max(sc[name].required_peak, need)
                    if need > teachers_here:
                        sc[name].short_blocks += 1
                        sc[name].short_max = max(sc[name].short_max, need - teachers_here)
                        if sc[name].first_short_date is None and day >= today:
                            sc[name].first_short_date = day
        supply = sum(min(s.cap, avail_blocks[s.user_id] * block_h) for s in teachers)
        scen_out: dict[str, dict] = {}
        week: dict = {
            "week_start": week_start,
            "open_days": len(open_days),
            "available_hours": round(supply, 2),
            "min_adults": {
                "needed_hours": round(adult_hours_needed, 2),
                "available_hours": round(adult_hours_avail, 2),
                "short_blocks": adult_short_blocks,
            },
            "scenarios": scen_out,
        }
        for name in SCENARIOS:
            d = sc[name]
            hours_short = max(0.0, d.needed_hours - supply)
            ends_ok = (week_start + dt.timedelta(days=6)) >= today
            is_short = ends_ok and (d.short_blocks > 0 or hours_short > 0.01)
            first = d.first_short_date or (max(week_start, today) if is_short else None)
            scen_out[name] = {
                "rooms": {
                    str(rid): {
                        "room": by_id[rid].name,
                        "children_peak": round(v["children_peak"], 2),
                        "required_peak": v["required_peak"],
                        "needed_hours": round(v["needed_hours"], 2),
                    }
                    for rid, v in sorted(d.rooms.items())
                },
                "needed_hours": round(d.needed_hours, 2),
                "required_peak": d.required_peak,
                "short_blocks": d.short_blocks,
                "short_teachers": d.short_max,
                "hours_short": round(hours_short, 2),
                "short": is_short,
                "first_short_date": first,
            }
        weeks.append(week)

    episodes = {name: _episodes(db, weeks, name, today) for name in SCENARIOS}
    over = overstaffing(db, weeks, ctx, today)
    alerts = _alerts(db, episodes, over, weeks, skipped, today)
    return {
        "today": today,
        "horizon_weeks": horizon,
        "weeks": weeks,
        "episodes": episodes,
        "overstaffing": over,
        "alerts": alerts,
        "skipped_leads": skipped,
        "rooms": [{"id": r.id, "name": r.name} for r in rooms],
        "lead_count": sum(1 for e in entries if e.lead_id),
    }


# ---------------------------------------------------------------- shortfalls
def _episodes(db: Session, weeks: list[dict], scenario: str, today: dt.date) -> list[dict]:
    hiring = int(get_setting(db, "hiring_lead_days"))
    ft_hours = float(get_setting(db, "max_weekly_hours"))
    out: list[dict] = []
    cur: dict | None = None
    for wk in weeks:
        d = wk["scenarios"][scenario]
        if not d["short"]:
            cur = None
            continue
        if cur is None:
            cur = {
                "scenario": scenario, "first_date": d["first_short_date"], "last_week": wk["week_start"],
                "weeks": 0, "max_short_teachers": 0, "peak_hours_short": 0.0,
            }  # fmt: skip
            out.append(cur)
        cur["weeks"] += 1
        cur["last_week"] = wk["week_start"]
        cur["max_short_teachers"] = max(cur["max_short_teachers"], d["short_teachers"])
        cur["peak_hours_short"] = max(cur["peak_hours_short"], d["hours_short"])
    for e in out:
        first: dt.date = e["first_date"]
        e["hire_by"] = first - dt.timedelta(days=hiring)
        e["days_until"] = (first - today).days
        e["urgent"] = first <= today + dt.timedelta(days=hiring)
        e["full_time_needed"] = max(
            e["max_short_teachers"], math.ceil(round(e["peak_hours_short"] / ft_hours, 6))
        )
        e["text"] = hiring_text(db, e, hiring, today)
    return out


def hiring_text(db: Session, e: dict, hiring_days: int, today: dt.date) -> str:
    part = float(get_setting(db, "part_time_target_hours"))
    n = max(1, e["full_time_needed"])
    names = {"confirmed": "already-enrolled children", "expected": "enrolled children plus likely enrollments",
             "optimistic": "the optimistic enrollment outlook"}  # fmt: skip
    text = (
        f"Based on {names[e['scenario']]}, there are not enough teachers from {e['first_date']:%B %d}"
        f" ({e['weeks']} week{'s' if e['weeks'] != 1 else ''} affected, short by up to {e['max_short_teachers']}"
        f" teacher{'s' if e['max_short_teachers'] != 1 else ''} at the busiest time"
    )
    if e["peak_hours_short"] > 0:
        text += f" and about {e['peak_hours_short']:.0f} hours in the worst week"
    text += f"). Plan to add about {n} full-time teacher{'s' if n != 1 else ''}"
    text += f" (or part-time teachers working about {part:.0f} hours a week)."
    if e["urgent"]:
        text += (
            f" Hiring takes about {hiring_days // 7} weeks (recruiting plus a week of onboarding)"
            " and the shortage starts sooner than that, so start recruiting now"
            " and cover with substitutes or a changed schedule in the meantime."
        )
    else:
        text += f" Hiring takes about {hiring_days // 7} weeks, so start recruiting by {e['hire_by']:%B %d}."
    return text


# ---------------------------------------------------------------- overstaffing
def overstaffing(db: Session, weeks: list[dict], ctx: sch.Context, today: dt.date) -> dict:
    scenario = str(get_setting(db, "alert_scenario"))
    scenario = scenario if scenario in SCENARIOS else "expected"
    threshold = float(get_setting(db, "overstaff_threshold_pct")) / 100
    min_weeks = int(get_setting(db, "overstaff_min_weeks"))
    rates = {s.user_id: s.rate_cents for s in ctx.staff.values()}
    by_week: dict[dt.date, Schedule] = {}
    for s in db.query(Schedule).filter(Schedule.status.in_(("draft", "published"))):
        by_week[s.week_start] = s
    rows: list[dict] = []
    for wk in weeks:
        sched = by_week.get(wk["week_start"])
        if sched is None or wk["week_start"] + dt.timedelta(days=6) < today:
            rows.append({"week_start": wk["week_start"], "scheduled": False, "flagged": False})
            continue
        per_room: dict[int, float] = defaultdict(float)
        cents, hours = 0.0, 0.0
        for sh in sch.active_shifts(sched):
            st = ctx.staff.get(sh.user_id)
            if st is None or not st.is_teacher or sh.room_id is None:
                continue
            per_room[sh.room_id] += sh.paid_hours
            hours += sh.paid_hours
            if rates.get(sh.user_id) is not None:
                cents += sh.paid_hours * rates[sh.user_id]  # type: ignore[operator]
        d = wk["scenarios"][scenario]
        need = d["needed_hours"]
        excess = hours - need
        flagged = hours > 0 and excess > 0 and (need == 0 or excess / need > threshold)
        avg = cents / hours if hours and cents else None
        rows.append({
            "week_start": wk["week_start"], "scheduled": True, "scheduled_hours": round(hours, 2),
            "needed_hours": need, "excess_hours": round(max(0.0, excess), 2),
            "excess_pct": round(excess / need * 100, 1) if need else None, "flagged": flagged,
            "excess_cents": round(max(0.0, excess) * avg) if avg else None,
            "rooms": [
                {"room_id": rid, "room": next((r.name for r in ctx.rooms if r.id == rid), str(rid)),
                 "scheduled_hours": round(h, 2), "needed_hours": d["rooms"].get(str(rid), {}).get("needed_hours", 0.0)}
                for rid, h in sorted(per_room.items())
            ],
        })  # fmt: skip
    runs: list[list[dict]] = []
    cur: list[dict] = []
    for r in rows:
        if r["flagged"]:
            cur.append(r)
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    findings = []
    for run in runs:
        if len(run) < min_weeks:
            continue
        excess = sum(r["excess_hours"] for r in run)
        cost = (
            None
            if any(r["excess_cents"] is None for r in run)
            else sum(r["excess_cents"] for r in run)
        )
        short_rooms = sorted(
            {
                x["room"]
                for r in run
                for x in r["rooms"]
                if x["scheduled_hours"] + 0.01 < x["needed_hours"]
            }
        )
        over_rooms = sorted(
            {
                x["room"]
                for r in run
                for x in r["rooms"]
                if x["scheduled_hours"] > x["needed_hours"] + 0.01
            }
        )
        findings.append({
            "first_week": run[0]["week_start"], "weeks": len(run), "excess_hours": round(excess, 2),
            "excess_cents": cost, "over_rooms": over_rooms, "short_rooms": short_rooms,
            "suggestions": suggestions(run, over_rooms, short_rooms),
        })  # fmt: skip
    return {"scenario": scenario, "threshold_pct": threshold * 100, "min_weeks": min_weeks, "weeks": rows, "findings": findings}  # fmt: skip


def suggestions(run: list[dict], over_rooms: list[str], short_rooms: list[str]) -> list[dict]:
    """Only the three actions the director allows. Nothing else is ever suggested."""
    avg_excess = sum(r["excess_hours"] for r in run) / len(run)
    where = f" in {', '.join(over_rooms)}" if over_rooms else ""
    move = (
        f"Move a teacher from {over_rooms[0] if over_rooms else 'the room with extra hours'} to {', '.join(short_rooms)} for part of the week."
        if short_rooms
        else "Move a teacher to another room for part of the week where children need more adults at busy times."
    )
    return [
        {"action": "shorter_shifts", "text": f"Shorten some shifts{where} by about {avg_excess:.0f} hours a week in total."},
        {"action": "move_teacher", "text": move},
        {"action": "unpaid_time_off", "text": "Offer unpaid time off to staff who would like it on the quietest days."},
    ]  # fmt: skip


# ---------------------------------------------------------------- alerts
def _alerts(db, episodes, over, weeks, skipped, today) -> list[dict]:
    out: list[dict] = []
    for name in SCENARIOS:
        for e in episodes[name]:
            severity = "info" if name == "optimistic" else ("urgent" if e["urgent"] else "warning")
            out.append({
                "kind": "shortfall", "scenario": name,
                "severity": severity,
                "title": f"Not enough teachers from {e['first_date']:%b %d} ({name})",
                "detail": e["text"], "date": e["first_date"], "key_week": monday_of(max(e["first_date"], today)),
            })  # fmt: skip
    for f in over["findings"]:
        cost = (
            f" Extra cost about ${f['excess_cents'] / 100:,.0f}."
            if f["excess_cents"] is not None
            else ""
        )
        out.append({
            "kind": "overstaffing", "scenario": over["scenario"], "severity": "warning",
            "title": f"Too many scheduled hours for {f['weeks']} weeks from {f['first_week']:%b %d}",
            "detail": f"About {f['excess_hours']:.0f} more teacher hours are scheduled than needed.{cost}",
            "date": f["first_week"], "suggestions": f["suggestions"],
        })  # fmt: skip
    for wk in weeks[:3]:
        if wk["open_days"] and wk["scenarios"]["confirmed"]["needed_hours"] > 0:
            if not next(
                (
                    r
                    for r in over["weeks"]
                    if r["week_start"] == wk["week_start"] and r["scheduled"]
                ),
                None,
            ):
                if wk["week_start"] + dt.timedelta(days=6) >= today:
                    out.append({
                        "kind": "no_schedule", "scenario": None, "severity": "info",
                        "title": f"No schedule yet for the week of {wk['week_start']:%b %d}",
                        "detail": "Open Schedule and build one.", "date": wk["week_start"],
                    })  # fmt: skip
    if skipped:
        out.append({
            "kind": "leads_ignored", "scenario": None, "severity": "info",
            "title": f"{len(skipped)} lead(s) left out of the forecast",
            "detail": "They have no start date, or no birth date and no program: " + ", ".join(s["name"] for s in skipped[:5]),
            "date": today,
        })  # fmt: skip
    order = {"urgent": 0, "warning": 1, "info": 2}
    out.sort(key=lambda a: (order[a["severity"]], str(a["date"])))
    return out


def run_alerts(db: Session, now: dt.datetime, today: dt.date | None = None) -> dict:
    """Email the director and office assistant once per urgent shortfall week. Safe to repeat."""
    today = today or now.astimezone(_local(db)).date()
    data = build(db, today)
    scenario = str(get_setting(db, "alert_scenario"))
    run = EmailRun(db, now)
    urgent = [e for e in data["episodes"].get(scenario, []) if e["urgent"]]
    for e in urgent:
        week = monday_of(max(e["first_date"], today))
        run.staff(
            _users(db, Role.DIRECTOR, Role.OFFICE),
            "staffing_shortfall_urgent",
            f"shortfall-{scenario}-{week}",
            {
                "items": e["text"],
                "start_date": f"{e['first_date']:%B %d, %Y}",
                "director_name": get_setting(db, "director_display_name"),
            },  # fmt: skip
            urgent=True,
        )
    db.commit()
    return {"urgent": len(urgent), "queued": run.sent, "blocked": run.blocked}


def _local(db: Session):
    from .leads import tz

    return tz(db)


def digest_lines(db: Session, today: dt.date) -> list[str]:
    data = build(db, today)
    lines = ["", "STAFFING"]
    urgent = [a for a in data["alerts"] if a["severity"] == "urgent"]
    if urgent:
        lines += [f"URGENT: {a['title']}. {a['detail']}" for a in urgent]
    other = [
        a
        for a in data["alerts"]
        if a["kind"] in ("shortfall", "overstaffing") and a["severity"] != "urgent"
    ]
    lines += [f"{a['title']}. {a['detail']}" for a in other]
    if not urgent and not other:
        lines.append("No staffing shortfall or overstaffing is forecast for the next 12 weeks.")
    nxt = data["weeks"][:4]
    lines.append("Next weeks (teacher hours needed expected / confirmed / available):")
    for wk in nxt:
        e, c = wk["scenarios"]["expected"], wk["scenarios"]["confirmed"]
        lines.append(
            f"  Week of {wk['week_start']:%b %d}: {e['needed_hours']:.0f} / {c['needed_hours']:.0f} / {wk['available_hours']:.0f}"
        )
    return lines
