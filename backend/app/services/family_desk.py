"""What families can ask of the center from the app: report an absence, ask for a one-time pickup
person, upload a record, and see the calendar. Staff decide or review on their side.

Rules: an approved one-time pickup person can collect the child on that day only. Documents are
kept as received and reviewed by staff; uploading never changes the child's health record by itself."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    AbsenceReport,
    Attendance,
    AuthorizedPickup,
    CenterEvent,
    Child,
    ChildDocument,
    ClosedDay,
    DeletionRequest,
    DeviceToken,
    Guardian,
    PickupRequest,
    PushPref,
    PushSubscription,
    User,
)  # fmt: skip
from . import families, mobile_auth, photos, push
from . import timeclock as tc
from .settings_service import get_setting


class DeskError(Exception):
    """A problem the person can fix; the message is safe to show."""


def _today(db: Session, now: dt.datetime) -> dt.date:
    return tc.local_date(db, now)


def _check_day(db: Session, now: dt.datetime, day: dt.date, setting: str, what: str) -> None:
    today = _today(db, now)
    ahead = int(get_setting(db, setting) or 14)
    if day < today:
        raise DeskError(f"{what} cannot be for a day that has passed")
    if day > today + dt.timedelta(days=ahead):
        raise DeskError(f"{what} can be at most {ahead} days ahead")


# ---------------------------------------------------------------- absences
def report_absence(db: Session, child: Child, user: User, now: dt.datetime, day: dt.date | None, reason: str | None) -> AbsenceReport:  # fmt: skip
    day = day or _today(db, now)
    _check_day(db, now, day, "absence_max_days_ahead", "an absence report")
    if day.weekday() >= 5:
        raise DeskError("the center is closed on weekends")
    if db.query(ClosedDay).filter_by(date=day).first():
        raise DeskError("the center is closed that day")
    if day == _today(db, now) and db.query(Attendance).filter(
        Attendance.child_id == child.id, Attendance.day == day,
        Attendance.voided.is_(False), Attendance.status == "present",
    ).first():  # fmt: skip
        raise DeskError("your child is already checked in today")
    row = db.query(AbsenceReport).filter_by(child_id=child.id, day=day).one_or_none()
    if row is not None and not row.cancelled:
        raise DeskError("you already reported this day")
    if row is None:
        row = AbsenceReport(child_id=child.id, day=day, reported_by_id=user.id)
        db.add(row)
    row.cancelled, row.reason, row.reported_by_id = (
        False,
        (reason or "").strip()[:200] or None,
        user.id,
    )
    db.flush()
    return row


def cancel_absence(db: Session, child: Child, rid: int, now: dt.datetime) -> AbsenceReport:
    row = db.get(AbsenceReport, rid)
    if row is None or row.child_id != child.id or row.cancelled:
        raise DeskError("report not found")
    if row.day < _today(db, now):
        raise DeskError("that day has passed")
    row.cancelled = True
    return row


def upcoming_absences(db: Session, child: Child, now: dt.datetime) -> list[dict]:
    rows = db.query(AbsenceReport).filter(
        AbsenceReport.child_id == child.id, AbsenceReport.cancelled.is_(False),
        AbsenceReport.day >= _today(db, now),
    ).order_by(AbsenceReport.day)  # fmt: skip
    return [{"id": r.id, "day": r.day, "reason": r.reason} for r in rows]


def reported_on(db: Session, day: dt.date) -> dict[int, str]:
    """Children whose family reported them absent that day -> the reason (may be empty)."""
    rows = db.query(AbsenceReport).filter_by(day=day, cancelled=False)
    return {r.child_id: r.reason or "" for r in rows}


# ---------------------------------------------------------------- one-time pickup people
def request_pickup(db: Session, child: Child, user: User, now: dt.datetime, name: str, phone: str | None, relationship: str, day: dt.date, note: str | None) -> PickupRequest:  # fmt: skip
    name = (name or "").strip()
    if len(name) < 2:
        raise DeskError("enter the person's full name")
    if not (phone or "").strip():
        raise DeskError("enter a phone number for the person")
    _check_day(db, now, day, "pickup_request_max_days_ahead", "a pickup request")
    pending = db.query(PickupRequest).filter_by(child_id=child.id, status="pending").count()
    if pending >= 5:
        raise DeskError("you have several requests waiting; please wait for the center to answer")
    row = PickupRequest(
        child_id=child.id, name=name[:200], phone=(phone or "").strip()[:40],
        relationship_label=(relationship or "other").strip()[:40] or "other", day=day,
        note=(note or "").strip()[:300] or None, requested_by_id=user.id,
    )  # fmt: skip
    db.add(row)
    db.flush()
    return row


def cancel_pickup_request(db: Session, child: Child, rid: int) -> PickupRequest:
    row = db.get(PickupRequest, rid)
    if row is None or row.child_id != child.id or row.status != "pending":
        raise DeskError("request not found, or it already has an answer")
    row.status = "cancelled"
    return row


def decide_pickup(db: Session, row: PickupRequest, user: User, now: dt.datetime, approve: bool, note: str | None) -> PickupRequest:  # fmt: skip
    if row.status != "pending":
        raise DeskError("this request already has an answer")
    if not approve and len((note or "").strip()) < 3:
        raise DeskError("say why it is not approved")
    if approve and row.day < _today(db, now):
        raise DeskError("that day has passed")
    row.status, row.decided_by_id, row.decided_at = (
        ("approved" if approve else "denied"),
        user.id,
        now,
    )
    row.decision_note = (note or "").strip()[:300] or None
    if approve:
        p = AuthorizedPickup(
            child_id=row.child_id, name=row.name, phone=row.phone,
            relationship_label=f"one-time: {row.relationship_label}"[:40], created_by_id=user.id, valid_on=row.day,
        )  # fmt: skip
        db.add(p)
        db.flush()
        row.pickup_id = p.id
    db.flush()
    child = db.get(Child, row.child_id)
    if child:
        push.notify_child(db, child, "pickup", now, f"pickup-{row.id}")
    return row


def pickup_row(row: PickupRequest, child_name: str | None = None) -> dict:
    return {
        "id": row.id, "child_id": row.child_id, "child": child_name, "name": row.name, "phone": row.phone,
        "relationship": row.relationship_label, "day": row.day, "note": row.note, "status": row.status,
        "decision_note": row.decision_note, "created_at": row.created_at,
    }  # fmt: skip


# ---------------------------------------------------------------- documents
DOC_KINDS = ("immunization", "physical", "other")
MAGIC = [(b"%PDF", "application/pdf")]


def add_document(db: Session, child: Child, user: User, now: dt.datetime, raw: bytes, filename: str, kind: str) -> ChildDocument:  # fmt: skip
    if kind not in DOC_KINDS:
        raise DeskError("choose what kind of record this is")
    limit = int(get_setting(db, "family_document_max_mb") or 6) * 1024 * 1024
    if not raw:
        raise DeskError("choose a file")
    if len(raw) > limit:
        raise DeskError(f"that file is too large ({limit // (1024 * 1024)} MB at most)")
    if db.query(ChildDocument).filter_by(child_id=child.id).count() >= 40:
        raise DeskError("this child has many files already; please call the front desk")
    if raw.startswith(b"%PDF"):
        data, ctype = raw, "application/pdf"
    else:  # a photo: re-encoded as a plain JPEG, which removes camera data such as location
        try:
            data, _, _ = photos.clean(raw)
        except photos.PhotoError as e:
            raise DeskError("upload a PDF or a photo (JPEG, PNG or WebP)") from e
        ctype = "image/jpeg"
    name = (filename or "record").replace("\\", "/").split("/")[-1][:200] or "record"
    row = ChildDocument(child_id=child.id, kind=kind, filename=name, content_type=ctype, data=data, size=len(data), uploaded_by_id=user.id, created_at=now)  # fmt: skip
    db.add(row)
    db.flush()
    return row


def review_document(db: Session, row: ChildDocument, user: User, now: dt.datetime, accept: bool, note: str | None) -> ChildDocument:  # fmt: skip
    if row.status != "received":
        raise DeskError("this file was already reviewed")
    if not accept and len((note or "").strip()) < 3:
        raise DeskError("say what is wrong so the family can fix it")
    row.status, row.reviewed_by_id, row.reviewed_at = (
        ("accepted" if accept else "rejected"),
        user.id,
        now,
    )
    row.review_note = (note or "").strip()[:300] or None
    db.flush()
    child = db.get(Child, row.child_id)
    if child:
        push.notify_child(db, child, "pickup", now, f"doc-{row.id}")
    return row


def doc_meta(row: ChildDocument, child_name: str | None = None) -> dict:
    return {
        "id": row.id, "child_id": row.child_id, "child": child_name, "kind": row.kind, "filename": row.filename,
        "size": row.size, "status": row.status, "review_note": row.review_note, "created_at": row.created_at,
    }  # fmt: skip


# ---------------------------------------------------------------- calendar
def event_row(e: CenterEvent) -> dict:
    return {
        "id": e.id, "title": e.title, "day": e.day, "note": e.note,
        "start": e.start_time.strftime("%H:%M") if e.start_time else None,
        "end": e.end_time.strftime("%H:%M") if e.end_time else None,
    }  # fmt: skip


def calendar_for(db: Session, g: Guardian, now: dt.datetime, days: int = 90) -> dict:
    today = _today(db, now)
    end = today + dt.timedelta(days=max(7, min(days, 180)))
    kids = families.children_of(db, g)
    ids = [c.id for c in kids]
    names = {c.id: c.name for c in kids}
    closed = (
        db.query(ClosedDay)
        .filter(ClosedDay.date >= today, ClosedDay.date <= end)
        .order_by(ClosedDay.date)
    )
    events = db.query(CenterEvent).filter(CenterEvent.voided.is_(False), CenterEvent.day >= today, CenterEvent.day <= end).order_by(CenterEvent.day, CenterEvent.start_time)  # fmt: skip
    absences = db.query(AbsenceReport).filter(AbsenceReport.child_id.in_(ids or [0]), AbsenceReport.cancelled.is_(False), AbsenceReport.day >= today, AbsenceReport.day <= end).order_by(AbsenceReport.day)  # fmt: skip
    pickups = db.query(PickupRequest).filter(PickupRequest.child_id.in_(ids or [0]), PickupRequest.status == "approved", PickupRequest.day >= today, PickupRequest.day <= end).order_by(PickupRequest.day)  # fmt: skip
    return {
        "closed": [{"day": c.date, "reason": c.reason} for c in closed],
        "events": [event_row(e) for e in events],
        "my_absences": [{"day": a.day, "child": names.get(a.child_id, ""), "reason": a.reason} for a in absences],
        "my_pickups": [{"day": p.day, "child": names.get(p.child_id, ""), "name": p.name} for p in pickups],
    }  # fmt: skip


# ---------------------------------------------------------------- account deletion
def request_deletion(
    db: Session, user: User, g: Guardian, now: dt.datetime, note: str | None
) -> DeletionRequest:
    open_one = db.query(DeletionRequest).filter_by(user_id=user.id, status="requested").first()
    if open_one is not None:
        raise DeskError("you already asked to close your account; the center will answer soon")
    row = DeletionRequest(
        user_id=user.id, guardian_id=g.id, note=(note or "").strip()[:300] or None, created_at=now
    )
    db.add(row)
    db.flush()
    return row


def cancel_deletion(db: Session, user: User) -> DeletionRequest:
    row = db.query(DeletionRequest).filter_by(user_id=user.id, status="requested").first()
    if row is None:
        raise DeskError("there is no open request to cancel")
    row.status = "cancelled"
    return row


def decide_deletion(db: Session, row: DeletionRequest, by: User, now: dt.datetime, complete: bool, note: str | None) -> DeletionRequest:  # fmt: skip
    """Completing closes the parent's login and forgets their notification devices.

    What stays, on purpose: the child's records and the family's contact entry (emergency contact,
    billing history, signed agreements), because licensing and tax rules require keeping them. The
    office handles anything beyond that by hand, with the attorney."""
    if row.status != "requested":
        raise DeskError("this request already has an answer")
    if not complete and len((note or "").strip()) < 3:
        raise DeskError("say why it cannot be completed")
    row.status, row.handled_by_id, row.handled_at = (
        ("completed" if complete else "declined"),
        by.id,
        now,
    )
    row.decision_note = (note or "").strip()[:300] or None
    if complete:
        user = db.get(User, row.user_id)
        g = db.get(Guardian, row.guardian_id)
        if user is not None:
            user.active = False
            user.sessions_valid_after = now
            mobile_auth.revoke_all(db, user.id, reason="account_closed")
            db.query(PushSubscription).filter_by(user_id=user.id).delete()
            db.query(DeviceToken).filter_by(user_id=user.id).delete()
            db.query(PushPref).filter_by(user_id=user.id).delete()
        if g is not None:
            g.user_id = None
            g.daily_report_email = False
    db.flush()
    return row


def deletion_row(r: DeletionRequest, name: str | None = None) -> dict:
    return {"id": r.id, "who": name, "note": r.note, "status": r.status, "created_at": r.created_at, "decision_note": r.decision_note}  # fmt: skip
