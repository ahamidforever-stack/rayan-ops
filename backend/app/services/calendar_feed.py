"""Private, read-only calendar feed for managers (Google Calendar can subscribe to it).

Only what the person already sees in the app. No child names; parents by name only.
"""

import datetime as dt
import secrets

from sqlalchemy.orm import Session

from ..models import LeadTask, RateSheet, Schedule, Shift, StaffProfile, Tour, User
from . import training
from .daily import _utc
from .settings_service import get_setting

PREFIX = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Rayan Academy//Director feed//EN\r\nX-WR-CALNAME:Rayan Academy\r\nREFRESH-INTERVAL;VALUE=DURATION:PT1H\r\n"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _all_day(uid: str, day: dt.date, summary: str) -> list[str]:
    return [
        "BEGIN:VEVENT", f"UID:{uid}@rayan-ops", f"DTSTAMP:{dt.datetime.now(dt.UTC):%Y%m%dT%H%M%SZ}",
        f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}",
        f"SUMMARY:{_esc(summary)}", "END:VEVENT",
    ]  # fmt: skip


def build(db: Session, user: User, today: dt.date, now: dt.datetime) -> bytes:
    lines: list[str] = []
    stamp = f"{now:%Y%m%dT%H%M%SZ}"
    for t in db.query(Tour).filter(Tour.outcome == "scheduled", Tour.scheduled_at >= now - dt.timedelta(days=1)):  # fmt: skip
        end = t.scheduled_at + dt.timedelta(hours=1)
        lines += [
            "BEGIN:VEVENT", f"UID:tour-{t.id}@rayan-ops", f"DTSTAMP:{stamp}",
            f"DTSTART:{t.scheduled_at:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}",
            f"SUMMARY:{_esc('Tour: ' + t.lead.parent_name)}", "END:VEVENT",
        ]  # fmt: skip
    for task in db.query(LeadTask).filter(LeadTask.done.is_(False), LeadTask.due_date.isnot(None)):
        if task.due_date:
            lines += _all_day(f"task-{task.id}", task.due_date, f"Task: {task.title}")
    for sheet in db.query(RateSheet).filter(RateSheet.end_date >= today):
        lines += _all_day(f"rates-{sheet.id}", sheet.end_date, f"Rate sheet ends: {sheet.name}")
    horizon = today + dt.timedelta(days=60)
    for prof in db.query(StaffProfile).join(User).filter(User.active.is_(True)):
        for item in training.person_items(db, prof, today):
            if item.expires_on and item.expires_on <= horizon:
                lines += _all_day(f"train-{prof.user_id}-{item.type_id}", max(item.expires_on, today), f"{item.type_name} expires: {prof.user.name}")  # fmt: skip
    mine = db.query(Shift).join(Schedule).filter(Schedule.status == "published", Shift.user_id == user.id, Shift.status == "scheduled", Shift.date >= today - dt.timedelta(days=7))  # fmt: skip
    for s in mine:
        lines += [
            "BEGIN:VEVENT", f"UID:shift-{s.id}@rayan-ops", f"DTSTAMP:{stamp}",
            f"DTSTART:{_utc(db, s.date, s.start_time)}", f"DTEND:{_utc(db, s.date, s.end_time)}",
            "SUMMARY:My shift", "END:VEVENT",
        ]  # fmt: skip
    _ = get_setting
    return (PREFIX + "\r\n".join(lines) + ("\r\n" if lines else "") + "END:VCALENDAR\r\n").encode()
