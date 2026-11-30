import datetime as dt
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from .settings_service import get_setting


def _parse(hhmm: str) -> dt.time:
    h, m = hhmm.split(":")
    return dt.time(int(h), int(m))


def next_allowed(db: Session, now: dt.datetime, urgent: bool = False) -> dt.datetime:
    """Earliest UTC time a message may go out.

    Allowed window: Monday to Friday, between quiet_hours_end and quiet_hours_start
    (local). Urgent messages skip the window when the setting allows it.
    """
    if urgent and get_setting(db, "urgent_bypasses_quiet_hours"):
        return now
    tz = ZoneInfo(get_setting(db, "timezone"))
    start = _parse(get_setting(db, "quiet_hours_end"))  # window opens
    end = _parse(get_setting(db, "quiet_hours_start"))  # window closes
    local = now.astimezone(tz)

    def at_open(day: dt.date) -> dt.datetime:
        return dt.datetime.combine(day, start, tzinfo=tz)

    day = local.date()
    if local.weekday() < 5 and start <= local.time() < end:
        return now
    if local.weekday() < 5 and local.time() < start:
        return at_open(day).astimezone(dt.UTC)
    day += dt.timedelta(days=1)
    while day.weekday() >= 5:
        day += dt.timedelta(days=1)
    return at_open(day).astimezone(dt.UTC)
