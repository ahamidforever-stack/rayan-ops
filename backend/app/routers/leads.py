"""Leads: pipeline, tours, paperwork, notes, tasks, waitlist, rate sheets, reports, webhook."""

import datetime as dt
import hmac
from collections import Counter

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_roles
from ..models import (
    LOST_REASONS,
    PROGRAMS,
    SOURCES,
    Lead,
    LeadNote,
    LeadStatus,
    LeadTask,
    RateSheet,
    Role,
    Tour,
    User,
    WaitlistEntry,
    utcnow,
)
from ..services import audit, followups, waitlist
from ..services import leads as svc
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["leads"])
public = APIRouter(tags=["leads-public"])
MANAGERS = require_roles(*Role.MANAGERS)


def _get(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(404, "lead not found")
    return lead


def _rule(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except svc.RuleError as exc:
        raise HTTPException(422, str(exc)) from exc


def _row(lead: Lead, detail: bool = False) -> dict:
    row = {
        "id": lead.id, "parent_name": lead.parent_name, "email": lead.email, "phone": lead.phone,
        "child_name": lead.child_name, "program": lead.program, "source": lead.source,
        "language": lead.language, "status": lead.status, "cca": lead.cca,
        "cca_approved": lead.cca_approved, "paid": lead.paid, "history_only": lead.history_only,
        "replied": lead.replied, "assigned_user_id": lead.assigned_user_id,
        "next_action_date": lead.next_action_date, "last_contact": lead.last_contact,
        "status_changed_at": lead.status_changed_at,
        "paperwork_done": sum(p.done for p in lead.paperwork), "paperwork_total": len(lead.paperwork),
    }  # fmt: skip
    if detail:
        row.update(
            preferred_contact=lead.preferred_contact, child_dob=lead.child_dob,
            schedule_type=lead.schedule_type, schedule_days=lead.schedule_days,
            schedule_notes=lead.schedule_notes, start_date_wanted=lead.start_date_wanted,
            discount_5pct=lead.discount_5pct, not_enrolled_reason=lead.not_enrolled_reason,
            first_response_at=lead.first_response_at, created_at=lead.created_at,
            paperwork=[{"item": p.item, "done": p.done} for p in lead.paperwork],
            tours=[
                {"id": t.id, "scheduled_at": t.scheduled_at, "outcome": t.outcome, "source": t.source}
                for t in lead.tours
            ],
            notes=[
                {"id": n.id, "kind": n.kind, "body": n.body, "author_id": n.author_id, "created_at": n.created_at}
                for n in lead.notes
            ],
        )  # fmt: skip
    return row


class LeadIn(BaseModel):
    parent_name: str = Field(min_length=1, max_length=200)
    email: EmailStr | None = None
    phone: str | None = None
    preferred_contact: str | None = None
    child_name: str | None = None
    child_dob: dt.date | None = None
    program: str | None = None
    schedule_type: str | None = None
    schedule_days: list[str] | None = None
    schedule_notes: str | None = None
    start_date_wanted: dt.date | None = None
    source: str = "other"
    language: str = "en"
    cca: bool = False
    discount_5pct: bool = False
    assigned_user_id: int | None = None
    history_only: bool = False
    status: str = LeadStatus.NEW
    allow_duplicate: bool = False


class LeadPatch(BaseModel):
    parent_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    preferred_contact: str | None = None
    child_name: str | None = None
    child_dob: dt.date | None = None
    program: str | None = None
    schedule_type: str | None = None
    schedule_days: list[str] | None = None
    schedule_notes: str | None = None
    start_date_wanted: dt.date | None = None
    source: str | None = None
    language: str | None = None
    cca: bool | None = None
    cca_approved: bool | None = None
    paid: bool | None = None
    discount_5pct: bool | None = None
    assigned_user_id: int | None = None
    next_action_date: dt.date | None = None


def _check_choices(source: str | None, program: str | None, language: str | None) -> None:
    if source is not None and source not in SOURCES:
        raise HTTPException(422, f"source must be one of {', '.join(SOURCES)}")
    if program is not None and program not in PROGRAMS:
        raise HTTPException(422, f"program must be one of {', '.join(PROGRAMS)}")
    if language is not None and language not in ("en", "es", "ar"):
        raise HTTPException(422, "language must be en, es or ar")


@router.post("/leads", status_code=201)
def create_lead(body: LeadIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    _check_choices(body.source, body.program, body.language)
    if body.status not in LeadStatus.ALL:
        raise HTTPException(422, "unknown status")
    dupes = svc.find_duplicates(db, body.email, body.phone)
    if dupes and not body.allow_duplicate:
        raise HTTPException(
            409,
            {"message": "a lead with this email or phone already exists",
             "matches": [{"id": d.id, "parent_name": d.parent_name, "status": d.status} for d in dupes]},
        )  # fmt: skip
    data = body.model_dump(exclude={"allow_duplicate"})
    lead = svc.create_lead(db, user, data)
    db.commit()
    return _row(lead, detail=True)


@router.get("/leads")
def list_leads(
    status: str | None = None, source: str | None = None, q: str | None = None,
    include_history: bool = False, user: User = Depends(MANAGERS), db: Session = Depends(get_db),
):  # fmt: skip
    query = db.query(Lead)
    if status:
        query = query.filter(Lead.status == status)
    if source:
        query = query.filter(Lead.source == source)
    if not include_history:
        query = query.filter(Lead.history_only.is_(False))
    if q:
        like = f"%{q.lower()}%"
        query = query.filter(
            Lead.parent_name.ilike(like) | Lead.child_name.ilike(like) | Lead.email.ilike(like)
        )
    return [_row(lead) for lead in query.order_by(Lead.status_changed_at.desc())]


@router.get("/leads/board")
def board(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    cols: dict[str, list] = {s: [] for s in LeadStatus.ALL}
    for lead in (
        db.query(Lead).filter(Lead.history_only.is_(False)).order_by(Lead.status_changed_at)
    ):
        cols[lead.status].append(_row(lead))
    return cols


@router.get("/leads/{lead_id}")
def get_lead(lead_id: int, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    return _row(_get(db, lead_id), detail=True)


@router.patch("/leads/{lead_id}")
def patch_lead(
    lead_id: int, body: LeadPatch, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    changes = body.model_dump(exclude_unset=True)
    _check_choices(changes.get("source"), changes.get("program"), changes.get("language"))
    before = {k: getattr(lead, k) for k in changes}
    for k, v in changes.items():
        setattr(lead, k, v.lower() if k == "email" and v else v)
    if "phone" in changes:
        lead.phone_digits = svc.digits(lead.phone)
    audit.log(db, user, "update", "lead", lead.id, before, changes)
    svc.evaluate_enrollment(db, lead, user)  # paid / CCA approval may complete enrollment
    db.commit()
    return _row(lead, detail=True)


class StatusIn(BaseModel):
    status: str
    reason: str | None = None


@router.post("/leads/{lead_id}/status")
def set_status(
    lead_id: int, body: StatusIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    _rule(svc.change_status, db, lead, body.status, user, body.reason)
    db.commit()
    return _row(lead, detail=True)


class PaperworkIn(BaseModel):
    item: str
    done: bool


@router.post("/leads/{lead_id}/paperwork")
def paperwork(
    lead_id: int, body: PaperworkIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    _rule(svc.set_paperwork, db, lead, body.item, body.done, user)
    db.commit()
    return _row(lead, detail=True)


class RepliedIn(BaseModel):
    replied: bool = True


@router.post("/leads/{lead_id}/replied")
def replied(
    lead_id: int, body: RepliedIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    """A parent answered: automatic follow-ups and repeats stop until the status changes."""
    lead = _get(db, lead_id)
    lead.replied = body.replied
    svc.add_system_note(
        db,
        lead,
        "Parent replied: automatic follow-ups paused"
        if body.replied
        else "Automatic follow-ups resumed",
    )
    if body.replied and lead.first_response_at is None:
        lead.first_response_at = utcnow()
    db.commit()
    return _row(lead, detail=True)


class ContactIn(BaseModel):
    text: str = Field(min_length=1)


@router.post("/leads/{lead_id}/contact")
def contact(
    lead_id: int, body: ContactIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    svc.record_contact(db, lead, user, body.text)
    db.commit()
    return _row(lead, detail=True)


# ---------- notes and tasks ----------
class NoteIn(BaseModel):
    body: str = Field(min_length=1)
    mention_user_id: int | None = None
    due_date: dt.date | None = None


@router.post("/leads/{lead_id}/notes", status_code=201)
def add_note(
    lead_id: int, body: NoteIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    if body.mention_user_id and db.get(User, body.mention_user_id) is None:
        raise HTTPException(422, "mentioned user not found")
    db.add(
        LeadNote(
            lead_id=lead.id,
            kind="note",
            body=body.body,
            author_id=user.id,
            mentioned_user_id=body.mention_user_id,
        )
    )
    if body.mention_user_id:
        db.add(
            LeadTask(
                lead_id=lead.id,
                title=body.body[:300],
                assigned_to_id=body.mention_user_id,
                due_date=body.due_date,
            )
        )
    db.commit()
    return _row(lead, detail=True)


@router.get("/tasks")
def list_tasks(mine: bool = False, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    q = db.query(LeadTask).filter(LeadTask.done.is_(False))
    if mine:
        q = q.filter(LeadTask.assigned_to_id == user.id)
    names = {u.id: u.name for u in db.query(User)}
    return [
        {
            "id": t.id,
            "lead_id": t.lead_id,
            "parent_name": _get(db, t.lead_id).parent_name,
            "title": t.title,
            "assigned_to_id": t.assigned_to_id,
            "assigned_to": names.get(t.assigned_to_id) if t.assigned_to_id else None,
            "due_date": t.due_date,
        }
        for t in q.order_by(LeadTask.due_date)
    ]


@router.post("/tasks/{task_id}/done")
def finish_task(task_id: int, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    task = db.get(LeadTask, task_id)
    if task is None:
        raise HTTPException(404, "task not found")
    task.done = True
    db.commit()
    return {"ok": True}


# ---------- tours ----------
class TourIn(BaseModel):
    scheduled_at: dt.datetime


class TourOutcomeIn(BaseModel):
    outcome: str


def _schedule_tour(
    db: Session, lead: Lead, when: dt.datetime, source="manual", external_id=None, actor=None
) -> Tour:
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    tour = Tour(lead_id=lead.id, scheduled_at=when, source=source, external_id=external_id)
    db.add(tour)
    if lead.status == LeadStatus.NEW:
        svc.change_status(db, lead, LeadStatus.TOUR_SCHEDULED, actor, auto=True)
    db.flush()
    return tour


@router.post("/leads/{lead_id}/tours", status_code=201)
def add_tour(
    lead_id: int, body: TourIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    lead = _get(db, lead_id)
    _schedule_tour(db, lead, body.scheduled_at, actor=user)
    db.commit()
    return _row(lead, detail=True)


@router.post("/tours/{tour_id}/outcome")
def tour_outcome(
    tour_id: int, body: TourOutcomeIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    tour = db.get(Tour, tour_id)
    if tour is None:
        raise HTTPException(404, "tour not found")
    if body.outcome not in ("attended", "no_show", "cancelled"):
        raise HTTPException(422, "outcome must be attended, no_show or cancelled")
    lead = tour.lead
    tour.outcome, tour.outcome_at = body.outcome, utcnow()
    svc.add_system_note(db, lead, f"Tour {body.outcome.replace('_', ' ')}")
    if lead.status == LeadStatus.TOUR_SCHEDULED:
        if body.outcome == "attended":
            svc.change_status(db, lead, LeadStatus.TOURED, user)
        else:  # no-show or cancelled: back to new so the lead is not forgotten
            svc.change_status(db, lead, LeadStatus.NEW, user)
    db.commit()
    return _row(lead, detail=True)


# ---------- waitlist ----------
@router.get("/waitlist")
def get_waitlist(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    rows = db.query(WaitlistEntry).order_by(WaitlistEntry.room_id, WaitlistEntry.position)
    return [
        {"lead_id": w.lead_id, "room_id": w.room_id, "position": w.position,
         "parent_name": _get(db, w.lead_id).parent_name, "offer_sent_at": w.offer_sent_at}
        for w in rows
    ]  # fmt: skip


class WaitlistOrderIn(BaseModel):
    room_id: int
    lead_ids: list[int]


@router.put("/waitlist/order")
def reorder_waitlist(
    body: WaitlistOrderIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    try:
        waitlist.renumber(db, body.room_id, body.lead_ids)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.commit()
    return {"ok": True}


@router.post("/waitlist/{lead_id}/offer")
def offer_spot(lead_id: int, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    from ..services import notifications

    lead = _get(db, lead_id)
    entry = db.query(WaitlistEntry).filter_by(lead_id=lead.id).one_or_none()
    if entry is None or not lead.email:
        raise HTTPException(422, "family is not on the waitlist or has no email")
    try:
        notifications.enqueue(
            db, template_key="waitlist_spot_offer", language=lead.language, recipient_email=lead.email,
            recipient_name=lead.parent_name, context=followups._lead_context(db, lead, utcnow()),
            idempotency_key=f"waitlist-offer-{lead.id}-{int(utcnow().timestamp())}",
            related_type="lead", related_id=str(lead.id),
        )  # fmt: skip
    except notifications.NotificationError as exc:
        raise HTTPException(422, str(exc)) from exc
    entry.offer_sent_at = utcnow()
    db.commit()
    return {"ok": True}


# ---------- rate sheets ----------
class RateSheetIn(BaseModel):
    name: str
    start_date: dt.date
    end_date: dt.date
    body: str
    rates: dict | None = None
    discount_note: str = ""


@router.get("/rate-sheets")
def list_rate_sheets(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    return [
        {"id": r.id, "name": r.name, "start_date": r.start_date, "end_date": r.end_date,
         "body": r.body, "rates": r.rates, "discount_note": r.discount_note}
        for r in db.query(RateSheet).order_by(RateSheet.start_date.desc())
    ]  # fmt: skip


@router.post("/rate-sheets", status_code=201)
def add_rate_sheet(
    body: RateSheetIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    if body.end_date < body.start_date:
        raise HTTPException(422, "end date is before start date")
    sheet = RateSheet(**body.model_dump())
    db.add(sheet)
    db.flush()
    audit.log(db, user, "create", "rate_sheet", sheet.id, after={"name": sheet.name})
    db.commit()
    return {"id": sheet.id}


@router.put("/rate-sheets/{sheet_id}")
def update_rate_sheet(
    sheet_id: int, body: RateSheetIn, user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    sheet = db.get(RateSheet, sheet_id)
    if sheet is None:
        raise HTTPException(404, "rate sheet not found")
    if body.end_date < body.start_date:
        raise HTTPException(422, "end date is before start date")
    for k, v in body.model_dump().items():
        setattr(sheet, k, v)
    audit.log(db, user, "update", "rate_sheet", sheet.id, after={"name": sheet.name})
    db.commit()
    return {"ok": True}


# ---------- reports ----------
@router.get("/reports/leads")
def report(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    leads = db.query(Lead).filter(Lead.history_only.is_(False)).all()
    by_status = Counter(x.status for x in leads)
    by_source: dict[str, dict] = {}
    for x in leads:
        s = by_source.setdefault(x.source, {"leads": 0, "enrolled": 0})
        s["leads"] += 1
        s["enrolled"] += x.status == LeadStatus.ACTIVE
    lost = Counter(x.not_enrolled_reason for x in leads if x.status == LeadStatus.NOT_ENROLLED)
    waits = [
        (x.first_response_at - x.created_at).total_seconds() / 3600
        for x in leads if x.first_response_at
    ]  # fmt: skip
    tours = db.query(Tour).filter(Tour.outcome.in_(("attended", "no_show"))).all()
    no_shows = sum(t.outcome == "no_show" for t in tours)
    return {
        "total": len(leads),
        "by_status": dict(by_status),
        "by_source": by_source,
        "lost_reasons": {k: v for k, v in lost.items() if k},
        "conversion_rate": round(by_status[LeadStatus.ACTIVE] / len(leads), 3) if leads else None,
        "avg_hours_to_first_response": round(sum(waits) / len(waits), 1) if waits else None,
        "tour_no_show_rate": round(no_shows / len(tours), 3) if tours else None,
        "lost_reason_options": list(LOST_REASONS),
    }


@router.post("/followups/run")
def run_now(
    user: User = Depends(require_roles(Role.ADMIN, Role.DIRECTOR)), db: Session = Depends(get_db)
):
    return followups.run_followups(db)


# ---------- website tour-booking webhook ----------
DEFAULT_MAP = {"parent_name": "parent_name", "email": "email", "phone": "phone",
               "child_name": "child_name", "scheduled_at": "scheduled_at", "booking_id": "booking_id"}  # fmt: skip


@public.post("/api/webhooks/tour-booking")
async def tour_booking(
    request: Request, x_webhook_secret: str = Header(default=""), db: Session = Depends(get_db)
):
    secret = get_setting(db, "tour_webhook_secret")
    if not secret:
        raise HTTPException(503, "webhook is not configured")
    if not hmac.compare_digest(x_webhook_secret, secret):
        raise HTTPException(401, "bad secret")
    payload = await request.json()
    fmap = {**DEFAULT_MAP, **(get_setting(db, "tour_webhook_field_map") or {})}
    get = lambda key: payload.get(fmap[key])  # noqa: E731
    booking_id = get("booking_id")
    if booking_id and db.query(Tour).filter_by(external_id=str(booking_id)).first():
        return {"ok": True, "duplicate": True}
    try:
        when = dt.datetime.fromisoformat(str(get("scheduled_at")).replace("Z", "+00:00"))
    except ValueError as exc:
        raise HTTPException(422, "scheduled_at is not a valid date") from exc
    email = (get("email") or "").lower() or None
    dupes = svc.find_duplicates(db, email, get("phone"))
    if dupes:
        lead = dupes[0]
    else:
        lead = svc.create_lead(db, None, {
            "parent_name": get("parent_name") or "Website visitor", "email": email, "phone": get("phone"),
            "child_name": get("child_name"), "source": "website", "language": "en",
        })  # fmt: skip
        db.flush()
    _schedule_tour(
        db, lead, when, source="website", external_id=str(booking_id) if booking_id else None
    )
    db.commit()
    return {"ok": True, "lead_id": lead.id}
