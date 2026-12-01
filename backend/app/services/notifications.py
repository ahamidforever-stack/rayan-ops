"""Notification engine: templates -> prepared message -> queue -> provider.

Rules enforced here (see BUILD_PROMPT.md section 4):
- a template version must be approved by the director before it can be used
- test mode redirects every message to the approved internal list
- quiet hours defer messages to the next weekday morning
- the same event never sends twice (idempotency key)
- family emails skip unsubscribed addresses and carry an unsubscribe link
- text messages are refused while the SMS switch is off
"""

import datetime as dt
import re
from dataclasses import dataclass

from itsdangerous import URLSafeSerializer
from sqlalchemy.orm import Session

from ..config import get_config
from ..models import Message, MessageTemplate, TemplateVersion, Unsubscribe, utcnow
from . import quiet_hours
from .providers import EmailProvider
from .settings_service import get_setting

ALLOWED_FIELDS = {
    "week_label",
    "shift_list",
    "requester_name",
    "colleague_name",
    "shift_description",
    "parent_name",
    "child_name",
    "tour_date",
    "missing_paperwork",
    "schedule",
    "rate_sheet",
    "staff_name",
    "director_name",
    "start_date",
    "unsubscribe_url",
    "days_waiting",
    "rate_sheet_name",
    "end_date",
    "digest",
    "training_name",
    "expires_on",
    "days_left",
    "items",
    "request_summary",
    "decision",
    "decision_note",
    "summary_date",
}
FIELD_RE = re.compile(r"\{\{\s*(\w+)\s*\}\}")
MAX_ATTEMPTS = 5


class NotificationError(Exception):
    status_code = 400


class TemplateNotFound(NotificationError):
    status_code = 404


class TemplateNotApproved(NotificationError):
    status_code = 409


class MissingMergeField(NotificationError):
    status_code = 422


class ChannelDisabled(NotificationError):
    status_code = 409


@dataclass
class Prepared:
    template_version: TemplateVersion
    channel: str
    status: str
    from_address: str
    to_addresses: list[str]
    intended_recipient: str
    recipient_name: str
    subject: str
    body: str
    send_after: dt.datetime
    test_mode: bool
    error: str | None = None


def unknown_fields(*texts: str) -> set[str]:
    found: set[str] = set()
    for t in texts:
        found |= set(FIELD_RE.findall(t))
    return found - ALLOWED_FIELDS


def render(text: str, context: dict[str, str]) -> str:
    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in context or context[name] in (None, ""):
            raise MissingMergeField(f"missing value for {{{{{name}}}}}")
        return str(context[name])

    return FIELD_RE.sub(sub, text)


def unsubscribe_url(db: Session, email: str) -> str:
    token = URLSafeSerializer(get_config().secret_key, salt="unsub").dumps(email.lower())
    return f"{get_setting(db, 'public_base_url')}/u/{token}"


def email_from_token(token: str) -> str | None:
    try:
        return URLSafeSerializer(get_config().secret_key, salt="unsub").loads(token)
    except Exception:
        return None


def _find_template(db: Session, key: str, language: str, channel: str) -> MessageTemplate:
    for lang in (language, "en"):
        t = (
            db.query(MessageTemplate)
            .filter_by(key=key, language=lang, channel=channel)
            .one_or_none()
        )
        if t:
            return t
    raise TemplateNotFound(f"no template '{key}' for {channel}")


def _needs_review(db: Session, template_key: str, body: str) -> bool:
    if template_key in (get_setting(db, "review_each_send_templates") or []):
        return True
    return bool(get_setting(db, "review_when_quoting_rates")) and "{{rate_sheet}}" in body


def prepare(
    db: Session,
    *,
    template_key: str,
    language: str,
    recipient_email: str,
    recipient_name: str,
    context: dict[str, str],
    now: dt.datetime | None = None,
    urgent: bool = False,
    channel: str = "email",
) -> Prepared:
    now = now or utcnow()
    if channel == "sms" and not (get_setting(db, "sms_enabled") and get_config().sms_enabled):
        raise ChannelDisabled("text messaging is switched off")
    tpl = _find_template(db, template_key, language, channel)
    version = tpl.current
    if not version.approved:
        raise TemplateNotApproved(f"template '{template_key}' ({tpl.language}) is not approved")

    family = tpl.audience == "family"
    if channel == "sms":
        return _prepare_sms(
            db, tpl, version, family, recipient_email, recipient_name, context, now, urgent
        )
    ctx = dict(context)
    if family:
        ctx["unsubscribe_url"] = unsubscribe_url(db, recipient_email)
    subject = render(version.subject, ctx)
    body = render(version.body, ctx)
    if family and "{{unsubscribe_url}}" not in version.body:
        body += f"\n\n--\nTo stop receiving these emails: {ctx['unsubscribe_url']}"

    from_address = get_setting(db, "sender_family" if family else "sender_staff")
    send_after = quiet_hours.next_allowed(db, now, urgent)
    test_mode = bool(get_setting(db, "test_mode"))
    status, error = "queued", None
    to = [recipient_email]
    if family and db.query(Unsubscribe).filter_by(email=recipient_email.lower()).first():
        status, error = "skipped", "recipient unsubscribed"
    elif test_mode:
        to = list(get_setting(db, "test_mode_recipients"))
        subject = f"[TEST for {recipient_email}] {subject}"
        if not to:
            status, error = "held", "test mode is on and no test recipients are set"
    if status == "queued" and _needs_review(db, template_key, version.body):
        status, error = "needs_review", "waiting for the director to read and release it"
    return Prepared(
        version, channel, status, from_address, to, recipient_email, recipient_name,
        subject, body, send_after, test_mode, error,
    )  # fmt: skip


