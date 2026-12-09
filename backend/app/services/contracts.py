"""Enrollment agreements with built-in e-signature.

How a signature is made trustworthy: the text is frozen when sent and its SHA-256 is stored;
each signer sees an electronic-records disclosure and agrees to it, types their name, ticks
"I agree" and re-enters their password; the time, network address and browser are recorded;
a signed copy (PDF) shows all of this. This follows the ordinary U.S. e-signature rules
(ESIGN and UETA) but is not legal advice: have your attorney review the wording."""

import datetime as dt
import hashlib
import io
import re
from xml.sax.saxutils import escape

from sqlalchemy.orm import Session

from ..models import (
    Child,
    ChildBilling,
    Contract,
    ContractSigner,
    ContractTemplate,
    Guardian,
    User,
)
from . import families, notifications
from . import timeclock as tc
from .settings_service import get_setting

ESIGN_DISCLOSURE = (
    "Agreeing to use electronic records and signatures. By continuing you agree that: (1) you "
    "are willing to receive this agreement and related notices electronically and to sign it "
    "electronically; (2) your typed name and the box you tick are your legal signature, with "
    "the same effect as a handwritten signature; (3) you may ask the front desk for a paper "
    "copy at any time at no cost, and you may choose to sign on paper instead; (4) you may "
    "withdraw this consent before signing by choosing not to sign; (5) you need a device with "
    "an internet browser to read and keep your copy. We record the time, your network address "
    "and browser when you sign."
)
CONSENT_HASH = hashlib.sha256(ESIGN_DISCLOSURE.encode()).hexdigest()

FIELDS = {
    "center_name", "director_name", "child_name", "child_dob", "parent_names", "start_date",
    "schedule", "weekly_tuition", "family_portion", "state_portion", "payer", "today",
}  # fmt: skip
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
OPEN = ("draft", "sent", "signed")

SAMPLE_BODY = """ENROLLMENT AGREEMENT (SAMPLE WORDING - HAVE YOUR ATTORNEY REVIEW BEFORE USE)

This agreement is between {{center_name}} ("the Center") and {{parent_names}} ("the Family") for the care of {{child_name}} (born {{child_dob}}).

1. Start date. Care begins on {{start_date}}.

2. Schedule. {{child_name}} is enrolled for: {{schedule}}.

3. Tuition. Weekly tuition is {{weekly_tuition}} (paid by {{payer}}; family portion {{family_portion}} and state portion {{state_portion}}). Tuition is due as stated on each invoice.

4. Health and safety. The Family will keep health, immunization and emergency information up to date in the family portal, and will tell the Center about any change in who may pick up {{child_name}}.

5. Pickup. Only people listed by the Family as authorized may collect {{child_name}}. Photo identification may be asked for.

6. Ending care. Either side may end this agreement by giving written notice as described in the family handbook.

7. Electronic signature. The Family agrees to sign this agreement electronically.

Signed on behalf of the Center by {{director_name}}.
"""


class ContractError(Exception):
    """A problem the person can fix; the message is safe to show."""


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


# ---------- templates ----------
def unknown_fields(body: str) -> set[str]:
    return set(re.findall(r"\{\{\s*(\w+)\s*\}\}", body)) - FIELDS


def save_template(db: Session, tpl: ContractTemplate | None, user: User, name: str, language: str, body: str, active: bool) -> ContractTemplate:  # fmt: skip
    if not name.strip() or len(body.strip()) < 20:
        raise ContractError("a template needs a name and its wording")
    if language not in ("en", "es", "ar"):
        raise ContractError("choose English, Spanish or Arabic")
    bad = unknown_fields(body)
    if bad:
        raise ContractError(f"unknown merge fields: {', '.join(sorted(bad))}")
    clash = db.query(ContractTemplate).filter(ContractTemplate.name == name.strip())
    if tpl is not None:
        clash = clash.filter(ContractTemplate.id != tpl.id)
    if clash.first():
        raise ContractError("that name is already used")
    if tpl is None:
        tpl = ContractTemplate(name=name.strip(), language=language, body=body, active=active, updated_by_id=user.id)  # fmt: skip
        db.add(tpl)
    else:
        if tpl.body != body or tpl.language != language:
            tpl.approved_at, tpl.approved_by_id = None, None  # new wording needs a new approval
        tpl.name, tpl.language, tpl.body, tpl.active, tpl.updated_by_id = name.strip(), language, body, active, user.id  # fmt: skip
    db.flush()
    return tpl


def approve_template(tpl: ContractTemplate, user: User, now: dt.datetime) -> None:
    tpl.approved_at, tpl.approved_by_id = now, user.id


