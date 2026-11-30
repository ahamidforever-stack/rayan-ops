"""Phase 5 extras: live ratio, CCA board, substitute call-out board, waitlist offers, calendar sync."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import require_roles
from ..models import Role, User, utcnow
from ..services import calendar_sync, extras
from ..services import timeclock as tc

router = APIRouter(prefix="/api/extras", tags=["extras"])
MANAGERS = require_roles(*Role.MANAGERS)


@router.get("/live-ratio")
def live_ratio(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return extras.live_ratio(db, utcnow())


@router.get("/cca")
def cca(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return extras.cca_board(db, utcnow())


@router.get("/callouts")
def callouts(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    today = utcnow().astimezone(tc.tz(db)).date()
    return extras.callout_board(db, today)


@router.post("/waitlist-offers/run")
def run_offers(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    now = utcnow()
    return {
        "offered_lead_ids": extras.auto_waitlist_offers(db, now.astimezone(tc.tz(db)).date(), now)
    }


@router.post("/calendar/sync")
def calendar_sync_now(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    provider = calendar_sync.get_provider(get_config(), db)
    if provider is None:
        raise HTTPException(409, "the Rayan Ops Google calendar is not connected")
    return calendar_sync.sync(db, provider)
