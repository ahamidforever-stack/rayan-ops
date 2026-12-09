"""Incident and safety reports. Text may describe health matters, so values never go to the
audit trail (field names only) and emails carry no details."""

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    INCIDENT_CATEGORIES,
    INCIDENT_SEVERITIES,
    Child,
    Incident,
    User,
)
from . import families, notifications
from . import timeclock as tc
from .settings_service import get_setting

HOW = ("in_person", "phone", "portal", "email")


class IncidentError(Exception):
    """A problem the person can fix; the message is safe to show."""


def create(db: Session, child: Child, user: User, now: dt.datetime, data: dict) -> Incident:
    if data["category"] not in INCIDENT_CATEGORIES:
        raise IncidentError("choose a category")
    if data["severity"] not in INCIDENT_SEVERITIES:
        raise IncidentError("choose how serious it was")
    when = data.get("occurred_at") or now
    if when > now + dt.timedelta(minutes=5):
        raise IncidentError("the time cannot be in the future")
    if when < now - dt.timedelta(days=14):
        raise IncidentError("reports more than 14 days late need the director; please ask")
    inc = Incident(
        child_id=child.id, occurred_at=when, location=data.get("location"),
        category=data["category"], severity=data["severity"], description=data["description"].strip(),
        action_taken=data.get("action_taken"), medical_attention=bool(data.get("medical_attention")),
        reported_by_id=user.id,
    )  # fmt: skip
    db.add(inc)
    db.flush()
    return inc


def amend(inc: Incident, data: dict) -> list[str]:
    if inc.voided:
        raise IncidentError("this report was voided")
    if inc.status == "closed":
        raise IncidentError("this report is closed")
    changed = []
    for k in ("location", "description", "action_taken", "medical_attention", "follow_up"):
        if k in data and data[k] != getattr(inc, k):
            setattr(inc, k, data[k])
            changed.append(k)
    return changed


def record_notice(
    db: Session, inc: Incident, user: User, now: dt.datetime, how: str, share: bool
) -> bool:
    """Record that the family was told. share=True also shows it in the portal and sends a
    generic email (no details). Returns True if an email was queued."""
    if inc.voided:
        raise IncidentError("this report was voided")
    if how not in HOW:
        raise IncidentError("choose how the parent was told")
    if inc.parent_notified_at is None:
        inc.parent_notified_at = now
        inc.parent_notified_by_id = user.id
        inc.parent_notified_how = how
    queued = False
    if share and not inc.shared_with_parent:
        inc.shared_with_parent = True
        child = db.get(Child, inc.child_id)
        assert child is not None
        for g in families.guardians_of(db, child):
            if not g.email:
                continue
            try:
                notifications.enqueue(
                    db, template_key="parent_incident_notice", language=g.language,
                    recipient_email=g.email, recipient_name=g.name,
                    context={"parent_name": g.name, "child_name": child.name,
                             "director_name": str(get_setting(db, "director_display_name"))},
                    now=now, idempotency_key=f"incident-{inc.id}-{g.id}",
                    related_type="incident", related_id=str(inc.id),
                )  # fmt: skip
                queued = True
            except notifications.NotificationError:
                continue  # template not approved yet: the portal still shows it
    return queued


def acknowledge(inc: Incident, user: User, now: dt.datetime) -> None:
    if not inc.shared_with_parent or inc.voided:
        raise IncidentError("not found")
    if inc.parent_ack_at is None:
        inc.parent_ack_at = now
        inc.parent_ack_by_id = user.id


def close(inc: Incident, user: User, now: dt.datetime, follow_up: str | None) -> None:
    if inc.voided:
        raise IncidentError("this report was voided")
    if inc.parent_notified_at is None:
        raise IncidentError("record that the parent was told before closing")
    if follow_up:
        inc.follow_up = follow_up
    inc.status, inc.closed_by_id, inc.closed_at = "closed", user.id, now


def void(inc: Incident, reason: str) -> None:
    inc.voided, inc.void_reason = True, reason


def overdue_notice(db: Session, now: dt.datetime) -> list[Incident]:
    mins = int(get_setting(db, "incident_notify_minutes") or 60)
    cutoff = now - dt.timedelta(minutes=mins)
    return (
        db.query(Incident)
        .filter(Incident.voided.is_(False), Incident.parent_notified_at.is_(None), Incident.occurred_at < cutoff)
        .order_by(Incident.occurred_at)
        .all()
    )  # fmt: skip


def row(db: Session, i: Incident, *, now: dt.datetime | None = None) -> dict:
    child = db.get(Child, i.child_id)
    reporter = db.get(User, i.reported_by_id)
    mins = int(get_setting(db, "incident_notify_minutes") or 60)
    late = (
        i.parent_notified_at is None
        and not i.voided
        and now is not None
        and i.occurred_at < now - dt.timedelta(minutes=mins)
    )
    return {
        "id": i.id, "child_id": i.child_id, "child": child.name if child else "",
        "occurred_at": i.occurred_at, "location": i.location, "category": i.category,
        "severity": i.severity, "description": i.description, "action_taken": i.action_taken,
        "medical_attention": i.medical_attention, "reported_by": reporter.name if reporter else "",
        "parent_notified_at": i.parent_notified_at, "parent_notified_how": i.parent_notified_how,
        "shared_with_parent": i.shared_with_parent, "parent_ack_at": i.parent_ack_at,
        "follow_up": i.follow_up, "status": i.status, "voided": i.voided,
        "notice_overdue": late,
    }  # fmt: skip


def parent_row(i: Incident) -> dict:
    return {
        "id": i.id, "occurred_at": i.occurred_at, "location": i.location, "category": i.category,
        "severity": i.severity, "description": i.description, "action_taken": i.action_taken,
        "medical_attention": i.medical_attention, "acknowledged": i.parent_ack_at is not None,
    }  # fmt: skip


def local_day(db: Session, when: dt.datetime) -> dt.date:
    return tc.local_date(db, when)
