"""Text messages. Built, tested and OFF (SMS_ENABLED=false and the sms_enabled setting).

Rules this module enforces (BUILD_PROMPT.md section 4):
- no text without a recorded opt-in (who, when, how, the exact wording agreed to)
- STOP (and its synonyms) always opts the number out at once, even while texting is switched off
- START opts back in, HELP gets the help text
- quiet hours, template approval and test mode apply exactly as for email
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from ..config import Config
from ..models import Message, SmsConsent, utcnow
from .providers import ProviderError, SMSDisabled
from .settings_service import get_setting

log = logging.getLogger("rayan.sms")
STOP_WORDS = {"stop", "stopall", "unsubscribe", "cancel", "end", "quit"}
START_WORDS = {"start", "unstop", "yes"}
SOURCES = ("signed_form", "website_form", "verbal_logged", "reply_start")


def normalize(phone: str | None) -> str | None:
    """Digits only; a 10-digit US/Canada number gets the leading 1. None when it cannot be a phone."""
    digits = "".join(c for c in (phone or "") if c.isdigit())
    if len(digits) == 10:
        digits = "1" + digits
    return digits if 8 <= len(digits) <= 15 else None


def consent_for(db: Session, phone: str | None) -> SmsConsent | None:
    n = normalize(phone)
    return db.query(SmsConsent).filter_by(phone=n).one_or_none() if n else None


def has_consent(db: Session, phone: str | None) -> bool:
    c = consent_for(db, phone)
    return c is not None and c.opted_out_at is None


def record_opt_in(db: Session, phone: str, source: str, wording: str, name: str = "", lead_id: int | None = None, user_id: int | None = None, recorded_by_id: int | None = None) -> SmsConsent:  # fmt: skip
    n = normalize(phone)
    if n is None:
        raise ValueError("that does not look like a phone number")
    if source not in SOURCES:
        raise ValueError(f"source must be one of {', '.join(SOURCES)}")
    if len(wording.strip()) < 10:
        raise ValueError("record the wording the person agreed to")
    c = consent_for(db, n)
    if c is None:
        c = SmsConsent(phone=n)
        db.add(c)
    c.name, c.source, c.wording = name or c.name, source, wording.strip()[:500]
    c.lead_id, c.user_id, c.recorded_by_id = (
        lead_id or c.lead_id,
        user_id or c.user_id,
        recorded_by_id,
    )
    c.opted_in_at, c.opted_out_at = utcnow(), None
    db.flush()
    return c


def opt_out(db: Session, phone: str) -> SmsConsent | None:
    c = consent_for(db, phone)
    if c is not None and c.opted_out_at is None:
        c.opted_out_at = utcnow()
    return c


def handle_inbound(db: Session, sender: str, body: str) -> dict:
    """A reply from a family. Returns what was done and the one reply (if any) to send back."""
    word = (body or "").strip().lower().strip(".!")
    if word in STOP_WORDS:
        opt_out(db, sender)
        db.commit()
        return {
            "action": "opted_out",
            "reply": "You will not get any more texts from Rayan Academy. Reply START to resume.",
        }
    if word in START_WORDS:
        c = consent_for(db, sender)
        if c is None:
            return {
                "action": "ignored",
                "reply": None,
            }  # never opted in through us: staff must record consent first
        c.opted_out_at = None
        c.opted_in_at = utcnow()
        c.source = "reply_start"
        c.wording = "Replied START to a Rayan Academy text"
        db.commit()
        return {"action": "opted_in", "reply": "You are subscribed again. Reply STOP to stop."}
    if word == "help":
        return {"action": "help", "reply": str(get_setting(db, "sms_help_text"))}
    return {
        "action": "ignored",
        "reply": None,
    }  # an ordinary reply: staff read it in their own inbox


# ---------------------------------------------------------------- providers
class SMSProvider(Protocol):
    def send(self, message: Message) -> str: ...


@dataclass
class MemorySMS:
    sent: list[Message] = field(default_factory=list)

    def send(self, message: Message) -> str:
        self.sent.append(message)
        return f"sms-memory-{message.id}"


class ConsoleSMS:
    def send(self, message: Message) -> str:
        log.info("SMS to=%s body=%s", message.to_addresses, message.body)
        return f"sms-console-{message.id}"


class TwilioSMS:
    """Twilio's REST API. Only used in production once texting has been approved."""

    def __init__(self, sid: str, token: str, from_number: str):
        self.sid, self.token, self.from_number = sid, token, from_number

    def send(self, message: Message) -> str:
        resp = httpx.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/Messages.json",
            auth=(self.sid, self.token),
            data={
                "From": self.from_number,
                "To": "+" + message.to_addresses[0].lstrip("+"),
                "Body": message.body,
            },
            timeout=20,
        )
        if resp.status_code >= 300:
            raise ProviderError(f"twilio {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("sid", "")


def get_sms_provider(config: Config, db: Session) -> SMSProvider:
    if not (config.sms_enabled and get_setting(db, "sms_enabled")):
        raise SMSDisabled("text messaging is switched off")
    if config.sms_provider == "memory":
        return MemorySMS()
    if config.sms_provider == "twilio":
        if not config.is_production:
            raise ProviderError("real text providers are disabled outside production")
        if not (config.twilio_account_sid and config.twilio_auth_token):
            raise ProviderError("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN are not set")
        number = str(get_setting(db, "sms_from_number"))
        if not number:
            raise ProviderError("set sms_from_number in Settings")
        return TwilioSMS(config.twilio_account_sid, config.twilio_auth_token, number)
    return ConsoleSMS()


def recheck_before_send(db: Session, message: Message, now: dt.datetime) -> bool:
    """False (and the message is marked skipped) when the person opted out after it was queued."""
    if message.test_mode:
        return True
    if has_consent(db, message.intended_recipient):
        return True
    message.status, message.error = "skipped", "recipient opted out or has no recorded opt-in"
    return False
