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
from ..models import Child, DeviceToken, Guardian, PushMessage, PushPref, PushSubscription, utcnow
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
    # staff phone app (Phase 14d): wording is generic, never a name, room, time or message word
    "staff_shift": ("New or changed schedule", "Your schedule has been updated.", "day"),
    "staff_swap": ("Shift swap updates", "A shift swap needs your attention.", "day"),
    "staff_message": ("Family messages waiting", "A family message is waiting for a reply.", "messages"),
    "staff_callout": ("Cover and call-out changes", "A shift change needs your attention.", "day"),
    "staff_test": ("Test", "This is a test notification.", "more"),
}  # fmt: skip
STAFF_KINDS = {"staff_shift", "staff_swap", "staff_message", "staff_callout", "staff_test"}
TEST_KINDS = {"test", "staff_test"}
PARENT_KINDS = [k for k in KINDS if k not in STAFF_KINDS and k not in TEST_KINDS]
STAFF_PREF_KINDS = [k for k in KINDS if k in STAFF_KINDS and k not in TEST_KINDS]
ALWAYS_ON = {"closure", "test", "staff_test"}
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


class NativeProvider(Protocol):
    def send(self, dev: DeviceToken, payload: dict) -> str:
        """Return "ok", "gone" (forget this phone) or an error text."""


class FakeNativeProvider:
    """Records what would be sent to phones running the store app. Nothing leaves the machine."""

    sent: list[dict] = []

    def send(self, dev: DeviceToken, payload: dict) -> str:
        FakeNativeProvider.sent.append(
            {"platform": dev.platform, "token": dev.token, "payload": payload}
        )
        return "ok"


