"""App notifications (Web Push) for parents.

Rules:
- Text is generic. No child name, no amounts, no message words ever leave the building in a
  notification; details show only after the parent opens the app and is signed in.
- Notifications are queued in the same transaction as the event and sent by the worker, so a slow
  phone service never slows a check-in. They go out within about a minute.
- Nothing goes out while the setting `push_enabled` is off or `test_mode` is on (the queue records
  them as "held"). Quiet hours hold everything except urgent closure notices.
- Closure notices cannot be turned off by a parent. Everything else can.
- A phone that has gone away (the service says gone) is forgotten automatically.
"""

import datetime as dt
import json
from typing import Protocol

from sqlalchemy.orm import Session

from ..config import Config
from ..models import Child, Guardian, PushMessage, PushPref, PushSubscription, utcnow
from . import families, quiet_hours
from .settings_service import get_setting

KINDS: dict[str, tuple[str, str, str]] = {
    # kind: (label for the parent, notification text, screen to open)
    "checkin": ("Check-in and check-out", "There is a new check-in or check-out update.", "today"),
    "message": ("New messages from teachers", "You have a new message.", "messages"),
    "update": ("Daily updates and photos", "There is a new update for your family.", "today"),
    "announcement": ("News from the center", "There is news from the center.", "today"),
    "invoice": ("Invoices and payments", "There is an invoice or payment update.", "pay"),
    "pickup": ("Answers to pickup requests and documents", "Your request has an answer.", "today"),
    "closure": ("Urgent closures and safety notices", "Urgent notice from the center.", "today"),
    "test": ("Test", "This is a test notification.", "more"),
}
ALWAYS_ON = {"closure", "test"}
TITLE = "Rayan Academy"
MAX_DEVICES = 5


class PushError(Exception):
    """A problem the person can fix; the message is safe to show."""


class PushProvider(Protocol):
    def send(self, sub: PushSubscription, payload: dict) -> str:
        """Return "ok", "gone" (forget this device) or an error text."""


class FakePushProvider:
    """Records what would be sent. Used in development, tests and CI: nothing leaves the machine."""

    sent: list[dict] = []

    def send(self, sub: PushSubscription, payload: dict) -> str:
        FakePushProvider.sent.append({"endpoint": sub.endpoint, "payload": payload})
        return "ok"


class WebPushProvider:
    def __init__(self, private_key: str, subject: str) -> None:
        self.private_key, self.subject = private_key, subject

    def send(self, sub: PushSubscription, payload: dict) -> str:
        from pywebpush import WebPushException, webpush

        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=json.dumps(payload),
                vapid_private_key=self.private_key,
                vapid_claims={"sub": self.subject},
                ttl=3600,
            )  # fmt: skip
            return "ok"
        except WebPushException as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            return "gone" if status in (404, 410) else f"push service said {status or 'error'}"
        except Exception as e:  # network trouble: try again later is not needed, just record it
            return f"could not reach the push service ({type(e).__name__})"


def get_push_provider(cfg: Config) -> PushProvider | None:
    if cfg.push_provider == "off":
        return None
    if cfg.push_provider == "webpush":
        if not (cfg.vapid_public_key and cfg.vapid_private_key):
            raise PushError("push keys are not set")
        return WebPushProvider(cfg.vapid_private_key, cfg.vapid_subject)
    if cfg.is_production:
        raise PushError("the practice push provider is not allowed in production")
    return FakePushProvider()


def prefs_for(db: Session, user_id: int) -> dict[str, bool]:
    row = db.get(PushPref, user_id)
    saved = row.prefs if row else {}
    return {k: bool(saved.get(k, True)) or k in ALWAYS_ON for k in KINDS if k != "test"}


def set_prefs(db: Session, user_id: int, prefs: dict[str, bool]) -> dict[str, bool]:
    bad = [k for k in prefs if k not in KINDS or k == "test"]
    if bad:
        raise PushError("unknown notification type: " + ", ".join(sorted(bad)))
    row = db.get(PushPref, user_id)
    if row is None:
        row = PushPref(user_id=user_id, prefs={})
        db.add(row)
    row.prefs = {**row.prefs, **{k: bool(v) for k, v in prefs.items() if k not in ALWAYS_ON}}
    db.flush()
    return prefs_for(db, user_id)


