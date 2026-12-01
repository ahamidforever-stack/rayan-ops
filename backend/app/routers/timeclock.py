"""Clock-in kiosk (tablet, no sign-in, device-locked), corrections, hours and payroll totals."""

import csv
import datetime as dt
import io

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_roles
from ..models import KioskDevice, Role, StaffProfile, TimeEntry, User, utcnow
from ..services import audit
from ..services import timeclock as tc
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["timeclock"])
kiosk = APIRouter(prefix="/api/kiosk", tags=["kiosk"])  # secured by the device token, not a login
MANAGERS = require_roles(*Role.MANAGERS)
ADMIN_DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)
CORRECTORS = require_roles(Role.DIRECTOR, Role.OFFICE)  # only these may change time records


def _fail(exc: tc.PunchError) -> HTTPException:
    return HTTPException(exc.status, str(exc))


def _profile(db: Session, user_id: int) -> StaffProfile:
    p = db.query(StaffProfile).filter_by(user_id=user_id).one_or_none()
    if p is None:
        raise HTTPException(404, "staff member not found")
    return p


# ---------------------------------------------------------------- kiosk (the tablet)
def _device(request: Request, db: Session, token: str | None) -> KioskDevice:
    allowed = get_setting(db, "kiosk_allowed_ips") or []
    ip = request.client.host if request.client else ""
    if allowed and ip not in allowed:
        raise HTTPException(403, "the clock-in screen only works on the center's network")
    try:
        return tc.kiosk_from_token(db, token)
    except tc.PunchError as exc:
        raise _fail(exc) from exc


@kiosk.get("/staff")
def kiosk_staff(
    request: Request,
    db: Session = Depends(get_db),
    x_kiosk_token: str | None = Header(default=None),
) -> list[dict]:
    _device(request, db, x_kiosk_token)
    db.commit()
    rows = db.query(StaffProfile).join(User).filter(User.active.is_(True), StaffProfile.clock_required.is_(True), StaffProfile.pin_hash.isnot(None)).order_by(User.name)  # fmt: skip
    return [{"user_id": p.user_id, "name": p.user.name, "clocked_in": tc.open_entry(db, p.user_id) is not None} for p in rows]  # fmt: skip


class PunchIn(BaseModel):
    user_id: int | None = None
    pin: str | None = Field(default=None, max_length=12)
    badge: str | None = Field(default=None, max_length=80)


@kiosk.post("/punch")
def kiosk_punch(
    body: PunchIn,
    request: Request,
    db: Session = Depends(get_db),
    x_kiosk_token: str | None = Header(default=None),
) -> dict:
    device = _device(request, db, x_kiosk_token)
    now = utcnow()
    try:
        if body.badge:
            profile = db.query(StaffProfile).filter_by(badge_hash=tc._sha(body.badge)).one_or_none()
            if profile is None:
                raise tc.PunchError("badge not recognised", 401)
            return tc.punch(db, profile, device, now, badge=True)
        if body.user_id is None or not body.pin:
            raise tc.PunchError("choose your name and enter your PIN", 422)
        return tc.punch(db, _profile(db, body.user_id), device, now, pin=body.pin)
    except tc.PunchError as exc:
        db.commit()  # keep the failed-PIN counter
        raise _fail(exc) from exc


# ---------------------------------------------------------------- setup (devices, PINs, badges)
class KioskIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)


@router.post("/kiosks", status_code=201)
def add_kiosk(
    body: KioskIn, db: Session = Depends(get_db), actor: User = Depends(ADMIN_DIRECTOR)
) -> dict:
    device, token = tc.new_kiosk(db, body.name)
    audit.log(db, actor, "create", "kiosk", device.id, after={"name": body.name})
    db.commit()
    return {
        "id": device.id,
        "name": device.name,
        "token": token,
        "note": "Shown once. Enter it on the tablet.",
    }


@router.get("/kiosks")
def list_kiosks(db: Session = Depends(get_db), _: User = Depends(ADMIN_DIRECTOR)) -> list[dict]:
    return [{"id": k.id, "name": k.name, "active": k.active, "last_seen_at": k.last_seen_at} for k in db.query(KioskDevice).order_by(KioskDevice.id)]  # fmt: skip


