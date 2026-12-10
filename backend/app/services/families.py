"""Guardians, authorized pickup people and the parent portal account (invite, link, isolation)."""

import datetime as dt

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import AuthorizedPickup, Child, ChildGuardian, Guardian, Role, User, utcnow
from ..security import hash_password
from . import mobile_auth
from . import timeclock as tc
from .settings_service import get_setting

SALT = "portal-invite"


class FamilyError(Exception):
    """A problem the person can fix; the message is safe to show."""


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_config().secret_key, salt=SALT)


def _fingerprint(user: User) -> str:
    return user.password_hash[-16:]


def make_invite(db: Session, user: User) -> str:
    """One-time token. It stops working once the password changes (the fingerprint changes)."""
    return _serializer().dumps({"uid": user.id, "fp": _fingerprint(user)})


def redeem_invite(db: Session, token: str, new_password: str) -> User:
    days = int(get_setting(db, "portal_invite_days"))
    try:
        data = _serializer().loads(token, max_age=days * 86400)
    except SignatureExpired as e:
        raise FamilyError("this link has expired; ask the office for a new one") from e
    except BadSignature as e:
        raise FamilyError("this link is not valid") from e
    user = db.get(User, data["uid"])
    if not user or not user.active or user.role != Role.PARENT:
        raise FamilyError("this link is not valid")
    if data["fp"] != _fingerprint(user):
        raise FamilyError("this link was already used; ask the office for a new one")
    user.password_hash = hash_password(new_password)
    user.must_change_password = False
    user.sessions_valid_after = utcnow() - dt.timedelta(seconds=1)
    mobile_auth.revoke_all(db, user.id, reason="password_reset")
    return user


def create_portal_account(db: Session, guardian: Guardian) -> User:
    if not guardian.email:
        raise FamilyError("add an email address first; it is the parent's sign-in name")
    email = guardian.email.lower()
    if guardian.user_id:
        user = db.get(User, guardian.user_id)
        if user is not None:
            return user
    if db.query(User).filter(User.email == email).first():
        raise FamilyError("that email already belongs to another account")
    import secrets

    user = User(
        email=email, name=guardian.name, role=Role.PARENT, language=guardian.language,
        password_hash=hash_password(secrets.token_urlsafe(32)),  # unknown until the invite is used
    )  # fmt: skip
    db.add(user)
    db.flush()
    guardian.user_id = user.id
    return user


def guardian_for(db: Session, user: User) -> Guardian | None:
    return db.query(Guardian).filter_by(user_id=user.id, active=True).one_or_none()


def guardians_of(db: Session, child: Child) -> list[Guardian]:
    """Active guardians linked to a child (for notices)."""
    return list(
        db.query(Guardian)
        .join(ChildGuardian, ChildGuardian.guardian_id == Guardian.id)
        .filter(
            ChildGuardian.child_id == child.id,
            ChildGuardian.active.is_(True),
            Guardian.active.is_(True),
        )
        .order_by(Guardian.id)
    )


def children_of(db: Session, guardian: Guardian) -> list[Child]:
    """The only children a parent may ever see."""
    return list(
        db.query(Child)
        .join(ChildGuardian, ChildGuardian.child_id == Child.id)
        .filter(
            ChildGuardian.guardian_id == guardian.id,
            ChildGuardian.active.is_(True),
            Child.active.is_(True),
        )
        .order_by(Child.name)
    )


def link(db: Session, child: Child, guardian: Guardian, relationship: str, is_primary: bool, can_pickup: bool) -> ChildGuardian:  # fmt: skip
    row = (
        db.query(ChildGuardian).filter_by(child_id=child.id, guardian_id=guardian.id).one_or_none()
    )
    if row is None:
        row = ChildGuardian(child_id=child.id, guardian_id=guardian.id)
        db.add(row)
    row.relationship_label = relationship
    row.is_primary = is_primary
    row.can_pickup = can_pickup
    row.active = True
    return row


def pickup_options(db: Session, child_id: int) -> list[dict]:
    """Everyone who may collect this child, for the board's pickup list."""
    out = []
    rows = (
        db.query(ChildGuardian, Guardian)
        .join(Guardian, Guardian.id == ChildGuardian.guardian_id)
        .filter(ChildGuardian.child_id == child_id, ChildGuardian.active.is_(True), ChildGuardian.can_pickup.is_(True), Guardian.active.is_(True))
        .order_by(Guardian.name)
    )  # fmt: skip
    for cg, g in rows:
        out.append(
            {"kind": "guardian", "id": g.id, "name": g.name, "relationship": cg.relationship_label}
        )
    today = tc.local_date(db, utcnow())
    for a in (
        db.query(AuthorizedPickup)
        .filter_by(child_id=child_id, active=True)
        .order_by(AuthorizedPickup.name)
    ):
        if a.valid_on is not None and a.valid_on != today:
            continue  # a one-time person only counts on their day
        out.append(
            {"kind": "authorized", "id": a.id, "name": a.name, "relationship": a.relationship_label}
        )
    return out
