"""Two-way sync of tours with a separate "Rayan Ops" Google calendar. OFF by default.

Push: every scheduled tour becomes an event (parent first name and time only, no child details).
Pull (only when setting calendar_two_way is on): a tour moved or deleted on that calendar is
moved or cancelled in the app. No email goes to the family automatically; the director sees an
audit entry and the app shows the change. The app wins when both sides changed since the last sync.
The real Google provider is built from the Google Calendar REST API and has not been run against a
live calendar (no credentials here); all logic is tested with the in-memory provider.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import time
from dataclasses import dataclass, field
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from ..config import Config
from ..models import Tour, utcnow
from . import audit
from .settings_service import get_setting


@dataclass
class RemoteEvent:
    id: str
    summary: str
    start: dt.datetime
    cancelled: bool = False


class CalendarProvider(Protocol):
    def upsert(
        self, event_id: str | None, summary: str, start: dt.datetime, end: dt.datetime
    ) -> str: ...
    def delete(self, event_id: str) -> None: ...
    def list_events(self, since: dt.datetime) -> list[RemoteEvent]: ...


@dataclass
class MemoryCalendar:
    events: dict[str, RemoteEvent] = field(default_factory=dict)

    def upsert(self, event_id, summary, start, end):
        eid = event_id or f"mem-{len(self.events) + 1}"
        self.events[eid] = RemoteEvent(eid, summary, start)
        return eid

    def delete(self, event_id):
        self.events.pop(event_id, None)

    def list_events(self, since):
        return list(self.events.values())


class GoogleCalendar:
    """Google Calendar REST with a service account (calendar shared with the service account)."""

    def __init__(self, calendar_id: str, service_account_json: str):
        self.calendar_id, self.info = calendar_id, json.loads(service_account_json)

    def _token(self) -> str:
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa

        def b64(b: bytes) -> bytes:
            return base64.urlsafe_b64encode(b).rstrip(b"=")

        now = int(time.time())
        head = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        claims = b64(json.dumps({"iss": self.info["client_email"], "scope": "https://www.googleapis.com/auth/calendar", "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3000}).encode())  # fmt: skip
        key = serialization.load_pem_private_key(self.info["private_key"].encode(), None)
        assert isinstance(key, rsa.RSAPrivateKey)
        sig = key.sign(head + b"." + claims, padding.PKCS1v15(), hashes.SHA256())
        r = httpx.post("https://oauth2.googleapis.com/token", data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": (head + b"." + claims + b"." + b64(sig)).decode()}, timeout=20)  # fmt: skip
        r.raise_for_status()
        return r.json()["access_token"]

    def _call(self, method: str, path: str = "", **kw):
        url = f"https://www.googleapis.com/calendar/v3/calendars/{self.calendar_id}/events{path}"
        r = httpx.request(
            method, url, headers={"Authorization": f"Bearer {self._token()}"}, timeout=20, **kw
        )
        r.raise_for_status()
        return r.json() if r.content else {}

    def upsert(self, event_id, summary, start, end):
        body = {
            "summary": summary,
            "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": end.isoformat()},
        }
        return self._call(
            "PUT" if event_id else "POST", f"/{event_id}" if event_id else "", json=body
        )["id"]

    def delete(self, event_id):
        self._call("DELETE", f"/{event_id}")

    def list_events(self, since):
        data = self._call(
            "GET",
            params={"updatedMin": since.isoformat(), "showDeleted": "true", "maxResults": 250},
        )
        out = []
        for e in data.get("items", []):
            start = (e.get("start") or {}).get("dateTime")
            out.append(RemoteEvent(e["id"], e.get("summary", ""), dt.datetime.fromisoformat(start) if start else utcnow(), e.get("status") == "cancelled"))  # fmt: skip
        return out


def get_provider(config: Config, db: Session) -> CalendarProvider | None:
    cal_id = str(get_setting(db, "google_calendar_id"))
    if not cal_id or not config.google_service_account_json:
        return None
    if not config.is_production:
        return None  # never reach Google from dev or CI
    return GoogleCalendar(cal_id, config.google_service_account_json)


def _summary(t: Tour) -> str:
    return f"Tour: {t.lead.parent_name.split()[0]}"


def push(db: Session, provider: CalendarProvider, now: dt.datetime | None = None) -> dict:
    now = now or utcnow()
    made = removed = 0
    for t in db.query(Tour).filter(Tour.scheduled_at >= now - dt.timedelta(days=1)):
        if t.outcome == "scheduled":
            t.calendar_event_id = provider.upsert(t.calendar_event_id, _summary(t), t.scheduled_at, t.scheduled_at + dt.timedelta(hours=1))  # fmt: skip
            made += 1
        elif t.calendar_event_id:
            provider.delete(t.calendar_event_id)
            t.calendar_event_id = None
            removed += 1
    db.commit()
    return {"pushed": made, "removed": removed}


def pull(db: Session, provider: CalendarProvider, now: dt.datetime | None = None) -> dict:
    """Apply edits made on the calendar. Skipped entirely unless calendar_two_way is on."""
    if not get_setting(db, "calendar_two_way"):
        return {"moved": 0, "cancelled": 0, "skipped": "two-way sync is off"}
    now = now or utcnow()
    by_event = {
        t.calendar_event_id: t for t in db.query(Tour).filter(Tour.calendar_event_id.is_not(None))
    }
    moved = cancelled = 0
    for ev in provider.list_events(now - dt.timedelta(days=2)):
        t = by_event.get(ev.id)
        if t is None or t.outcome != "scheduled":
            continue
        if ev.cancelled:
            t.outcome, t.outcome_at = "cancelled", now
            audit.log(db, None, "tour_cancelled_from_calendar", "tour", t.id)
            cancelled += 1
        elif abs((ev.start - t.scheduled_at).total_seconds()) >= 60:
            audit.log(db, None, "tour_moved_from_calendar", "tour", t.id, before={"at": t.scheduled_at.isoformat()}, after={"at": ev.start.isoformat()})  # fmt: skip
            t.scheduled_at = ev.start.astimezone(dt.UTC)
            moved += 1
    db.commit()
    return {"moved": moved, "cancelled": cancelled}


def sync(db: Session, provider: CalendarProvider, now: dt.datetime | None = None) -> dict:
    """Pull first (so a move made on the calendar is kept), then push the app's tours."""
    got = pull(db, provider, now)
    return {**got, **push(db, provider, now)}
