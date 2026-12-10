"""Sign-in for the store app. Parents only. See services/mobile_auth.py for the token rules."""

import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import parent_user
from ..models import MobileSession, Role, User, utcnow
from ..security import throttle, verify_password
from ..services import audit, mobile_auth
from .auth import _user_out

router = APIRouter(prefix="/api/mobile", tags=["mobile"])


class MobileLoginIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    password: str
    device_name: str = Field(default="phone", max_length=80)
    totp_code: str | None = None


class TokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(max_length=200)


@router.post("/login")
def login(body: MobileLoginIn, request: Request, db: Session = Depends(get_db)) -> dict:
    key = f"m|{body.email.lower()}|{request.client.host if request.client else '-'}"
    if throttle.blocked(key):
        raise HTTPException(429, "too many failed attempts, try again in 15 minutes")
    user = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    # Same answer for a wrong password and for a staff account: the app never confirms staff logins.
    if not user or not user.active or user.role != Role.PARENT or not verify_password(body.password, user.password_hash):  # fmt: skip
        throttle.record_failure(key)
        raise HTTPException(401, "wrong email or password")
    if user.totp_enabled:
        if not body.totp_code or not user.totp_secret:
            raise HTTPException(401, "totp_required")
        if not pyotp.TOTP(user.totp_secret).verify(body.totp_code, valid_window=1):
            throttle.record_failure(key)
            raise HTTPException(401, "wrong two-step code")
    throttle.reset(key)
    tokens = mobile_auth.login(db, user, body.device_name, utcnow())
    audit.log(db, user, "mobile_login", "mobile_session", tokens["session_id"])
    db.commit()
    return {"user": _user_out(user), **tokens}


@router.post("/refresh")
def refresh(body: TokenIn, request: Request, db: Session = Depends(get_db)) -> dict:
    key = f"mr|{request.client.host if request.client else '-'}"
    if throttle.blocked(key):
        raise HTTPException(429, "too many attempts, try again later")
    try:
        tokens = mobile_auth.refresh(db, body.refresh_token, utcnow())
    except mobile_auth.MobileAuthError as e:
        throttle.record_failure(key)
        raise HTTPException(401, str(e)) from e
    db.commit()
    return tokens


@router.post("/logout")
def logout(body: TokenIn, db: Session = Depends(get_db)) -> dict:
    mobile_auth.revoke_token(db, body.refresh_token)
    db.commit()
    return {"ok": True}


@router.get("/devices")
def devices(
    request: Request, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    rows = db.query(MobileSession).filter_by(user_id=user.id, revoked=False).order_by(MobileSession.last_used_at.desc())  # fmt: skip
    me = getattr(request.state, "mobile_session_id", None)
    return [{"id": s.id, "device_name": s.device_name, "last_used_at": s.last_used_at, "this_device": s.id == me} for s in rows]  # fmt: skip


@router.delete("/devices/{sid}")
def sign_out_device(
    sid: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    s = db.get(MobileSession, sid)
    if s is None or s.user_id != user.id:
        raise HTTPException(404, "device not found")
    s.revoked, s.revoked_reason = True, "signed_out_by_user"
    audit.log(db, user, "mobile_sign_out_device", "mobile_session", s.id)
    db.commit()
    return {"ok": True}