def seed_sample_template(db: Session) -> None:
    if db.query(ContractTemplate).count():
        return
    db.add(ContractTemplate(name="Enrollment agreement (sample wording)", language="en", body=SAMPLE_BODY, active=True))  # fmt: skip
    db.flush()


# ---------- building a contract ----------
def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def billing_on(db: Session, child_id: int, day: dt.date) -> ChildBilling | None:
    return (
        db.query(ChildBilling)
        .filter(
            ChildBilling.child_id == child_id,
            ChildBilling.voided.is_(False),
            ChildBilling.effective_from <= day,
        )  # fmt: skip
        .order_by(ChildBilling.effective_from.desc(), ChildBilling.id.desc())
        .first()
    )


def schedule_text(child: Child) -> str:
    if not child.slots:
        return "(no weekly schedule set)"

    def t(x: dt.time) -> str:
        return x.strftime("%I:%M %p").lstrip("0")

    return "; ".join(f"{DAYS[s.weekday]} {t(s.start_time)} to {t(s.end_time)}" for s in child.slots)


def render(db: Session, body: str, child: Child, parents: list[str], start: dt.date | None, today: dt.date) -> str:  # fmt: skip
    used = set(re.findall(r"\{\{\s*(\w+)\s*\}\}", body))
    bad = used - FIELDS
    if bad:
        raise ContractError(f"unknown merge fields: {', '.join(sorted(bad))}")
    values: dict[str, str] = {
        "center_name": str(get_setting(db, "center_legal_name")),
        "director_name": str(get_setting(db, "director_display_name")),
        "child_name": child.name, "child_dob": child.dob.strftime("%B %d, %Y"),
        "parent_names": " and ".join(parents), "schedule": schedule_text(child),
        "today": today.strftime("%B %d, %Y"),
    }  # fmt: skip
    if "start_date" in used:
        if start is None:
            raise ContractError("choose the start date")
        values["start_date"] = start.strftime("%B %d, %Y")
    if used & {"weekly_tuition", "family_portion", "state_portion", "payer"}:
        b = billing_on(db, child.id, start or today)
        if b is None:
            raise ContractError("enter this child's tuition under Finance first")
        values.update(
            weekly_tuition=money(b.state_weekly_cents + b.parent_weekly_cents),
            family_portion=money(b.parent_weekly_cents), state_portion=money(b.state_weekly_cents),
            payer="Child Care Assistance (CCA)" if b.payer == "cca" else "the Family (private pay)",
        )  # fmt: skip
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values[m.group(1)], body)


def _signer_guardians(db: Session, child: Child, guardian_ids: list[int]) -> list[Guardian]:
    if not guardian_ids:
        raise ContractError("choose who must sign")
    linked = {g.id: g for g in families.guardians_of(db, child)}
    out = []
    for gid in dict.fromkeys(guardian_ids):
        g = linked.get(gid)
        if g is None:
            raise ContractError("a chosen parent is not linked to this child")
        if not g.user_id:
            raise ContractError(f"{g.name} needs a portal login first (Families tab)")
        out.append(g)
    return out


def create(
    db: Session, user: User, now: dt.datetime, child: Child, tpl: ContractTemplate,
    guardian_ids: list[int], start: dt.date | None, title: str | None,
) -> Contract:  # fmt: skip
    if not child.active:
        raise ContractError("this child is not enrolled")
    if tpl.approved_at is None or not tpl.active:
        raise ContractError("this template has not been approved by the director")
    if db.query(Contract).filter(Contract.child_id == child.id, Contract.status.in_(OPEN)).first():
        raise ContractError("this child already has an agreement in progress; void it first")
    gs = _signer_guardians(db, child, guardian_ids)
    body = render(db, tpl.body, child, [g.name for g in gs], start, tc.local_date(db, now))
    c = Contract(
        child_id=child.id, template_id=tpl.id, title=(title or tpl.name).strip()[:200],
        language=tpl.language, body=body, start_date=start, created_by_id=user.id,
    )  # fmt: skip
    for g in gs:
        c.signers.append(ContractSigner(guardian_id=g.id, display_name=g.name))
    c.signers.append(ContractSigner(is_center=True, display_name="Center representative"))
    db.add(c)
    db.flush()
    return c


def edit_draft(c: Contract, title: str | None, body: str | None) -> None:
    if c.status != "draft":
        raise ContractError("only a draft can be edited; void it and make a new one")
    if title is not None:
        c.title = title.strip()[:200] or c.title
    if body is not None:
        if len(body.strip()) < 20:
            raise ContractError("the agreement needs its wording")
        c.body = body


# ---------- lifecycle ----------
def expired(c: Contract, now: dt.datetime) -> bool:
    return c.status == "sent" and c.expires_at is not None and c.expires_at < now


def shown_status(c: Contract, now: dt.datetime) -> str:
    return "expired" if expired(c, now) else c.status


