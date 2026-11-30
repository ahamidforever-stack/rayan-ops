"""Templates (with director approval), dry run, message log, queue processing, unsubscribe."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import require_roles
from ..models import Message, MessageTemplate, Role, TemplateVersion, Unsubscribe, User, utcnow
from ..services import audit, notifications, quiet_hours
from ..services.providers import get_provider

router = APIRouter(prefix="/api", tags=["messaging"])
public = APIRouter(tags=["public"])

MANAGERS = require_roles(*Role.MANAGERS)
DIRECTOR_ONLY = require_roles(Role.DIRECTOR)
ADMIN = require_roles(Role.ADMIN)
LANGS = {"en", "es", "ar"}


class TemplateIn(BaseModel):
    key: str
    language: str
    channel: str = "email"
    audience: str = "family"
    subject: str
    body: str


class TemplateEdit(BaseModel):
    subject: str
    body: str


def _check_text(subject: str, body: str) -> None:
    bad = notifications.unknown_fields(subject, body)
    if bad:
        raise HTTPException(
            422, f"unknown merge fields: {', '.join(sorted(bad))}. "
            f"Allowed: {', '.join(sorted(notifications.ALLOWED_FIELDS))}"
        )  # fmt: skip


def _out(t: MessageTemplate) -> dict:
    v = t.current
    return {
        "id": t.id, "key": t.key, "language": t.language, "channel": t.channel,
        "audience": t.audience, "version": v.version, "subject": v.subject, "body": v.body,
        "approved": v.approved,
        "approved_at": v.approved_at.isoformat() if v.approved_at else None,
        "approved_by_id": v.approved_by_id,
    }  # fmt: skip


@router.get("/templates")
def list_templates(db: Session = Depends(get_db), _: User = Depends(MANAGERS)):
    return [
        _out(t)
        for t in db.query(MessageTemplate).order_by(MessageTemplate.key, MessageTemplate.language)
    ]


@router.post("/templates", status_code=201)
def create_template(
    body: TemplateIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
):
    if body.language not in LANGS or body.channel not in {"email", "sms"}:
        raise HTTPException(422, "language must be en, es or ar; channel email or sms")
    _check_text(body.subject, body.body)
    if (
        db.query(MessageTemplate)
        .filter_by(key=body.key, language=body.language, channel=body.channel)
        .first()
    ):
        raise HTTPException(409, "that template already exists; edit it instead")
    t = MessageTemplate(
        key=body.key, language=body.language, channel=body.channel, audience=body.audience
    )
    db.add(t)
    db.flush()
    db.add(TemplateVersion(template_id=t.id, version=1, subject=body.subject,
                           body=body.body, created_by_id=actor.id))  # fmt: skip
    db.flush()
    db.refresh(t)
    audit.log(db, actor, "create", "template", t.id, after=_out(t))
    db.commit()
    return _out(t)


@router.put("/templates/{tid}")
def edit_template(
    tid: int, body: TemplateEdit, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
):
    """Any edit makes a new version, which is unapproved until the director approves it."""
    t = db.get(MessageTemplate, tid)
    if not t:
        raise HTTPException(404, "no such template")
    _check_text(body.subject, body.body)
    before = _out(t)
    t.current_version += 1
    db.add(TemplateVersion(template_id=t.id, version=t.current_version, subject=body.subject,
                           body=body.body, created_by_id=actor.id))  # fmt: skip
    db.flush()
    db.refresh(t)
    audit.log(db, actor, "edit", "template", t.id, before, _out(t))
    db.commit()
    return _out(t)


@router.post("/templates/{tid}/approve")
def approve_template(tid: int, db: Session = Depends(get_db), actor: User = Depends(DIRECTOR_ONLY)):
    t = db.get(MessageTemplate, tid)
    if not t:
        raise HTTPException(404, "no such template")
    v = t.current
    v.approved_by_id, v.approved_at = actor.id, utcnow()
    audit.log(db, actor, "approve", "template", t.id, after={"version": v.version})
    db.commit()
    return _out(t)


class PreviewIn(BaseModel):
    recipient_email: EmailStr = "parent@example.com"  # type: ignore[assignment]
    recipient_name: str = "Sample Parent"
    context: dict[str, str] = {}
    urgent: bool = False
    now: dt.datetime | None = None


@router.post("/templates/{tid}/dry-run")
def dry_run(tid: int, body: PreviewIn, db: Session = Depends(get_db), _: User = Depends(MANAGERS)):
    """Shows exactly what would go out (after test mode and quiet hours). Saves nothing."""
    t = db.get(MessageTemplate, tid)
    if not t:
        raise HTTPException(404, "no such template")
    try:
        p = notifications.dry_run(
            db, template_key=t.key, language=t.language, channel=t.channel,
            recipient_email=body.recipient_email, recipient_name=body.recipient_name,
            context=body.context, urgent=body.urgent, now=body.now,
        )  # fmt: skip
    except notifications.NotificationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return {
        "status": p.status, "from": p.from_address, "to": p.to_addresses,
        "intended_recipient": p.intended_recipient, "subject": p.subject, "body": p.body,
        "send_after": p.send_after.isoformat(), "test_mode": p.test_mode, "note": p.error,
        "rtl": t.language == "ar",
    }  # fmt: skip


@router.get("/messages")
def message_log(
    status: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(MANAGERS),
):
    q = db.query(Message).order_by(Message.id.desc())
    if status:
        q = q.filter_by(status=status)
    return [
        {"id": m.id, "status": m.status, "channel": m.channel, "to": m.to_addresses,
         "intended_recipient": m.intended_recipient, "subject": m.subject,
         "send_after": m.send_after.isoformat(),
         "sent_at": m.sent_at.isoformat() if m.sent_at else None,
         "test_mode": m.test_mode, "error": m.error,
         "related_type": m.related_type, "related_id": m.related_id}
        for m in q.limit(min(limit, 500))
    ]  # fmt: skip


@router.get("/messages/{mid}")
def message_detail(mid: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)):
    m = db.get(Message, mid)
    if m is None:
        raise HTTPException(404, "message not found")
    return {"id": m.id, "status": m.status, "to": m.to_addresses, "intended_recipient": m.intended_recipient,
            "subject": m.subject, "body": m.body, "test_mode": m.test_mode, "error": m.error}  # fmt: skip


@router.post("/messages/{mid}/release")
def release_message(mid: int, db: Session = Depends(get_db), actor: User = Depends(DIRECTOR_ONLY)):
    m = db.get(Message, mid)
    if m is None or m.status != "needs_review":
        raise HTTPException(409, "this message is not waiting for review")
    m.status, m.error = "queued", None
    m.send_after = quiet_hours.next_allowed(db, utcnow(), False)
    audit.log(db, actor, "release", "message", m.id, after={"subject": m.subject})
    db.commit()
    return {"id": m.id, "status": m.status}


@router.post("/messages/{mid}/discard")
def discard_message(mid: int, db: Session = Depends(get_db), actor: User = Depends(DIRECTOR_ONLY)):
    m = db.get(Message, mid)
    if m is None or m.status != "needs_review":
        raise HTTPException(409, "this message is not waiting for review")
    m.status, m.error = "skipped", "discarded by the director"
    audit.log(db, actor, "discard", "message", m.id, after={"subject": m.subject})
    db.commit()
    return {"id": m.id, "status": m.status}


@router.post("/messages/process")
def process_now(db: Session = Depends(get_db), _: User = Depends(ADMIN)):
    try:
        provider = get_provider(get_config())
    except Exception as exc:
        raise HTTPException(409, str(exc)) from exc
    return {"sent": notifications.process_queue(db, provider)}


@public.get("/u/{token}", response_class=HTMLResponse)
def unsubscribe(token: str, db: Session = Depends(get_db)):
    email = notifications.email_from_token(token)
    if not email:
        raise HTTPException(404, "link not valid")
    if not db.query(Unsubscribe).filter_by(email=email).first():
        db.add(Unsubscribe(email=email))
        db.commit()
    return "<p>You are unsubscribed from Rayan Academy emails.</p>"
