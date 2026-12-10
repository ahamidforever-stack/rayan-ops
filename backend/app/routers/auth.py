import pyotp
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import any_user, partial_user
from ..models import Role, User, utcnow
from ..security import hash_password, make_session, read_session, throttle, verify_password
from ..services import audit, mobile_auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str
    totp_code: str | None = None


def _user_out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name, "role": u.role, "language": u.language,
        "must_change_password": u.must_change_password,
    }  # fmt: skip


def _set_cookies(response: Response, user_id: int, mfa: bool) -> None:
    token, csrf = make_session(user_id, mfa)
    secure = get_config().is_production
    hours = get_config().session_hours * 3600
    response.set_cookie(
        "session", token, httponly=True, secure=secure, samesite="lax", max_age=hours
    )
    response.set_cookie(
        "csrf_token", csrf, httponly=False, secure=secure, samesite="lax", max_age=hours
    )


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"{body.email.lower()}|{request.client.host if request.client else '-'}"
    if throttle.blocked(key):
        raise HTTPException(429, "too many failed attempts, try again in 15 minutes")
    user = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    if not user or not user.active or not verify_password(body.password, user.password_hash):
        throttle.record_failure(key)
        raise HTTPException(401, "wrong email or password")

    needs_setup = False
    if user.totp_enabled:
        if not body.totp_code or not user.totp_secret:
            raise HTTPException(401, "totp_required")
        if not pyotp.TOTP(user.totp_secret).verify(body.totp_code, valid_window=1):
            throttle.record_failure(key)
            raise HTTPException(401, "wrong two-step code")
        mfa = True
    elif user.role in Role.MFA_REQUIRED:
        mfa, needs_setup = False, True
    else:
        mfa = True
    throttle.reset(key)
    _set_cookies(response, user.id, mfa)
    audit.log(db, user, "login", "user", user.id)
    db.commit()
    return {"user": _user_out(user), "needs_totp_setup": needs_setup}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("session")
    response.delete_cookie("csrf_token")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(any_user)):
    return _user_out(user)


@router.post("/totp/setup")
def totp_setup(request: Request, db: Session = Depends(get_db), user: User = Depends(partial_user)):
    data = read_session(request.cookies.get("session")) or {}
    if user.totp_enabled and not data.get("mfa"):
        raise HTTPException(403, "already enabled")
    secret = pyotp.random_base32()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Rayan Academy")
    return {"secret": secret, "otpauth_uri": uri}


class TotpConfirm(BaseModel):
    code: str


@router.post("/totp/confirm")
def totp_confirm(
    body: TotpConfirm,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(partial_user),
):
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(body.code, valid_window=1):
        raise HTTPException(400, "wrong code")
    user.totp_enabled = True
    audit.log(db, user, "totp_enabled", "user", user.id)
    db.commit()
    _set_cookies(response, user.id, True)
    return {"ok": True}


@router.get("/status")
def status(_: User = Depends(any_user)):
    return {"ok": True}


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12)


@router.post("/password")
def change_password(
    body: PasswordIn,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(any_user),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "current password is wrong")
    if body.new_password == body.current_password:
        raise HTTPException(422, "choose a different password")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.sessions_valid_after = utcnow()  # signs out every other device
    mobile_auth.revoke_all(db, user.id, except_id=getattr(request.state, "mobile_session_id", None))
    audit.log(db, user, "password_change", "user", user.id)
    db.commit()
    _set_cookies(response, user.id, True)  # this device stays signed in
    return {"ok": True}


class SetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=12)


@router.post("/set-password")
def set_password(body: SetPasswordIn, response: Response, db: Session = Depends(get_db)):
    """Parent portal invitation: the one-time link from the office sets the first password."""
    from ..services import families

    try:
        user = families.redeem_invite(db, body.token, body.new_password)
    except families.FamilyError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "portal_password_set", "user", user.id)
    db.commit()
    _set_cookies(response, user.id, True)
    return {"user": _user_out(user)}
