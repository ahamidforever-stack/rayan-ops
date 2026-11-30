"""Report catalog. Each report returns the same shape so one screen and one CSV writer serve all.

{"title", "description", "summary": [[label, value]], "tables": [{"title", "columns", "rows"}]}
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections import defaultdict
from collections.abc import Callable

from sqlalchemy.orm import Session

from ..models import Child
from . import forecast, metrics, training
from . import requirements as req
from . import timeclock as tc
from .settings_service import get_setting


def _money(cents: int | None) -> str:
    return "" if cents is None else f"{cents / 100:,.2f}"


def _pct(x: float | None) -> str:
    return "" if x is None else f"{x * 100:.0f}%"


def _label(s: str) -> str:
    return s.replace("_", " ").capitalize()


def leads_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    m = metrics.lead_metrics(db, start, end)
    r = m["response"]
    return {
        "title": "Leads and enrollment funnel",
        "description": f"Enquiries created {start} to {end}. History-only leads are not counted.",
        "summary": [
            ["Enquiries", m["total"]], ["Conversion to enrolled", _pct(m["conversion_rate"])],
            ["Tours attended", m["tours_attended"]], ["Tour no-show rate", _pct(m["tour_no_show_rate"])],
            ["Average hours to first response", r["avg_hours"] if r["avg_hours"] is not None else "no data"],
            ["Answered within 24 hours", f"{r['within_24h_pct']}%" if r["within_24h_pct"] is not None else "no data"],
            ["Waiting for a first response now", r["waiting_now"]],
        ],  # fmt: skip
        "tables": [
            {"title": "Funnel", "columns": ["Stage", "Families"], "rows": [[f["stage"], f["count"]] for f in m["funnel"]]},
            {"title": "By status", "columns": ["Status", "Families"], "rows": [[_label(k), v] for k, v in sorted(m["by_status"].items())]},
            {"title": "By source", "columns": ["Source", "Enquiries", "Toured", "Enrolled", "Conversion"],
             "rows": [[_label(k), v["leads"], v["toured"], v["enrolled"], _pct(v["conversion"])] for k, v in sorted(m["by_source"].items())]},
            {"title": "Why families did not enroll", "columns": ["Reason", "Families"], "rows": [[_label(k), v] for k, v in sorted(m["lost_reasons"].items())]},
        ],
    }  # fmt: skip


def enrollment_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    occ = metrics.occupancy(db, today)
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    children = db.query(Child).order_by(Child.id).all()
    joined = [c for c in children if c.enrolled_from and start <= c.enrolled_from <= end]
    leaving = [c for c in children if c.enrolled_until and start <= c.enrolled_until <= end]
    ages: dict[str, int] = defaultdict(int)
    for c in children:
        if req.placement(rooms, c, today, cfg):
            months = req.months_between(c.dob, today)
            ages[
                "Under 12 months"
                if months < 12
                else "1 year"
                if months < 24
                else "2 years"
                if months < 36
                else "3 years and older"
            ] += 1
    return {
        "title": "Enrollment and occupancy",
        "description": f"Occupancy as of {today}; arrivals and departures {start} to {end}.",
        "summary": [
            ["Children enrolled", sum(o["enrolled"] for o in occ)],
            ["Licensed capacity", sum(o["capacity"] for o in occ)],
            ["Open places", sum(o["open_places"] for o in occ)],
            ["Joining in range", len(joined)], ["Leaving in range", len(leaving)],
        ],  # fmt: skip
        "tables": [
            {"title": "By room", "columns": ["Room", "Enrolled", "Capacity", "Open places", "Occupancy", "Waitlist"],
             "rows": [[o["room"], o["enrolled"], o["capacity"], o["open_places"], f"{o['occupancy_pct']}%", o["waitlist"]] for o in occ]},
            {"title": "By age", "columns": ["Age", "Children"], "rows": [[k, v] for k, v in sorted(ages.items())]},
            {"title": "Joining in range", "columns": ["Child", "Start date"], "rows": [[c.name, c.enrolled_from] for c in joined]},
            {"title": "Leaving in range", "columns": ["Child", "Last day"], "rows": [[c.name, c.enrolled_until] for c in leaving]},
        ],
    }  # fmt: skip


def forecast_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    f = forecast.build(db, today)
    rows = []
    for wk in f["weeks"]:
        e = wk["scenarios"]
        rows.append([
            wk["week_start"], e["confirmed"]["needed_hours"], e["expected"]["needed_hours"], e["optimistic"]["needed_hours"],
            wk["available_hours"], e["expected"]["short_teachers"], "yes" if e["expected"]["short"] else "no",
        ])  # fmt: skip
    room_rows = []
    for wk in f["weeks"]:
        for rid, v in wk["scenarios"]["expected"]["rooms"].items():
            c = wk["scenarios"]["confirmed"]["rooms"].get(rid, {})
            room_rows.append(
                [
                    wk["week_start"],
                    v["room"],
                    c.get("children_peak", 0),
                    v["children_peak"],
                    c.get("required_peak", 0),
                    v["required_peak"],
                ]
            )
    return {
        "title": "Staffing forecast",
        "description": f"{f['horizon_weeks']} weeks from {today}. Teacher hours needed under each scenario against hours available.",
        "summary": [[a["title"], a["detail"]] for a in f["alerts"] if a["kind"] in ("shortfall", "overstaffing")] or [["Alerts", "none"]],
        "tables": [
            {"title": "Teacher hours by week", "columns": ["Week of", "Needed (confirmed)", "Needed (expected)", "Needed (optimistic)", "Available", "Short teachers (expected)", "Shortfall (expected)"], "rows": rows},
            {"title": "Busiest time by room (children and teachers needed)", "columns": ["Week of", "Room", "Children (confirmed)", "Children (expected)", "Teachers (confirmed)", "Teachers (expected)"], "rows": room_rows},
        ],
    }  # fmt: skip


def labor_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    first = start - dt.timedelta(days=start.weekday())
    n = min(26, max(1, ((end - first).days // 7) + 1))
    weeks = metrics.labor_weeks(db, first, n)
    total = sum(w["scheduled_cents"] for w in weeks)
    hours = sum(w["scheduled_hours"] for w in weeks)
    return {
        "title": "Labor hours and cost per child",
        "description": "From the weekly schedules (draft and published). Actual clocked hours are in the Time clock hours report.",
        "summary": [["Scheduled hours", round(hours, 1)], ["Scheduled cost ($)", _money(total)]],
        "tables": [{
            "title": "By week",
            "columns": ["Week of", "Schedule", "Children", "Scheduled hours", "Cost ($)", "Hours per child", "Cost per child ($)", "Missing pay rates"],
            "rows": [[w["week_start"], w["schedule"] or "none", w["children"], w["scheduled_hours"], _money(w["scheduled_cents"]), w["hours_per_child"] or "", _money(w["cents_per_child"]), "yes" if w["missing_rate"] else ""] for w in weeks],
        }],
    }  # fmt: skip


def hours_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    mult = float(get_setting(db, "overtime_multiplier"))
    people = tc.hours(db, start, end)
    rows, total = [], 0
    for p in people:
        gross = p.gross_cents(mult)
        total += gross or 0
        rows.append([p.name, p.job_title, round(p.regular, 2), round(p.overtime, 2), round(p.total, 2), _money(p.rate_cents), _money(gross), p.open_entries, p.edited_entries])  # fmt: skip
    return {
        "title": "Time clock hours",
        "description": f"Hours clocked {start} to {end}. Overtime is counted per Monday to Sunday week. Pay is an estimate for checking.",
        "summary": [["Total hours", round(sum(p.total for p in people), 1)], ["Estimated gross pay ($)", _money(total)]],
        "tables": [{"title": "By person", "columns": ["Name", "Job", "Regular hours", "Overtime hours", "Total hours", "Hourly rate ($)", "Estimated pay ($)", "Open entries", "Edited entries"], "rows": rows}],
    }  # fmt: skip


def training_report(db: Session, start: dt.date, end: dt.date, today: dt.date) -> dict:
    m = training.matrix(db, today)
    names = {t["id"]: t["name"] for t in m["types"]}
    issues = []
    for row in m["rows"]:
        for tid, cell in row["cells"].items():
            if cell and cell["status"] != "current":
                issues.append(
                    [
                        row["name"],
                        row["job_title"],
                        names[int(tid)],
                        cell["status"],
                        cell.get("expires_on") or "",
                    ]
                )
    s = metrics.training_summary(db, today)
    return {
        "title": "Training and records compliance",
        "description": f"Status on {today}. Lists everything that is expiring, expired or missing.",
        "summary": [[_label(k), v] for k, v in s.items()],
        "tables": [{"title": "Needs attention", "columns": ["Name", "Job", "Item", "Status", "Expires"], "rows": issues}],
    }  # fmt: skip


CATALOG: dict[str, tuple[str, str, Callable]] = {
    "leads": ("Leads and enrollment funnel", "Funnel, sources, response time, no-shows, lost reasons", leads_report),
    "enrollment": ("Enrollment and occupancy", "Children by room and age, open places, waitlist, arrivals and departures", enrollment_report),
    "forecast": ("Staffing forecast", "12 weeks, three scenarios, shortfalls", forecast_report),
    "labor": ("Labor hours and cost per child", "Scheduled hours and cost by week", labor_report),
    "hours": ("Time clock hours", "Hours worked, overtime and estimated pay", hours_report),
    "training": ("Training and records compliance", "Expiring, expired and missing items", training_report),
}  # fmt: skip


def to_csv(report: dict) -> str:
    out = io.StringIO()
    w = csv.writer(out)

    def safe(v):
        return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v

    w.writerow([safe(report["title"])])
    w.writerow([safe(report["description"])])
    for label, value in report["summary"]:
        w.writerow([safe(label), safe(value)])
    for t in report["tables"]:
        w.writerow([])
        w.writerow([safe(t["title"])])
        w.writerow([safe(c) for c in t["columns"]])
        for row in t["rows"]:
            w.writerow([safe(v) for v in row])
    return out.getvalue()
