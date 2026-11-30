"""Lead rules: status changes, paperwork, enrollment auto-moves, duplicates, business days."""

import datetime as dt
import re
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from ..models import (
    PAPERWORK_ITEMS,
    ClosedDay,
    Lead,
    LeadNote,
    LeadStatus,
    LeadTask,
    PaperworkItem,
    User,
    utcnow,
)
from . import audit
from .settings_service import get_setting


class RuleError(Exception):
    """A business rule refused the change (shown to staff as is)."""


def digits(phone: str | None) -> str | None:
    d = re.sub(r"\D", "", phone or "")
    if len(d) == 11 and d.startswith("1"):
        d = d[1:]
    return d or None


def tz(db: Session) -> ZoneInfo:
    return ZoneInfo(get_setting(db, "timezone"))


def find_duplicates(
    db: Session, email: str | None, phone: str | None, exclude_id: int | None = None
) -> list[Lead]:
    found: dict[int, Lead] = {}
    if email:
        for lead in db.query(Lead).filter(Lead.email == email.lower()):
            found[lead.id] = lead
    d = digits(phone)
    if d:
        for lead in db.query(Lead).filter(Lead.phone_digits == d):
            found[lead.id] = lead
    found.pop(exclude_id or -1, None)
    return list(found.values())


def add_system_note(db: Session, lead: Lead, body: str, key: str | None = None) -> bool:
    """Adds a timeline entry. With a key it is added once only; returns whether it was added."""
    if key and db.query(LeadNote).filter_by(dedupe_key=key).first():
        return False
    db.add(LeadNote(lead_id=lead.id, kind="system", body=body, dedupe_key=key))
    return True


def is_business_day(db: Session, day: dt.date) -> bool:
    if day.weekday() >= 5:
        return False
    return db.query(ClosedDay).filter_by(date=day).first() is None


def next_business_day(db: Session, day: dt.date) -> dt.date:
    day += dt.timedelta(days=1)
    while not is_business_day(db, day):
        day += dt.timedelta(days=1)
    return day


def create_lead(
    db: Session, actor: User | None, data: dict, now: dt.datetime | None = None
) -> Lead:
    now = now or utcnow()
    data = dict(data)
    if data.get("email"):
        data["email"] = data["email"].lower()
    lead = Lead(**data, phone_digits=digits(data.get("phone")))
    lead.status_changed_at = lead.created_at = now
    lead.created_status = lead.status
    lead.created_by_id = actor.id if actor else None
    db.add(lead)
    db.flush()
    for item in PAPERWORK_ITEMS:
        db.add(PaperworkItem(lead_id=lead.id, item=item))
    add_system_note(db, lead, f"Lead created (status: {lead.status}, source: {lead.source})")
    if lead.status == LeadStatus.NEW:
        # the director asked for a call within 1 business day
        local_day = now.astimezone(tz(db)).date()
        due = next_business_day(db, local_day)  # within 1 business day
        db.add(
            LeadTask(
                lead_id=lead.id,
                title=f"Call {lead.parent_name} about {lead.child_name or 'their child'}",
                assigned_to_id=lead.assigned_user_id,
                due_date=due,
                dedupe_key=f"lead-{lead.id}-first-call",
            )
        )
        lead.next_action_date = due
    audit.log(
        db,
        actor,
        "create",
        "lead",
        lead.id,
        after={"parent": lead.parent_name, "source": lead.source},
    )
    return lead


def paperwork_missing(lead: Lead) -> list[str]:
    return [p.item for p in lead.paperwork if not p.done]


def change_status(
    db: Session,
    lead: Lead,
    new_status: str,
    actor: User | None,
    reason: str | None = None,
    now: dt.datetime | None = None,
    auto: bool = False,
) -> None:
    now = now or utcnow()
    if new_status not in LeadStatus.ALL:
        raise RuleError(f"unknown status '{new_status}'")
    if new_status == lead.status:
        return
    if new_status == LeadStatus.WAITING_FOR_CCA and not lead.cca:
        raise RuleError("only Child Care Assistance families can be 'waiting for CCA'")
    if new_status == LeadStatus.NOT_ENROLLED:
        from ..models import LOST_REASONS

        if reason not in LOST_REASONS:
            raise RuleError(f"a reason is required: {', '.join(LOST_REASONS)}")
    if new_status == LeadStatus.ACTIVE:
        if paperwork_missing(lead):
            raise RuleError("all six paperwork items must be done before a family is active")
        if not (lead.paid or (lead.cca and lead.cca_approved)):
            raise RuleError(
                "mark registration and tuition as paid (or CCA as approved) before activating"
            )
    old = lead.status
    lead.status = new_status
    lead.status_changed_at = now
    lead.replied = False  # a new stage starts a new conversation
    lead.not_enrolled_reason = reason if new_status == LeadStatus.NOT_ENROLLED else None
    if new_status == LeadStatus.ACTIVE:
        lead.activated_at = now
    who = "automatically" if auto else f"by {actor.name if actor else 'system'}"
    extra = f" ({reason})" if reason else ""
    add_system_note(db, lead, f"Status {old} -> {new_status}{extra}, {who}")
    audit.log(
        db,
        actor,
        "status",
        "lead",
        lead.id,
        {"status": old},
        {"status": new_status, "reason": reason},
    )
    if new_status == LeadStatus.WAITLIST:
        from . import waitlist

        waitlist.ensure_entry(db, lead)


def evaluate_enrollment(
    db: Session, lead: Lead, actor: User | None, now: dt.datetime | None = None
):
    """Applies the automatic moves once paperwork, payment or CCA approval change.

    - pending paperwork + all six done + paid (private pay)  -> active
    - pending paperwork + all six done, CCA family not yet approved -> waiting for CCA
    - waiting for CCA + CCA approved + all six done -> active
    """
    if paperwork_missing(lead):
        return
    s = lead.status
    if s == LeadStatus.PENDING_PAPERWORK:
        if lead.cca and not lead.cca_approved:
            change_status(db, lead, LeadStatus.WAITING_FOR_CCA, actor, now=now, auto=True)
        elif lead.paid or (lead.cca and lead.cca_approved):
            change_status(db, lead, LeadStatus.ACTIVE, actor, now=now, auto=True)
    elif s == LeadStatus.WAITING_FOR_CCA and lead.cca_approved:
        change_status(db, lead, LeadStatus.ACTIVE, actor, now=now, auto=True)


def set_paperwork(
    db: Session,
    lead: Lead,
    item: str,
    done: bool,
    actor: User | None,
    now: dt.datetime | None = None,
) -> None:
    now = now or utcnow()
    row = next((p for p in lead.paperwork if p.item == item), None)
    if row is None:
        raise RuleError(f"unknown paperwork item '{item}'")
    row.done, row.done_at = done, (now if done else None)
    add_system_note(db, lead, f"Paperwork '{item}' marked {'done' if done else 'not done'}")
    audit.log(db, actor, "paperwork", "lead", lead.id, after={item: done})
    evaluate_enrollment(db, lead, actor, now)


def record_contact(db: Session, lead: Lead, actor: User, text: str, now: dt.datetime | None = None):
    now = now or utcnow()
    db.add(LeadNote(lead_id=lead.id, kind="contact", body=text, author_id=actor.id))
    lead.last_contact = now.astimezone(tz(db)).date()
    if lead.first_response_at is None:
        lead.first_response_at = now
