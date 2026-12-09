"""Clock in and out: punches, daily board against the schedule, hours, overtime and pay totals."""

import base64
import datetime as dt
import hashlib
import io
import secrets
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

import qrcode
from sqlalchemy.orm import Session

from ..models import KioskDevice, Schedule, Shift, StaffProfile, TimeEntry, User, utcnow
from ..security import hash_password, verify_password
from .settings_service import get_setting


class PunchError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def tz(db: Session) -> ZoneInfo:
    return ZoneInfo(str(get_setting(db, "timezone")))


def local_date(db: Session, when: dt.datetime) -> dt.date:
    return when.astimezone(tz(db)).date()


def local_hour(db: Session, when: dt.datetime) -> int:
    return when.astimezone(tz(db)).hour


def monday_of(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


# ---------------------------------------------------------------- devices, PINs, badges
def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def new_kiosk(db: Session, name: str) -> tuple[KioskDevice, str]:
    token = secrets.token_urlsafe(32)
    device = KioskDevice(name=name, token_hash=_sha(token))
    db.add(device)
    db.flush()
    return device, token


def kiosk_from_token(db: Session, token: str | None) -> KioskDevice:
    device = (
        db.query(KioskDevice).filter_by(token_hash=_sha(token or "-"), active=True).one_or_none()
    )
    if device is None:
        raise PunchError("this tablet is not set up for clocking in", 403)
    device.last_seen_at = utcnow()
    return device


def set_pin(profile: StaffProfile, pin: str | None = None) -> str:
    pin = pin or f"{secrets.randbelow(10**6):06d}"
    if not (pin.isdigit() and 4 <= len(pin) <= 6):
        raise PunchError("a PIN is 4 to 6 digits", 422)
    profile.pin_hash = hash_password(pin)
    profile.pin_failed, profile.pin_locked_until = 0, None
    return pin


def new_badge(db: Session, profile: StaffProfile) -> tuple[str, str]:
    """A fresh badge secret. The old badge stops working. Returns (secret, QR image as data URL)."""
    secret = "RB-" + secrets.token_urlsafe(18)
    profile.badge_hash = _sha(secret)
    img = qrcode.make(secret)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return secret, "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _check_pin(db: Session, profile: StaffProfile, pin: str, now: dt.datetime) -> None:
    if profile.pin_locked_until and profile.pin_locked_until > now:
        raise PunchError("too many wrong tries, ask the office or try again in a few minutes", 429)
    if not profile.pin_hash or not verify_password(pin, profile.pin_hash):
        profile.pin_failed = (profile.pin_failed or 0) + 1
        limit = int(get_setting(db, "pin_max_failures"))
        if profile.pin_failed >= limit:
            minutes = int(get_setting(db, "pin_lock_minutes"))
            profile.pin_locked_until = now + dt.timedelta(minutes=minutes)
            profile.pin_failed = 0
        db.commit()
        raise PunchError("wrong PIN", 401)
    profile.pin_failed, profile.pin_locked_until = 0, None


# ---------------------------------------------------------------- punching
def open_entry(db: Session, user_id: int) -> TimeEntry | None:
    return (
        db.query(TimeEntry)
        .filter(
            TimeEntry.user_id == user_id, TimeEntry.clock_out.is_(None), TimeEntry.voided.is_(False)
        )
        .order_by(TimeEntry.clock_in.desc())
        .first()
    )


def punch(
    db: Session, profile: StaffProfile, kiosk: KioskDevice, now: dt.datetime, *, pin: str | None = None, badge: bool = False,  # noqa: E501
) -> dict:  # fmt: skip
    if not profile.user.active or not profile.clock_required:
        raise PunchError("you do not clock in on this system", 403)
    if not badge:
        _check_pin(db, profile, pin or "", now)
    current = open_entry(db, profile.user_id)
    gap = dt.timedelta(seconds=int(get_setting(db, "min_punch_gap_seconds")))
    last = current.clock_in if current else _last_out(db, profile.user_id)
    if last and now - last < gap:
        raise PunchError("already recorded a moment ago", 409)
    if current:
        current.clock_out = now
        action = "out"
    else:
        db.add(TimeEntry(user_id=profile.user_id, clock_in=now, source="kiosk", kiosk_id=kiosk.id))
        action = "in"
    db.commit()
    today = local_date(db, now)
    worked = day_minutes(db, profile.user_id, today, now)
    return {"name": profile.user.name, "action": action, "at": now, "worked_today_minutes": worked}


def _last_out(db: Session, user_id: int) -> dt.datetime | None:
    e = (
        db.query(TimeEntry)
        .filter(
            TimeEntry.user_id == user_id,
            TimeEntry.clock_out.isnot(None),
            TimeEntry.voided.is_(False),
        )
        .order_by(TimeEntry.clock_out.desc())
        .first()
    )
    return e.clock_out if e else None


# ---------------------------------------------------------------- hours
def _round(when: dt.datetime, minutes: int) -> dt.datetime:
    if minutes <= 0:
        return when
    step = minutes * 60
    ts = round(when.timestamp() / step) * step
    return dt.datetime.fromtimestamp(ts, dt.UTC)


def entry_minutes(db: Session, e: TimeEntry, now: dt.datetime) -> float:
    n = int(get_setting(db, "punch_rounding_minutes"))
    end = e.clock_out or now
    return max(0.0, (_round(end, n) - _round(e.clock_in, n)).total_seconds() / 60)


def entries_between(
    db: Session, start: dt.date, end: dt.date, user_id: int | None = None
) -> list[TimeEntry]:
    """Entries whose clock-in falls on a local date from start to end inclusive."""
    zone = tz(db)
    lo = dt.datetime.combine(start, dt.time(0), tzinfo=zone).astimezone(dt.UTC)
    hi = dt.datetime.combine(end + dt.timedelta(days=1), dt.time(0), tzinfo=zone).astimezone(dt.UTC)
    q = db.query(TimeEntry).filter(
        TimeEntry.clock_in >= lo, TimeEntry.clock_in < hi, TimeEntry.voided.is_(False)
    )
    if user_id:
        q = q.filter(TimeEntry.user_id == user_id)
    return q.order_by(TimeEntry.clock_in).all()


def day_minutes(db: Session, user_id: int, day: dt.date, now: dt.datetime) -> float:
    return sum(entry_minutes(db, e, now) for e in entries_between(db, day, day, user_id))


@dataclass
class PersonHours:
    user_id: int
    name: str
    job_title: str
    rate_cents: int | None
    weeks: dict[dt.date, float] = field(default_factory=dict)  # Monday -> hours
    regular: float = 0.0
    overtime: float = 0.0
    open_entries: int = 0
    edited_entries: int = 0

    @property
    def total(self) -> float:
        return self.regular + self.overtime

    def gross_cents(self, multiplier: float) -> int | None:
        if self.rate_cents is None:
            return None
        return round(self.regular * self.rate_cents + self.overtime * self.rate_cents * multiplier)


def hours(
    db: Session, start: dt.date, end: dt.date, now: dt.datetime | None = None
) -> list[PersonHours]:
    now = now or utcnow()
    limit = float(get_setting(db, "overtime_after_hours"))
    people: dict[int, PersonHours] = {}
    profiles = db.query(StaffProfile).join(User).filter(User.active.is_(True), StaffProfile.clock_required.is_(True)).order_by(User.name)  # fmt: skip
    for p in profiles:
        people[p.user_id] = PersonHours(p.user_id, p.user.name, p.job_title, p.hourly_rate_cents)
    for e in entries_between(db, start, end):
        row = people.get(e.user_id)
        if row is None:
            continue
        wk = monday_of(local_date(db, e.clock_in))
        row.weeks[wk] = row.weeks.get(wk, 0.0) + entry_minutes(db, e, now) / 60
        row.open_entries += e.clock_out is None
        row.edited_entries += e.edited
    for row in people.values():
        for h in row.weeks.values():
            row.regular += min(h, limit)
            row.overtime += max(0.0, h - limit)
    return list(people.values())


def period_for(db: Session, day: dt.date) -> tuple[dt.date, dt.date]:
    length = int(get_setting(db, "payroll_period_days"))
    anchor = dt.date.fromisoformat(str(get_setting(db, "payroll_period_anchor")))
    n = (day - anchor).days // length
    start = anchor + dt.timedelta(days=n * length)
    return start, start + dt.timedelta(days=length - 1)


# ---------------------------------------------------------------- daily board against the schedule
def board(db: Session, day: dt.date, now: dt.datetime) -> list[dict]:
    zone = tz(db)
    grace = dt.timedelta(minutes=int(get_setting(db, "late_grace_minutes")))
    alert_after = dt.timedelta(hours=float(get_setting(db, "open_entry_alert_hours")))
    shifts: dict[int, list[Shift]] = {}
    for s in db.query(Shift).join(Schedule).filter(Schedule.status == "published", Shift.date == day, Shift.status == "scheduled"):  # fmt: skip
        shifts.setdefault(s.user_id, []).append(s)
    rows = []
    profiles = db.query(StaffProfile).join(User).filter(User.active.is_(True), StaffProfile.clock_required.is_(True)).order_by(User.name)  # fmt: skip
    for p in profiles:
        entries = entries_between(db, day, day, p.user_id)
        stale = open_entry(db, p.user_id)
        mine = shifts.get(p.user_id, [])
        first_start = None
        if mine:
            s0 = min(mine, key=lambda x: x.start_time)
            first_start = dt.datetime.combine(day, s0.start_time, tzinfo=zone).astimezone(dt.UTC)
        status = "not_scheduled" if not mine else "scheduled_later"
        if entries:
            status = "in" if any(e.clock_out is None for e in entries) else "done"
            if first_start and entries[0].clock_in > first_start + grace:
                status = f"{status}_late"
        elif first_start and now > first_start + grace:
            status = "no_punch"
        flags = []
        if stale and (now - stale.clock_in > alert_after or local_date(db, stale.clock_in) < day):
            flags.append("missing_clock_out")
        rows.append({
            "user_id": p.user_id, "name": p.user.name, "status": status, "flags": flags,
            "shift": f"{mine[0].start_time:%H:%M}-{mine[0].end_time:%H:%M}" if mine else None,
            "first_in": entries[0].clock_in if entries else None,
            "worked_minutes": round(sum(entry_minutes(db, e, now) for e in entries)),
            "has_pin": bool(p.pin_hash), "has_badge": bool(p.badge_hash),
        })  # fmt: skip
    return rows


def set_day_hours(
    db: Session, user_id: int, day: dt.date, hours_worked: float, now: dt.datetime
) -> tuple[list[TimeEntry], TimeEntry | None]:  # noqa: E501
    """Replace a person's punches for one local day with a single entry of the given length.

    The old entries are marked removed (never deleted). The new entry starts at the person's
    scheduled start that day, else at opening time. Returns (removed entries, new entry or None).
    """
    zone = tz(db)
    if day > local_date(db, now):
        raise PunchError("choose today or an earlier day", 422)
    if not 0 <= hours_worked <= 16:
        raise PunchError("hours must be between 0 and 16", 422)
    shift = (
        db.query(Shift).join(Schedule)
        .filter(Schedule.status == "published", Shift.user_id == user_id, Shift.date == day, Shift.status == "scheduled")
        .order_by(Shift.start_time).first()
    )  # fmt: skip
    start_t = (
        shift.start_time if shift else dt.time.fromisoformat(str(get_setting(db, "open_time")))
    )
    start = dt.datetime.combine(day, start_t, tzinfo=zone).astimezone(dt.UTC)
    end = start + dt.timedelta(hours=hours_worked)
    if end > now + dt.timedelta(minutes=5):
        raise PunchError("that would end in the future; use Correct on the entry instead", 422)
    removed = entries_between(db, day, day, user_id)
    for e in removed:
        e.voided = True
    new = None
    if hours_worked > 0:
        new = TimeEntry(user_id=user_id, clock_in=start, clock_out=end, source="manual")
        db.add(new)
    return removed, new
