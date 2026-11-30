"""Private calendar link for managers. The link itself is the password: keep it secret."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import Role, User, utcnow
from ..services import audit, calendar_feed
from ..services import leads as lead_service
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["calendar"])
public = APIRouter(tags=["calendar-public"])
MANAGERS = require_roles(*Role.MANAGERS)


def _link(db: Session, user: User) -> dict:
    url = f"{get_setting(db, 'public_base_url')}/calendar/{user.calendar_token}.ics" if user.calendar_token else None  # fmt: skip
    return {"url": url}


@router.get("/me/calendar-link")
def get_link(db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    return _link(db, user)


@router.post("/me/calendar-link")
def make_or_rotate(db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    """Creates the link, or replaces it (the old link stops working at once)."""
    user.calendar_token = calendar_feed.new_token()
    audit.log(db, user, "rotate", "calendar_link", user.id)
    db.commit()
    return _link(db, user)


@router.delete("/me/calendar-link")
def turn_off(db: Session = Depends(get_db), user: User = Depends(MANAGERS)) -> dict:
    user.calendar_token = None
    audit.log(db, user, "disable", "calendar_link", user.id)
    db.commit()
    return _link(db, user)


@public.get("/calendar/{token}.ics")
def feed(token: str, db: Session = Depends(get_db)) -> Response:
    user = db.query(User).filter_by(calendar_token=token).one_or_none()
    if user is None or not user.active or user.role not in Role.MANAGERS:
        raise HTTPException(404, "not found")
    now = utcnow()
    today = now.astimezone(lead_service.tz(db)).date()
    _ = dt
    return Response(calendar_feed.build(db, user, today, now), media_type="text/calendar", headers={"Cache-Control": "private, max-age=300"})  # fmt: skip
