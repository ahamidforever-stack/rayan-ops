"""Teacher phone app: what a floor staff member needs on opening the app (Phase 14)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Role, Schedule, Shift, User, utcnow
from ..services import extras
from ..services import timeclock as tc
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/staff-app", tags=["staff-app"])
FLOOR = require_roles(*Role.FLOOR)


@router.get("/today")
def today(db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    """My shifts today (published schedule only), room counts and the idle-lock setting.

    Room status carries counts only: no child or staff names.
    """
    now = utcnow()
    day = now.astimezone(tc.tz(db)).date()
    shifts = (
        db.query(Shift)
        .join(Schedule)
        .filter(
            Schedule.status == "published",
            Shift.date == day,
            Shift.user_id == user.id,
            Shift.status == "scheduled",
        )
        .order_by(Shift.start_time)
        .all()
    )
    mine = [
        {
            "shift_id": s.id,
            "start": s.start_time.strftime("%H:%M"),
            "end": s.end_time.strftime("%H:%M"),
            "room_id": s.room_id,
            "room": s.room.name if s.room else None,
        }
        for s in shifts
    ]
    ratio = extras.live_ratio(db, now)
    return {
        "day": day,
        "my_shifts": mine,
        "my_rooms": sorted({m["room"] for m in mine if m["room"]}),
        "ratio": ratio,
        "idle_lock_minutes": int(get_setting(db, "staff_idle_lock_minutes")),
    }