def _prepare_sms(db, tpl, version, family, phone, name, context, now, urgent) -> Prepared:
    """Text messages: needs a recorded opt-in; plain body; test mode sends to the test numbers only."""
    from . import sms

    body = render(version.body, dict(context))
    footer = str(get_setting(db, "sms_footer"))
    if family and footer.strip() and footer.strip() not in body:
        body += footer
    number = sms.normalize(phone)
    test_mode = bool(get_setting(db, "test_mode"))
    status, error = "queued", None
    to = [number or phone]
    if number is None:
        status, error = "skipped", "that is not a usable phone number"
    elif not sms.has_consent(db, number):
        status, error = "skipped", "no recorded text opt-in (or the person replied STOP)"
    elif test_mode:
        to = [
            n for n in (sms.normalize(x) for x in get_setting(db, "test_mode_sms_recipients")) if n
        ]
        body = f"[TEST for {number}] {body}"
        if not to:
            status, error = "held", "test mode is on and no test phone numbers are set"
    if status == "queued" and _needs_review(db, tpl.key, version.body):
        status, error = "needs_review", "waiting for the director to read and release it"
    return Prepared(
        version, "sms", status, str(get_setting(db, "sms_from_number")), to, number or phone, name,
        "", body, quiet_hours.next_allowed(db, now, urgent), test_mode, error,
    )  # fmt: skip


def dry_run(db: Session, **kwargs) -> Prepared:
    """Exactly what would be sent, without saving anything."""
    return prepare(db, **kwargs)


def enqueue(
    db: Session,
    *,
    idempotency_key: str | None = None,
    related_type: str | None = None,
    related_id: str | None = None,
    attachments: list | None = None,
    **kwargs,
) -> Message:
    if idempotency_key:
        existing = db.query(Message).filter_by(idempotency_key=idempotency_key).one_or_none()
        if existing:
            return existing
    p = prepare(db, **kwargs)
    msg = Message(
        template_version_id=p.template_version.id,
        channel=p.channel,
        status=p.status,
        from_address=p.from_address,
        to_addresses=p.to_addresses,
        intended_recipient=p.intended_recipient,
        recipient_name=p.recipient_name,
        subject=p.subject,
        body=p.body,
        send_after=p.send_after,
        error=p.error,
        idempotency_key=idempotency_key,
        related_type=related_type,
        related_id=related_id,
        test_mode=p.test_mode,
        attachments=attachments,
    )
    db.add(msg)
    db.commit()
    return msg


def process_queue(db: Session, provider: EmailProvider, now: dt.datetime | None = None, sms_provider=None) -> int:  # fmt: skip
    """Send due messages, oldest first, up to the per-run rate limit. Returns number sent.

    Texts are only sent when an sms provider is given (it is, only when texting is switched on);
    otherwise they stay queued.
    """
    now = now or utcnow()
    limit = int(get_setting(db, "max_messages_per_run"))
    due = (
        db.query(Message)
        .filter(Message.status == "queued", Message.send_after <= now)
        .order_by(Message.send_after, Message.id)
        .limit(limit)
        .all()
    )
    sent = 0
    for m in due:
        if m.channel == "sms":
            from . import sms

            if sms_provider is None:
                continue
            if not sms.recheck_before_send(db, m, now):
                db.commit()
                continue
        try:
            m.provider_id = (sms_provider if m.channel == "sms" else provider).send(m)
            m.status, m.sent_at, m.error = "sent", now, None
            sent += 1
        except Exception as exc:  # provider failures must never stop the run
            m.attempts += 1
            m.error = str(exc)[:500]
            if m.attempts >= MAX_ATTEMPTS:
                m.status = "failed"
            else:
                m.send_after = now + dt.timedelta(minutes=2**m.attempts)
        db.commit()
    return sent