def send(db: Session, c: Contract, user: User, now: dt.datetime, *, resend: bool = False) -> bool:
    if c.status not in ("draft", "sent") or (c.status == "sent" and not resend):
        raise ContractError("this agreement was already sent")
    child = db.get(Child, c.child_id)
    assert child is not None
    if c.status == "draft":
        _signer_guardians(db, child, [s.guardian_id for s in c.signers if s.guardian_id])
        c.body_hash = sha(c.body)
        c.status, c.sent_at = "sent", now
    days = int(get_setting(db, "contract_expiry_days") or 14)
    c.expires_at = now + dt.timedelta(days=days)
    queued = False
    for s in c.signers:
        if s.status != "pending" or s.is_center or s.guardian_id is None:
            continue
        g = db.get(Guardian, s.guardian_id)
        if g is None or not g.email:
            continue
        try:
            notifications.enqueue(
                db, template_key="parent_contract_ready", language=g.language,
                recipient_email=g.email, recipient_name=g.name,
                context={"parent_name": g.name, "child_name": child.name,
                         "director_name": str(get_setting(db, "director_display_name"))},
                now=now, idempotency_key=f"contract-{c.id}-{g.id}-{tc.local_date(db, now).isoformat()}",
                related_type="contract", related_id=str(c.id),
            )  # fmt: skip
            queued = True
        except notifications.NotificationError:
            continue
    return queued


def _check_frozen(c: Contract) -> None:
    if c.body_hash is None or sha(c.body) != c.body_hash:
        raise ContractError("this agreement's text no longer matches what was sent; please contact the office")  # fmt: skip


def my_signer(c: Contract, user: User, db: Session) -> ContractSigner | None:
    g = families.guardian_for(db, user)
    if g is None:
        return None
    return next((s for s in c.signers if s.guardian_id == g.id), None)


def sign(
    db: Session, c: Contract, user: User, now: dt.datetime, typed_name: str, agree: bool,
    consent: bool, ip: str | None, ua: str | None,
) -> Contract:  # fmt: skip
    s = my_signer(c, user, db)
    if s is None:
        raise ContractError("not found")
    if expired(c, now):
        raise ContractError("this agreement has expired; please ask the office to send a new one")
    if c.status != "sent":
        raise ContractError("this agreement is not open for signing")
    if s.status != "pending":
        raise ContractError("you have already responded")
    if not consent:
        raise ContractError("please agree to use electronic records and signatures")
    if not agree:
        raise ContractError("tick the box to say you agree to this agreement")
    name = " ".join(typed_name.split())
    if len(name) < 3:
        raise ContractError("type your full name")
    _check_frozen(c)
    s.status, s.typed_name, s.signed_at, s.consent_at, s.consent_hash = "signed", name, now, now, CONSENT_HASH  # fmt: skip
    s.user_id, s.ip_address, s.user_agent = user.id, (ip or "")[:64] or None, (ua or "")[:300] or None  # fmt: skip
    if all(x.status == "signed" for x in c.signers if not x.is_center):
        c.status, c.family_signed_at = "signed", now
    return c


def decline(c: Contract, db: Session, user: User, now: dt.datetime, reason: str) -> None:
    s = my_signer(c, user, db)
    if s is None:
        raise ContractError("not found")
    if c.status != "sent" or s.status != "pending":
        raise ContractError("this agreement is not open")
    if len(reason.strip()) < 3:
        raise ContractError("please say why, so the office can help")
    s.status, s.decline_reason, s.signed_at, s.user_id = "declined", reason.strip(), now, user.id
    c.status = "declined"


def countersign(c: Contract, user: User, now: dt.datetime, typed_name: str, ip: str | None, ua: str | None) -> None:  # fmt: skip
    if c.status != "signed":
        raise ContractError("the family must sign first")
    s = next(x for x in c.signers if x.is_center)
    if s.status != "pending":
        raise ContractError("already signed")
    name = " ".join(typed_name.split())
    if len(name) < 3:
        raise ContractError("type your full name")
    _check_frozen(c)
    s.status, s.typed_name, s.signed_at, s.consent_at, s.consent_hash = "signed", name, now, now, CONSENT_HASH  # fmt: skip
    s.user_id, s.display_name = user.id, f"{name} for the Center"
    s.ip_address, s.user_agent = (ip or "")[:64] or None, (ua or "")[:300] or None
    c.status, c.executed_at = "executed", now


def void(c: Contract, user: User, now: dt.datetime, reason: str) -> None:
    if c.status == "void":
        raise ContractError("already void")
    if len(reason.strip()) < 3:
        raise ContractError("say why it is being voided")
    c.status, c.void_reason, c.voided_by_id, c.voided_at = "void", reason.strip(), user.id, now