@router.delete("/kiosks/{kid}")
def switch_off_kiosk(
    kid: int, db: Session = Depends(get_db), actor: User = Depends(ADMIN_DIRECTOR)
) -> dict:
    k = db.get(KioskDevice, kid)
    if k is None:
        raise HTTPException(404, "kiosk not found")
    k.active = False
    audit.log(db, actor, "disable", "kiosk", k.id)
    db.commit()
    return {"id": k.id, "active": False}


class PinIn(BaseModel):
    pin: str | None = None


@router.post("/staff/{user_id}/pin")
def set_pin(
    user_id: int, body: PinIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    p = _profile(db, user_id)
    try:
        pin = tc.set_pin(p, body.pin)
    except tc.PunchError as exc:
        raise _fail(exc) from exc
    audit.log(db, actor, "set_pin", "staff", user_id)
    db.commit()
    return {"user_id": user_id, "pin": pin, "note": "Shown once. Tell the person privately."}


@router.post("/staff/{user_id}/badge")
def make_badge(
    user_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    p = _profile(db, user_id)
    secret, image = tc.new_badge(db, p)
    audit.log(db, actor, "new_badge", "staff", user_id)
    db.commit()
    return {"user_id": user_id, "name": p.user.name, "image": image, "note": "Print this once. A new badge cancels the old one."}  # fmt: skip


class RequiredIn(BaseModel):
    clock_required: bool


@router.put("/staff/{user_id}/clock-required")
def set_required(user_id: int, body: RequiredIn, db: Session = Depends(get_db), actor: User = Depends(ADMIN_DIRECTOR)) -> dict:  # fmt: skip
    p = _profile(db, user_id)
    audit.log(db, actor, "update", "staff_clock_required", user_id, before=p.clock_required, after=body.clock_required)  # fmt: skip
    p.clock_required = body.clock_required
    db.commit()
    return {"user_id": user_id, "clock_required": p.clock_required}


# ---------------------------------------------------------------- board and records
def _row(db: Session, e: TimeEntry, now: dt.datetime) -> dict:
    return {
        "id": e.id, "user_id": e.user_id, "name": e.user.name, "clock_in": e.clock_in, "clock_out": e.clock_out,
        "minutes": round(tc.entry_minutes(db, e, now)), "source": e.source, "edited": e.edited,
        "edit_reason": e.edit_reason, "voided": e.voided,
    }  # fmt: skip


@router.get("/timeclock/board")
def get_board(
    date: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    now = utcnow()
    day = date or tc.local_date(db, now)
    return {"date": day, "rows": tc.board(db, day, now)}


@router.get("/timeclock/entries")
def list_entries(start: dt.date, end: dt.date, user_id: int | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:  # fmt: skip
    if (end - start).days > 62:
        raise HTTPException(422, "pick a range of up to 62 days")
    now = utcnow()
    return [_row(db, e, now) for e in tc.entries_between(db, start, end, user_id)]


class EntryIn(BaseModel):
    user_id: int
    clock_in: dt.datetime
    clock_out: dt.datetime | None = None
    reason: str = Field(min_length=3, max_length=300)

    @field_validator("clock_in", "clock_out")
    @classmethod
    def _aware(cls, v: dt.datetime | None) -> dt.datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("include the time zone")
        return v


def _validate(db: Session, body: EntryIn, skip_id: int | None, now: dt.datetime) -> None:
    if body.clock_out is not None and body.clock_out <= body.clock_in:
        raise HTTPException(422, "clock-out must be after clock-in")
    if body.clock_in > now + dt.timedelta(minutes=5) or (body.clock_out and body.clock_out > now + dt.timedelta(minutes=5)):  # fmt: skip
        raise HTTPException(422, "times cannot be in the future")
    if body.clock_out and body.clock_out - body.clock_in > dt.timedelta(hours=24):
        raise HTTPException(422, "a single entry cannot be longer than 24 hours")
    end = body.clock_out or now
    for e in db.query(TimeEntry).filter(
        TimeEntry.user_id == body.user_id, TimeEntry.voided.is_(False)
    ):
        if e.id == skip_id:
            continue
        e_end = e.clock_out or now
        if e.clock_in < end and body.clock_in < e_end:
            raise HTTPException(409, "this overlaps another entry for the same person")


@router.post("/timeclock/entries", status_code=201)
def add_entry(
    body: EntryIn, db: Session = Depends(get_db), actor: User = Depends(CORRECTORS)
) -> dict:
    _profile(db, body.user_id)
    now = utcnow()
    _validate(db, body, None, now)
    e = TimeEntry(user_id=body.user_id, clock_in=body.clock_in, clock_out=body.clock_out, source="manual", edited=True, edit_reason=body.reason, edited_by_id=actor.id)  # fmt: skip
    db.add(e)
    db.flush()
    audit.log(db, actor, "add", "time_entry", e.id, after={"user": body.user_id, "in": body.clock_in, "out": body.clock_out, "reason": body.reason})  # fmt: skip
    db.commit()
    return _row(db, e, now)


@router.put("/timeclock/entries/{eid}")
def edit_entry(
    eid: int, body: EntryIn, db: Session = Depends(get_db), actor: User = Depends(CORRECTORS)
) -> dict:
    e = db.get(TimeEntry, eid)
    if e is None or e.voided:
        raise HTTPException(404, "entry not found")
    now = utcnow()
    body.user_id = e.user_id
    _validate(db, body, e.id, now)
    before = {"in": e.clock_in, "out": e.clock_out}
    e.clock_in, e.clock_out = body.clock_in, body.clock_out
    e.edited, e.edit_reason, e.edited_by_id = True, body.reason, actor.id
    audit.log(db, actor, "edit", "time_entry", e.id, before=before, after={"in": body.clock_in, "out": body.clock_out, "reason": body.reason})  # fmt: skip
    db.commit()
    return _row(db, e, now)


class VoidIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/timeclock/entries/{eid}/void")
def void_entry(
    eid: int, body: VoidIn, db: Session = Depends(get_db), actor: User = Depends(CORRECTORS)
) -> dict:
    e = db.get(TimeEntry, eid)
    if e is None or e.voided:
        raise HTTPException(404, "entry not found")
    e.voided, e.edited, e.edit_reason, e.edited_by_id = True, True, body.reason, actor.id
    audit.log(db, actor, "void", "time_entry", e.id, before={"in": e.clock_in, "out": e.clock_out}, after={"reason": body.reason})  # fmt: skip
    db.commit()
    return {"id": e.id, "voided": True}


class DayHoursIn(BaseModel):
    user_id: int
    date: dt.date
    hours: float
    reason: str = Field(min_length=3, max_length=300)


@router.post("/timeclock/day-hours")
def set_day_hours(body: DayHoursIn, db: Session = Depends(get_db), actor: User = Depends(CORRECTORS)) -> dict:  # fmt: skip
    """Set the total hours a person worked on one day (forgot to punch). Logged with a reason."""
    _profile(db, body.user_id)
    now = utcnow()
    before = round(tc.day_minutes(db, body.user_id, body.date, now) / 60, 2)
    try:
        removed, new = tc.set_day_hours(db, body.user_id, body.date, body.hours, now)
    except tc.PunchError as exc:
        raise _fail(exc) from exc
    for e in removed:
        e.edited, e.edit_reason, e.edited_by_id = True, body.reason, actor.id
    if new is not None:
        new.edited, new.edit_reason, new.edited_by_id = True, body.reason, actor.id
    db.flush()
    audit.log(db, actor, "set_day_hours", "time_entry", f"{body.user_id}:{body.date}", before={"hours": before, "entries": len(removed)}, after={"hours": body.hours, "reason": body.reason})  # fmt: skip
    db.commit()
    return {
        "user_id": body.user_id,
        "date": body.date,
        "hours_before": before,
        "hours_after": body.hours,
    }


# ---------------------------------------------------------------- hours and payroll
def _range(db: Session, start: dt.date | None, end: dt.date | None) -> tuple[dt.date, dt.date]:
    if start and end:
        if end < start or (end - start).days > 62:
            raise HTTPException(422, "pick a range of up to 62 days")
        return start, end
    return tc.period_for(db, tc.local_date(db, utcnow()))


def _hours_rows(db: Session, start: dt.date, end: dt.date) -> dict:
    mult = float(get_setting(db, "overtime_multiplier"))
    people = tc.hours(db, start, end)
    rows, total, missing = [], 0, []
    for p in people:
        gross = p.gross_cents(mult)
        if p.total > 0 and gross is None:
            missing.append(p.name)
        total += gross or 0
        rows.append({
            "user_id": p.user_id, "name": p.name, "job_title": p.job_title,
            "regular_hours": round(p.regular, 2), "overtime_hours": round(p.overtime, 2), "total_hours": round(p.total, 2),
            "weeks": {str(k): round(v, 2) for k, v in sorted(p.weeks.items())},
            "rate_cents": p.rate_cents, "gross_cents": gross, "open_entries": p.open_entries, "edited_entries": p.edited_entries,
        })  # fmt: skip
    return {"start": start, "end": end, "overtime_after_hours": float(get_setting(db, "overtime_after_hours")), "overtime_multiplier": mult, "total_cents": total, "missing_rate": missing, "rows": rows}  # fmt: skip


@router.get("/timeclock/hours")
def hours_report(start: dt.date | None = None, end: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:  # fmt: skip
    s, e = _range(db, start, end)
    return _hours_rows(db, s, e)


def _safe(text: str) -> str:
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text  # spreadsheet formula guard


@router.get("/timeclock/payroll.csv")
def payroll_csv(start: dt.date | None = None, end: dt.date | None = None, format: str = "full", db: Session = Depends(get_db), actor: User = Depends(MANAGERS)) -> Response:  # fmt: skip
    s, e = _range(db, start, end)
    data = _hours_rows(db, s, e)
    out = io.StringIO()
    w = csv.writer(out)
    pay_date = e - dt.timedelta(
        days=2
    )  # the Friday of the period's second week (period runs Monday to Sunday)
    gusto = format == "gusto"  # slim file for Gusto Smart Import, which matches columns by name
    if gusto:
        w.writerow(["First name", "Last name", "Regular hours", "Overtime hours"])
    else:
        w.writerow(["Employee ID", "First name", "Last name", "Job title", "Period start", "Period end", "Pay date", "Regular hours", "Overtime hours", "Hourly rate", "Gross pay"])  # fmt: skip
    for r in data["rows"]:
        if not r["total_hours"]:
            continue
        rate = f"{r['rate_cents'] / 100:.2f}" if r["rate_cents"] is not None else ""
        gross = f"{r['gross_cents'] / 100:.2f}" if r["gross_cents"] is not None else ""
        first, _, last = str(r["name"]).strip().rpartition(" ")
        if not first:
            first, last = last, ""
        if gusto:
            w.writerow(
                [
                    _safe(first),
                    _safe(last),
                    f"{r['regular_hours']:.2f}",
                    f"{r['overtime_hours']:.2f}",
                ]
            )
            continue
        w.writerow([r["user_id"], _safe(first), _safe(last), r["job_title"], s.isoformat(), e.isoformat(), pay_date.isoformat(), f"{r['regular_hours']:.2f}", f"{r['overtime_hours']:.2f}", rate, gross])  # fmt: skip
    audit.log(db, actor, "export", "payroll", f"{s}..{e}")
    db.commit()
    return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="payroll-{s}-to-{e}.csv"'})  # fmt: skip


@router.get("/me/time")
def my_time(week_start: dt.date | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)) -> dict:  # fmt: skip
    now = utcnow()
    monday = tc.monday_of(week_start or tc.local_date(db, now))
    entries = tc.entries_between(db, monday, monday + dt.timedelta(days=6), user.id)
    total = sum(tc.entry_minutes(db, e, now) for e in entries) / 60
    return {"week_start": monday, "total_hours": round(total, 2), "entries": [_row(db, e, now) for e in entries]}  # fmt: skip
