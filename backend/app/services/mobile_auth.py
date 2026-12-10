"""Sign-in for the store app (parents only).

Two tokens: a short-lived access token (signed, carries the session id, checked against the
database on every call so a sign-out takes effect at once) and a long-lived refresh token (random,
stored only as a hash, replaced on every use). If an old refresh token is shown again, someone
copied it: the whole phone session is closed. Staff accounts can never get these tokens."""

import datetime as dt
import hashlib
import secrets

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import DeviceToken, MobileSession, Role, User
from . import audit
from .settings_service import get_setting


class MobileAuthError(Exception):
    pass


def _ser() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_config().secret_key, salt="mobile-access")


def close(db: Session, s: MobileSession, reason: str) -> None:
    """Sign a phone out and forget its notification token."""
    s.revoked, s.revoked_reason = True, reason
    db.query(DeviceToken).filter_by(mobile_session_id=s.id).delete()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _access_minutes(db: Session) -> int:
    return max(1, int(get_setting(db, "mobile_access_minutes") or 15))


def _issue(db: Session, s: MobileSession, user: User, now: dt.datetime) -> dict:
    refresh = secrets.token_urlsafe(48)
    s.prev_refresh_hash, s.refresh_hash = (s.refresh_hash if s.id else None), _hash(refresh)
    s.last_used_at = now
    s.expires_at = now + dt.timedelta(days=int(get_setting(db, "mobile_refresh_days") or 60))
    db.flush()
    access = _ser().dumps({"uid": user.id, "sid": s.id})
    return {
        "access_token": access, "refresh_token": refresh, "token_type": "Bearer",
        "expires_in": _access_minutes(db) * 60, "session_id": s.id,
    }  # fmt: skip


def login(db: Session, user: User, device_name: str, now: dt.datetime) -> dict:
    if user.role != Role.PARENT:
        raise MobileAuthError("the app is for parent accounts")
    limit = int(get_setting(db, "mobile_max_devices") or 5)
    live = db.query(MobileSession).filter_by(user_id=user.id, revoked=False).order_by(MobileSession.last_used_at).all()  # fmt: skip
    for old in live[: max(0, len(live) - limit + 1)]:
        close(db, old, "too_many_devices")
    s = MobileSession(user_id=user.id, refresh_hash=secrets.token_hex(32), device_name=(device_name or "phone").strip()[:80] or "phone", created_at=now, last_used_at=now, expires_at=now)  # fmt: skip
    db.add(s)
    db.flush()
    return _issue(db, s, user, now)


def refresh(db: Session, token: str, now: dt.datetime) -> dict:
    h = _hash(token or "")
    s = db.query(MobileSession).filter_by(refresh_hash=h).one_or_none()
    if s is None:
        reused = db.query(MobileSession).filter_by(prev_refresh_hash=h).one_or_none()
        if reused is not None and not reused.revoked:
            close(db, reused, "token_reuse")
            audit.log(
                db, db.get(User, reused.user_id), "mobile_token_reuse", "mobile_session", reused.id
            )
            db.commit()
        raise MobileAuthError("sign in again")
    user = db.get(User, s.user_id)
    if (
        s.revoked
        or s.expires_at < now
        or user is None
        or not user.active
        or user.role != Role.PARENT
    ):
        raise MobileAuthError("sign in again")
    return _issue(db, s, user, now)


def revoke_token(db: Session, token: str) -> None:
    s = db.query(MobileSession).filter_by(refresh_hash=_hash(token or "")).one_or_none()
    if s is not None and not s.revoked:
        close(db, s, "signed_out")


def revoke_all(db: Session, user_id: int, *, except_id: int | None = None, reason: str = "password_changed") -> None:  # fmt: skip
    for s in db.query(MobileSession).filter_by(user_id=user_id, revoked=False):
        if s.id != except_id:
            close(db, s, reason)


def user_from_access(db: Session, token: str, now: dt.datetime) -> tuple[User, MobileSession]:
    try:
        data = _ser().loads(token, max_age=_access_minutes(db) * 60)
    except (BadSignature, SignatureExpired) as e:
        raise MobileAuthError("token expired") from e
    s = db.get(MobileSession, data.get("sid", 0))
    user = db.get(User, data.get("uid", 0))
    if s is None or user is None or s.user_id != user.id or s.revoked or s.expires_at < now:
        raise MobileAuthError("signed out")
    if not user.active or user.role != Role.PARENT:
        raise MobileAuthError("signed out")
    return user, s