def subscribe(db: Session, user_id: int, endpoint: str, p256dh: str, auth: str) -> PushSubscription:
    if not endpoint.startswith("https://") or len(endpoint) > 600:
        raise PushError("that notification address is not valid")
    if not p256dh or not auth or len(p256dh) > 200 or len(auth) > 100:
        raise PushError("that notification key is not valid")
    sub = db.query(PushSubscription).filter_by(endpoint=endpoint).one_or_none()
    if sub is None:
        mine = (
            db.query(PushSubscription)
            .filter_by(user_id=user_id)
            .order_by(PushSubscription.id)
            .all()
        )
        while len(mine) >= MAX_DEVICES:  # keep the newest devices
            db.delete(mine.pop(0))
        sub = PushSubscription(user_id=user_id, endpoint=endpoint, p256dh=p256dh, auth=auth)
        db.add(sub)
    else:  # the same phone signed in as someone else, or keys renewed
        sub.user_id, sub.p256dh, sub.auth = user_id, p256dh, auth
    db.flush()
    return sub


def unsubscribe(db: Session, user_id: int, endpoint: str) -> bool:
    sub = db.query(PushSubscription).filter_by(endpoint=endpoint, user_id=user_id).one_or_none()
    if sub is None:
        return False
    db.delete(sub)
    db.flush()
    return True


def device_count(db: Session, user_id: int) -> int:
    return db.query(PushSubscription).filter_by(user_id=user_id).count()


def notify_user(
    db: Session, user_id: int, kind: str, now: dt.datetime, key: str, *, urgent: bool = False
) -> PushMessage | None:
    """Queue one notification. Returns None when nothing is queued (off, no device, turned off by the parent)."""
    if kind not in KINDS or not get_setting(db, "push_enabled"):
        return None
    if device_count(db, user_id) == 0:
        return None
    if kind not in ALWAYS_ON and not prefs_for(db, user_id).get(kind, True):
        return None
    if db.query(PushMessage).filter_by(user_id=user_id, key=key).first():
        return None  # already queued for this event
    urgent = urgent or kind == "closure"
    send_after = quiet_hours.next_allowed(db, now, urgent)
    held = bool(get_setting(db, "test_mode"))
    m = PushMessage(
        user_id=user_id, kind=kind, key=key, urgent=urgent, send_after=send_after, created_at=now,
        status="held" if held else "pending", error="test mode is on" if held else None,
    )  # fmt: skip
    db.add(m)
    db.flush()
    return m


def notify_guardians(db: Session, guardians: list[Guardian], kind: str, now: dt.datetime, key: str, *, urgent: bool = False) -> int:  # fmt: skip
    n = 0
    for g in guardians:
        if g.user_id and notify_user(db, g.user_id, kind, now, f"{key}-{g.id}", urgent=urgent):
            n += 1
    return n


def notify_child(db: Session, child: Child, kind: str, now: dt.datetime, key: str, *, urgent: bool = False) -> int:  # fmt: skip
    return notify_guardians(db, families.guardians_of(db, child), kind, now, key, urgent=urgent)


def payload_for(kind: str) -> dict:
    _, text, tab = KINDS[kind]
    return {"title": TITLE, "body": text, "tab": tab, "kind": kind}


def run_pending(db: Session, provider: PushProvider | None, now: dt.datetime) -> dict:
    """Send what is due. Called by the worker every minute."""
    out = {"sent": 0, "failed": 0, "expired": 0, "waiting": 0}
    if provider is None or not get_setting(db, "push_enabled") or get_setting(db, "test_mode"):
        return out
    expire = dt.timedelta(hours=int(get_setting(db, "push_expire_hours") or 24))
    for m in db.query(PushMessage).filter(PushMessage.status == "pending").order_by(PushMessage.id):
        if m.created_at < now - expire:
            m.status, m.error = "expired", "too old to send"
            out["expired"] += 1
            continue
        if m.send_after > now:
            out["waiting"] += 1
            continue
        subs = db.query(PushSubscription).filter_by(user_id=m.user_id).all()
        results = []
        for sub in subs:
            r = provider.send(sub, payload_for(m.kind))
            if r == "gone":
                db.delete(sub)
            results.append(r)
        if any(r == "ok" for r in results):
            m.status, m.sent_at = "sent", now
            out["sent"] += 1
        else:
            m.status, m.error = (
                "failed",
                (next((r for r in results if r != "gone"), "no device"))[:200],
            )
            out["failed"] += 1
    db.commit()
    return out


def summary(db: Session, now: dt.datetime | None = None) -> dict:
    """Counts for the director's screen: no names, no text."""
    now = now or utcnow()
    since = now - dt.timedelta(days=7)
    rows = db.query(PushMessage).filter(PushMessage.created_at >= since).all()
    by: dict[str, int] = {}
    for r in rows:
        by[r.status] = by.get(r.status, 0) + 1
    return {"last_7_days": by, "devices": db.query(PushSubscription).count()}