def verify(c: Contract) -> dict:
    ok = c.body_hash is not None and sha(c.body) == c.body_hash
    return {"stored_hash": c.body_hash, "current_hash": sha(c.body), "matches": ok}


# ---------- views ----------
def signer_dict(s: ContractSigner, *, staff: bool) -> dict:
    d = {
        "id": s.id, "name": s.display_name, "is_center": s.is_center, "status": s.status,
        "signed_at": s.signed_at, "typed_name": s.typed_name,
    }  # fmt: skip
    if staff:
        d |= {"ip_address": s.ip_address, "user_agent": s.user_agent, "decline_reason": s.decline_reason, "consent_at": s.consent_at}  # fmt: skip
    return d


def row(db: Session, c: Contract, now: dt.datetime, *, body: bool = False) -> dict:
    child = db.get(Child, c.child_id)
    d = {
        "id": c.id, "child_id": c.child_id, "child": child.name if child else "", "title": c.title,
        "language": c.language, "status": shown_status(c, now), "start_date": c.start_date,
        "sent_at": c.sent_at, "expires_at": c.expires_at, "family_signed_at": c.family_signed_at,
        "executed_at": c.executed_at, "void_reason": c.void_reason,
        "needs_countersign": c.status == "signed",
        "signers": [signer_dict(s, staff=True) for s in c.signers],
    }  # fmt: skip
    if body:
        d["body"] = c.body
    return d


def parent_row(c: Contract, mine: ContractSigner, now: dt.datetime, *, body: bool = False) -> dict:
    d = {
        "id": c.id, "title": c.title, "language": c.language, "status": shown_status(c, now),
        "expires_at": c.expires_at, "my_status": mine.status,
        "signers": [signer_dict(s, staff=False) for s in c.signers],
        "executed_at": c.executed_at,
    }  # fmt: skip
    if body:
        d["body"] = c.body
        d["disclosure"] = ESIGN_DISCLOSURE
    return d


# ---------- PDF ----------
def _latin(text: str) -> bool:
    return all(ord(ch) < 0x250 or ch in "–—‘’“”•" for ch in text)


def pdf(db: Session, c: Contract, now: dt.datetime) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if not _latin(c.body) or not all(_latin(s.display_name + (s.typed_name or "")) for s in c.signers):  # fmt: skip
        raise ContractError("a PDF copy cannot show this language yet; use the on-screen copy")
    zone = tc.tz(db)

    def local(when: dt.datetime | None) -> str:
        return when.astimezone(zone).strftime("%b %d, %Y %I:%M %p %Z") if when else ""

    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["Normal"], fontSize=8, leading=10)
    body_style = ParagraphStyle("b", parent=ss["Normal"], fontSize=10, leading=14, spaceAfter=6)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=c.title, leftMargin=inch, rightMargin=inch, topMargin=inch, bottomMargin=inch)  # fmt: skip
    story: list = [Paragraph(escape(c.title), ss["Title"])]
    if c.status != "executed":
        story.append(
            Paragraph(
                f"<b>NOT FULLY SIGNED (status: {escape(shown_status(c, now))})</b>", ss["Normal"]
            )
        )
        story.append(Spacer(1, 8))
    for para in re.split(r"\n\s*\n", c.body.strip()):
        story.append(Paragraph(escape(para).replace("\n", "<br/>"), body_style))
    story += [Spacer(1, 14), Paragraph("<b>Signatures</b>", ss["Heading3"])]
    rows = [["Signer", "Typed name", "Status", "Signed", "Network address"]]
    for s in c.signers:
        rows.append([Paragraph(escape(s.display_name), small), Paragraph(escape(s.typed_name or ""), small), s.status, Paragraph(local(s.signed_at), small), s.ip_address or ""])  # fmt: skip
    t = Table(rows, colWidths=[1.5 * inch, 1.4 * inch, 0.8 * inch, 1.5 * inch, 1.0 * inch])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8), ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke)]))  # fmt: skip
    story += [t, Spacer(1, 14), Paragraph("<b>Signing record</b>", ss["Heading3"])]
    cert = [
        f"Agreement number: {c.id}",
        f"Text fingerprint (SHA-256): {c.body_hash or sha(c.body)}",
        f"Sent: {local(c.sent_at)}", f"Signed by family: {local(c.family_signed_at)}",
        f"Completed: {local(c.executed_at)}",
        "Each signer agreed to use electronic records and signatures before signing, typed their name, "
        "ticked the agreement box and confirmed with their password. The fingerprint above changes if "
        "even one character of the text is changed.",
    ]  # fmt: skip
    story += [Paragraph(escape(x), small) for x in cert]
    doc.build(story)
    return buf.getvalue()
