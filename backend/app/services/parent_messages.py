"""Two-way messages between a family and the teachers. One thread per child."""

import datetime as dt

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Child, ParentMessage, User
from . import families, notifications
from .settings_service import get_setting


class MessageError(Exception):
    """A problem the person can fix; the message is safe to show."""


def thread(db: Session, child_id: int, limit: int = 100) -> list[ParentMessage]:
    rows = (
        db.query(ParentMessage)
        .filter(ParentMessage.child_id == child_id)
        .order_by(ParentMessage.id.desc())
        .limit(limit)
        .all()
    )
    return list(reversed(rows))


def send(
    db: Session, child: Child, user: User, now: dt.datetime, body: str, *, from_parent: bool
) -> ParentMessage:
    body = body.strip()
    if not body:
        raise MessageError("write a message first")
    if from_parent:
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        sent = (
            db.query(func.count(ParentMessage.id))
            .filter(
                ParentMessage.sender_user_id == user.id, ParentMessage.created_at >= today_start
            )
            .scalar()
        )
        if sent >= int(get_setting(db, "parent_message_max_per_day") or 20):
            raise MessageError("you have sent many messages today; please call the front desk")
    m = ParentMessage(child_id=child.id, sender_user_id=user.id, from_parent=from_parent, body=body, created_at=now)  # fmt: skip
    db.add(m)
    db.flush()
    if not from_parent:
        for g in families.guardians_of(db, child):
            if not g.email:
                continue
            try:  # one email per child per hour, never the message text
                notifications.enqueue(
                    db, template_key="parent_new_message", language=g.language,
                    recipient_email=g.email, recipient_name=g.name,
                    context={"parent_name": g.name, "child_name": child.name,
                             "director_name": str(get_setting(db, "director_display_name"))},
                    now=now, idempotency_key=f"msg-{child.id}-{g.id}-{now:%Y%m%d%H}",
                    related_type="parent_message", related_id=str(m.id),
                )  # fmt: skip
            except notifications.NotificationError:
                continue
    return m


def mark_read(db: Session, child_id: int, now: dt.datetime, *, reader_is_parent: bool) -> int:
    """Mark the other side's messages as read."""
    q = db.query(ParentMessage).filter(
        ParentMessage.child_id == child_id,
        ParentMessage.read_at.is_(None),
        ParentMessage.from_parent.is_(not reader_is_parent),
    )
    n = 0
    for m in q:
        m.read_at = now
        n += 1
    return n


def unread_for_parent(db: Session, child_id: int) -> int:
    return (
        db.query(func.count(ParentMessage.id))
        .filter(
            ParentMessage.child_id == child_id,
            ParentMessage.from_parent.is_(False),
            ParentMessage.read_at.is_(None),
        )  # fmt: skip
        .scalar()
    )


def inbox(db: Session) -> list[dict]:
    """Children with messages from parents that no staff member has read."""
    rows = (
        db.query(ParentMessage.child_id, func.count(ParentMessage.id), func.max(ParentMessage.created_at))
        .filter(ParentMessage.from_parent.is_(True), ParentMessage.read_at.is_(None))
        .group_by(ParentMessage.child_id)
        .all()
    )  # fmt: skip
    out = []
    for cid, n, last in rows:
        c = db.get(Child, cid)
        if c and c.active:
            out.append({"child_id": cid, "child": c.name, "unread": n, "last_at": last})
    return sorted(out, key=lambda r: r["last_at"])


def msg_dict(db: Session, m: ParentMessage) -> dict:
    u = db.get(User, m.sender_user_id)
    return {"id": m.id, "from_parent": m.from_parent, "sender": u.name if u else "", "body": m.body, "created_at": m.created_at, "read": m.read_at is not None}  # fmt: skip