class FcmProvider:
    """Firebase Cloud Messaging, HTTP v1. One provider covers iPhone (through Apple's service) and Android.

    Sign-in to Google uses a service account file kept on the server only. The message carries the
    same fixed generic text as web push and the tab to open; never a name, amount or message text."""

    SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
    TOKEN_URL = "https://oauth2.googleapis.com/token"

    def __init__(self, project_id: str, service_account_file: str, http=None) -> None:
        self.project_id, self.file = project_id, service_account_file
        self._http = http
        self._access: tuple[str, float] | None = None

    def _session(self):
        if self._http is None:
            import requests

            self._http = requests.Session()
        return self._http

    def _access_token(self, now: float) -> str:
        if self._access and self._access[1] > now + 60:
            return self._access[0]
        import base64
        import json as _json

        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa

        with open(self.file) as f:
            sa = _json.load(f)

        def b64(b: bytes) -> bytes:
            return base64.urlsafe_b64encode(b).rstrip(b"=")

        head = b64(_json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
        claims = b64(_json.dumps({"iss": sa["client_email"], "scope": self.SCOPE, "aud": self.TOKEN_URL, "iat": int(now), "exp": int(now) + 3600}).encode())  # fmt: skip
        key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("service account key must be RSA")
        sig = key.sign(head + b"." + claims, padding.PKCS1v15(), hashes.SHA256())
        r = self._session().post(self.TOKEN_URL, data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": (head + b"." + claims + b"." + b64(sig)).decode()}, timeout=10)  # fmt: skip
        r.raise_for_status()
        body = r.json()
        self._access = (body["access_token"], now + int(body.get("expires_in", 3600)))
        return self._access[0]

    def send(self, dev: DeviceToken, payload: dict) -> str:
        import time

        try:
            access = self._access_token(time.time())
            msg = {
                "token": dev.token,
                "notification": {"title": payload["title"], "body": payload["body"]},
                "data": {"tab": payload["tab"], "kind": payload["kind"]},
                "android": {"priority": "high", "ttl": "3600s"},
                "apns": {"headers": {"apns-expiration": str(int(time.time()) + 3600)}, "payload": {"aps": {"sound": "default"}}},
            }  # fmt: skip
            r = self._session().post(
                f"https://fcm.googleapis.com/v1/projects/{self.project_id}/messages:send",
                json={"message": msg}, headers={"Authorization": f"Bearer {access}"}, timeout=10,
            )  # fmt: skip
        except Exception as e:
            return f"could not reach the push service ({type(e).__name__})"
        if r.status_code == 200:
            return "ok"
        if r.status_code in (404, 400) and any(
            t in r.text for t in ("UNREGISTERED", "INVALID_ARGUMENT", "NOT_FOUND")
        ):
            return "gone"
        if r.status_code == 401:
            self._access = None
        return f"push service said {r.status_code}"


def get_native_provider(cfg: Config) -> NativeProvider | None:
    if cfg.native_push_provider == "off":
        return None
    if cfg.native_push_provider == "fcm":
        if not (cfg.fcm_project_id and cfg.fcm_service_account_file):
            raise PushError("native push settings are missing")
        return FcmProvider(cfg.fcm_project_id, cfg.fcm_service_account_file)
    if cfg.is_production:
        raise PushError("the practice push provider is not allowed in production")
    return FakeNativeProvider()


MAX_NATIVE = 5


def register_device(db: Session, user_id: int, platform: str, token: str, mobile_session_id: int | None) -> DeviceToken:  # fmt: skip
    token = (token or "").strip()
    if platform not in ("ios", "android"):
        raise PushError("platform must be ios or android")
    if not 20 <= len(token) <= 512 or any(c.isspace() for c in token):
        raise PushError("that notification token is not valid")
    dev = db.query(DeviceToken).filter_by(token=token).one_or_none()
    if dev is None:
        mine = db.query(DeviceToken).filter_by(user_id=user_id).order_by(DeviceToken.id).all()
        while len(mine) >= MAX_NATIVE:
            db.delete(mine.pop(0))
        dev = DeviceToken(user_id=user_id, platform=platform, token=token)
        db.add(dev)
    dev.user_id, dev.platform, dev.mobile_session_id = user_id, platform, mobile_session_id
    db.flush()
    return dev


def remove_device(db: Session, user_id: int, token: str) -> bool:
    dev = db.query(DeviceToken).filter_by(token=token, user_id=user_id).one_or_none()
    if dev is None:
        return False
    db.delete(dev)
    db.flush()
    return True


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


def prefs_for(db: Session, user_id: int, staff: bool = False) -> dict[str, bool]:
    row = db.get(PushPref, user_id)
    saved = row.prefs if row else {}
    kinds = STAFF_PREF_KINDS if staff else PARENT_KINDS
    return {k: bool(saved.get(k, True)) or k in ALWAYS_ON for k in kinds}


def set_prefs(db: Session, user_id: int, prefs: dict[str, bool], staff: bool = False) -> dict[str, bool]:  # fmt: skip
    allowed = STAFF_PREF_KINDS if staff else PARENT_KINDS
    bad = [k for k in prefs if k not in allowed]
    if bad:
        raise PushError("unknown notification type: " + ", ".join(sorted(bad)))
    row = db.get(PushPref, user_id)
    if row is None:
        row = PushPref(user_id=user_id, prefs={})
        db.add(row)
    row.prefs = {**row.prefs, **{k: bool(v) for k, v in prefs.items() if k not in ALWAYS_ON}}
    db.flush()
    return prefs_for(db, user_id, staff)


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
    return (
        db.query(PushSubscription).filter_by(user_id=user_id).count()
        + db.query(DeviceToken).filter_by(user_id=user_id).count()
    )


def notify_user(
    db: Session, user_id: int, kind: str, now: dt.datetime, key: str, *, urgent: bool = False
) -> PushMessage | None:
    """Queue one notification. Returns None when nothing is queued (off, no device, turned off by the parent)."""
    staff = kind in STAFF_KINDS
    if kind not in KINDS or not get_setting(db, "staff_push_enabled" if staff else "push_enabled"):
        return None
    if device_count(db, user_id) == 0:
        return None
    if kind not in ALWAYS_ON and not prefs_for(db, user_id, staff).get(kind, True):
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


def notify_staff_on_shift(db: Session, kind: str, now: dt.datetime, key: str) -> int:
    """Notify the staff who have a published shift today (for example, a family message is waiting)."""
    from ..models import Schedule, Shift
    from . import timeclock as tc

    day = tc.local_date(db, now)
    ids = {
        uid
        for (uid,) in db.query(Shift.user_id)
        .join(Schedule)
        .filter(Schedule.status == "published", Shift.date == day, Shift.status == "scheduled")
    }
    return sum(1 for uid in sorted(ids) if notify_user(db, uid, kind, now, f"{key}-{uid}"))


def payload_for(kind: str) -> dict:
    _, text, tab = KINDS[kind]
    return {"title": TITLE, "body": text, "tab": tab, "kind": kind}


def run_pending(db: Session, provider: PushProvider | None, now: dt.datetime, native: NativeProvider | None = None) -> dict:  # fmt: skip
    """Send what is due. Called by the worker every minute."""
    out = {"sent": 0, "failed": 0, "expired": 0, "waiting": 0}
    if (
        (provider is None and native is None)
        or not (get_setting(db, "push_enabled") or get_setting(db, "staff_push_enabled"))
        or get_setting(db, "test_mode")
    ):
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
        subs = db.query(PushSubscription).filter_by(user_id=m.user_id).all() if provider else []
        devs = db.query(DeviceToken).filter_by(user_id=m.user_id).all() if native else []
        results = []
        for sub in subs:
            r = provider.send(sub, payload_for(m.kind))  # type: ignore[union-attr]
            if r == "gone":
                db.delete(sub)
            results.append(r)
        for dev in devs:
            r = native.send(dev, payload_for(m.kind))  # type: ignore[union-attr]
            if r == "gone":
                db.delete(dev)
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
    return {
        "last_7_days": by,
        "devices": db.query(PushSubscription).count() + db.query(DeviceToken).count(),
    }
