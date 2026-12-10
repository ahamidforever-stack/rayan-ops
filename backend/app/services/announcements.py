"""Announcements for every family or one room, with optional photos.

Rules: a photo may only be posted when the teacher says which children are shown and every one of
them has photo consent. If a family later withdraws consent, the photos are hidden from families
at once. Photos are re-encoded (no location data) by the same code used for daily updates."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import Announcement, AnnouncementPhoto, Child, Guardian, Room, User, utcnow
from . import families, photos, push
from . import requirements as req
from . import timeclock as tc
from .settings_service import get_setting


class AnnouncementError(Exception):
    """A problem the person can fix; the message is safe to show."""


def create(
    db: Session,
    user: User,
    title: str,
    body: str,
    room_id: int | None,
    featured_child_ids: list[int],
    raws: list[bytes],
    urgent: bool = False,
) -> Announcement:
    title, body = (title or "").strip(), (body or "").strip()
    if not title:
        raise AnnouncementError("give the announcement a title")
    if not body:
        raise AnnouncementError("write the announcement")
    if room_id is not None and db.get(Room, room_id) is None:
        raise AnnouncementError("room not found")
    limit = int(get_setting(db, "announcement_photos_max") or 6)
    if len(raws) > limit:
        raise AnnouncementError(f"{limit} photos is the most for one announcement")
    ids: list[int] = []
    if raws:
        if not featured_child_ids:
            raise AnnouncementError("choose the children shown in the photos")
        ids = sorted(set(featured_child_ids))
        kids = {c.id: c for c in db.query(Child).filter(Child.id.in_(ids)).all()}
        if len(kids) != len(ids) or any(not c.active for c in kids.values()):
            raise AnnouncementError("child not found")
        missing = sorted(c.name for c in kids.values() if not c.photo_consent)
        if missing:
            raise AnnouncementError("no photo consent on file for: " + ", ".join(missing))
    cleaned = []
    for raw in raws:
        try:
            cleaned.append(photos.clean(raw))
        except photos.PhotoError as e:
            raise AnnouncementError(str(e)) from e
    a = Announcement(title=title, body=body, room_id=room_id, featured_child_ids=ids, created_by_id=user.id, urgent=urgent)  # fmt: skip
    db.add(a)
    db.flush()
    for data, w, h in cleaned:
        db.add(AnnouncementPhoto(announcement_id=a.id, data=data, width=w, height=h))
    db.flush()
    push.notify_guardians(db, audience_guardians(db, a), "closure" if urgent else "announcement", utcnow(), f"ann-{a.id}", urgent=urgent)  # fmt: skip
    return a


def audience_guardians(db: Session, a: Announcement) -> list[Guardian]:
    """Everyone for a notice to all families; otherwise the families of children placed in that room."""
    q = db.query(Guardian).filter(Guardian.active.is_(True), Guardian.user_id.is_not(None))
    if a.room_id is None:
        return list(q.order_by(Guardian.id))
    today = tc.local_date(db, utcnow())
    rooms, cfg = req.ordered_rooms(db), req.settings_cfg(db)
    out: dict[int, Guardian] = {}
    for g in q.order_by(Guardian.id):
        for c in families.children_of(db, g):
            p = req.placement(rooms, c, today, cfg)
            if p and p.room_id == a.room_id:
                out[g.id] = g
    return list(out.values())


def photo_ids(db: Session, a: Announcement) -> list[int]:
    return [p.id for p in db.query(AnnouncementPhoto).filter_by(announcement_id=a.id).order_by(AnnouncementPhoto.id)]  # fmt: skip


def consent_ok(db: Session, a: Announcement) -> bool:
    """False once any child shown no longer has photo consent."""
    ids = list(a.featured_child_ids or [])
    if not ids:
        return True
    return all(
        c.photo_consent and c.active for c in db.query(Child).filter(Child.id.in_(ids)).all()
    )


def _room_name(db: Session, a: Announcement) -> str:
    if a.room_id is None:
        return "Everyone"
    r = db.get(Room, a.room_id)
    return r.name if r else "Room"


def staff_row(db: Session, a: Announcement) -> dict:
    author = db.get(User, a.created_by_id)
    return {
        "id": a.id, "title": a.title, "body": a.body, "audience": _room_name(db, a),
        "room_id": a.room_id, "by": author.name if author else "", "created_at": a.created_at,
        "photos": photo_ids(db, a), "photos_hidden_consent_withdrawn": not consent_ok(db, a),
        "voided": a.voided, "urgent": a.urgent,
    }  # fmt: skip


def staff_list(db: Session, limit: int = 50) -> list[dict]:
    rows = db.query(Announcement).order_by(Announcement.id.desc()).limit(max(1, min(limit, 200)))
    return [staff_row(db, a) for a in rows]


def _my_room_ids(db: Session, g: Guardian) -> set[int]:
    today = tc.local_date(db, utcnow())
    rooms = req.ordered_rooms(db)
    cfg = req.settings_cfg(db)
    out = set()
    for c in families.children_of(db, g):
        p = req.placement(rooms, c, today, cfg)
        if p:
            out.add(p.room_id)
    return out


def visible_to_parent(
    db: Session, g: Guardian, a: Announcement, room_ids: set[int] | None = None
) -> bool:
    if a.voided:
        return False
    if a.created_at < utcnow() - dt.timedelta(
        days=int(get_setting(db, "announcement_visible_days") or 30)
    ):
        return False
    if a.room_id is None:
        return True
    return a.room_id in (room_ids if room_ids is not None else _my_room_ids(db, g))


def parent_list(db: Session, g: Guardian) -> list[dict]:
    rooms = _my_room_ids(db, g)
    since = utcnow() - dt.timedelta(days=int(get_setting(db, "announcement_visible_days") or 30))
    out = []
    q = db.query(Announcement).filter(
        Announcement.voided.is_(False), Announcement.created_at >= since
    )
    for a in q.order_by(Announcement.id.desc()).limit(50):
        if not visible_to_parent(db, g, a, rooms):
            continue
        shown = consent_ok(db, a)
        out.append({
            "id": a.id, "title": a.title, "body": a.body, "created_at": a.created_at,
            "audience": _room_name(db, a), "photos": photo_ids(db, a) if shown else [],
        })  # fmt: skip
    return out


def void(db: Session, a: Announcement) -> None:
    a.voided = True
    a.voided_at = utcnow()
