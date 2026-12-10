import datetime as dt
import hmac
from collections.abc import Callable

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models import Role, User, utcnow
from .security import read_session
from .services import mobile_auth

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
PASSWORD_CHANGE_OK = {"/api/auth/me", "/api/auth/password", "/api/auth/logout"}


def _bearer(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    return h[7:].strip() if h[:7].lower() == "bearer " else None


def _user_from_cookie(request: Request, db: Session) -> tuple[User, dict]:
    token = _bearer(request)
    if token is not None:  # store app: tokens only, cookies are ignored
        try:
            m_user, sess = mobile_auth.user_from_access(db, token, utcnow())
        except mobile_auth.MobileAuthError as e:
            raise HTTPException(401, "not signed in") from e
        request.state.mobile_session_id = sess.id
        return m_user, {"mfa": True, "uid": m_user.id, "bearer": True}
    data = read_session(request.cookies.get("session"))
    if not data:
        raise HTTPException(401, "not signed in")
    user = db.get(User, data["uid"])
    if not user or not user.active:
        raise HTTPException(401, "not signed in")
    if user.sessions_valid_after is not None:
        issued = dt.datetime.fromtimestamp(float(data.get("iat", 0)), dt.UTC)
        if issued < user.sessions_valid_after:
            raise HTTPException(401, "not signed in")  # password changed since this sign-in
    return user, data


def csrf_protect(request: Request) -> None:
    """Double-submit token: unsafe requests from a signed-in browser must echo the CSRF cookie."""
    if request.method in SAFE_METHODS or _bearer(request) is not None:
        return  # a token in a header cannot be sent by another website
    data = read_session(request.cookies.get("session"))
    if not data:
        return  # no session, nothing to forge (login itself lands here)
    header = request.headers.get("x-csrf-token", "")
    if not hmac.compare_digest(header, data["csrf"]):
        raise HTTPException(403, "missing or wrong CSRF token")


def partial_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Signed in with a password, two-step sign-in may still be pending."""
    return _user_from_cookie(request, db)[0]


def any_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Any signed-in account, staff or parent. Only sign-in, password and /api/parent routes use this."""
    user, data = _user_from_cookie(request, db)
    if not data.get("mfa"):
        raise HTTPException(403, "two-step sign-in setup required")
    if user.must_change_password and request.url.path not in PASSWORD_CHANGE_OK:
        raise HTTPException(403, "password_change_required")
    return user


def current_user(user: User = Depends(any_user)) -> User:
    """Staff only. Parent accounts are refused here, so no staff route can ever show them data."""
    if user.role == Role.PARENT:
        raise HTTPException(403, "your role cannot do this")
    return user


def parent_user(user: User = Depends(any_user)) -> User:
    if user.role != Role.PARENT:
        raise HTTPException(403, "this is for parent accounts")
    return user


def require_roles(*roles: str) -> Callable[..., User]:
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "your role cannot do this")
        return user

    return dep
