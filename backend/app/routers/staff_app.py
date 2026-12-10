"""Teacher phone app: what a floor staff member needs on opening the app (Phase 14)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import require_roles
from ..models import Role, Schedule, Shift, User, utcnow
from ..services import audit, extras
from ..services import push as push_svc
from ..services import timeclock as tc
from ..services.settings_service import get_setting
from .parent import EndpointIn, PrefsIn, SubIn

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


# ---------------------------------------------------------------- staff notifications
def _push(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except push_svc.PushError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/push")
def push_state(db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    cfg = get_config()
    return {
        "available": cfg.push_provider != "off" and bool(get_setting(db, "staff_push_enabled")),
        "public_key": cfg.vapid_public_key if cfg.push_provider == "webpush" else "",
        "devices": push_svc.device_count(db, user.id),
        "prefs": push_svc.prefs_for(db, user.id, staff=True),
        "kinds": {k: push_svc.KINDS[k][0] for k in push_svc.STAFF_PREF_KINDS},
        "locked": [],
        "test_mode": bool(get_setting(db, "test_mode")),
    }


@router.post("/push/subscribe", status_code=201)
def push_subscribe(body: SubIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:  # fmt: skip
    _push(push_svc.subscribe, db, user.id, body.endpoint, body.p256dh, body.auth)
    audit.log(db, user, "create", "push_subscription", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


@router.post("/push/unsubscribe")
def push_unsubscribe(body: EndpointIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:  # fmt: skip
    push_svc.unsubscribe(db, user.id, body.endpoint)
    audit.log(db, user, "delete", "push_subscription", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


@router.put("/push/preferences")
def push_preferences(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:  # fmt: skip
    prefs = _push(push_svc.set_prefs, db, user.id, body.prefs, True)
    db.commit()
    return {"prefs": prefs}


@router.post("/push/test")
def push_test(db: Session = Depends(get_db), user: User = Depends(FLOOR)) -> dict:
    if not get_setting(db, "staff_push_enabled"):
        raise HTTPException(409, "notifications are not turned on yet; please ask the director")
    now = utcnow()
    m = push_svc.notify_user(db, user.id, "staff_test", now, f"stest-{now:%Y%m%d%H%M%S%f}", urgent=True)  # fmt: skip
    db.commit()
    if m is None:
        raise HTTPException(409, "turn on notifications on this phone first")
    return {"status": m.status, "note": "Test mode is on, so nothing real is sent." if m.status == "held" else "It should arrive within a minute."}  # fmt: skip
