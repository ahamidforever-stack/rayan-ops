"""Forecast, dashboard and reports (managers only)."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Role, User, utcnow
from ..services import audit, forecast, metrics, reports
from ..services import timeclock as tc

router = APIRouter(prefix="/api", tags=["insights"])
MANAGERS = require_roles(*Role.MANAGERS)
ADMIN_DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)


def _today(db: Session) -> dt.date:
    return tc.local_date(db, utcnow())


@router.get("/forecast")
def get_forecast(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return forecast.build(db, _today(db))


@router.post("/forecast/run-alerts")
def run_alerts(db: Session = Depends(get_db), _: User = Depends(ADMIN_DIRECTOR)) -> dict:
    return forecast.run_alerts(db, utcnow())


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    now = utcnow()
    today = tc.local_date(db, now)
    fc = forecast.build(db, today)
    over_by_week = {r["week_start"]: r for r in fc["overstaffing"]["weeks"]}
    weeks = []
    for wk in fc["weeks"]:
        o = over_by_week.get(wk["week_start"], {})
        weeks.append({
            "week_start": wk["week_start"],
            "needed_confirmed": wk["scenarios"]["confirmed"]["needed_hours"],
            "needed_expected": wk["scenarios"]["expected"]["needed_hours"],
            "needed_optimistic": wk["scenarios"]["optimistic"]["needed_hours"],
            "scheduled": o.get("scheduled_hours") if o.get("scheduled") else None,
            "available": wk["available_hours"],
            "short": wk["scenarios"]["expected"]["short"],
        })  # fmt: skip
    monday = today - dt.timedelta(days=today.weekday())
    occ = metrics.occupancy(db, today)
    return {
        "today": today,
        "totals": {
            "enrolled": sum(o["enrolled"] for o in occ),
            "capacity": sum(o["capacity"] for o in occ),
            "waitlist": sum(o["waitlist"] for o in occ),
        },  # fmt: skip
        "occupancy": occ,
        "ratio": metrics.ratio_check(db, metrics.next_open_day(db, today)),
        "alerts": fc["alerts"],
        "hours": weeks,
        "labor": metrics.labor_weeks(db, monday - dt.timedelta(days=21), 8),
        "leads": metrics.lead_metrics(db, today - dt.timedelta(days=90), today, now),
        "training": metrics.training_summary(db, today),
        "approvals": metrics.approvals(db),
        "clock": metrics.clock_today(db, today, now),
        "schedules": metrics.next_schedule_status(db, today),
    }


@router.get("/reports/catalog")
def catalog(_: User = Depends(MANAGERS)) -> list[dict]:
    return [{"key": k, "title": v[0], "description": v[1]} for k, v in reports.CATALOG.items()]


@router.get("/reports/run/{key}")
def run_report(
    key: str,
    start: dt.date | None = None,
    end: dt.date | None = None,
    format: str = "json",
    db: Session = Depends(get_db),
    actor: User = Depends(MANAGERS),
):
    if key not in reports.CATALOG:
        raise HTTPException(404, "unknown report")
    today = _today(db)
    s, e = start or today - dt.timedelta(days=30), end or today
    if e < s or (e - s).days > 366:
        raise HTTPException(422, "pick a range of up to one year")
    data = reports.CATALOG[key][2](db, s, e, today)
    data["key"], data["start"], data["end"] = key, s, e
    if format == "csv":
        audit.log(db, actor, "export", "report", f"{key} {s}..{e}")
        db.commit()
        return Response(reports.to_csv(data), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{key}-{s}-to-{e}.csv"'})  # fmt: skip
    return data
