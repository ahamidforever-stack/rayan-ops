"""Parent portal. A parent sees only children linked to their own guardian record."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import parent_user
from ..models import (
    Announcement,
    AnnouncementPhoto,
    Attendance,
    CarePhoto,
    Child,
    ChildGuardian,
    Contract,
    ContractSigner,
    DailyReport,
    Guardian,
    Incident,
    Invoice,
    PaymentSession,
    User,
    utcnow,
)
from ..services import announcements as ann_svc
from ..services import attendance as att
from ..services import audit, billing, daily_care, families, payments
from ..services import contracts as cs
from ..services import health as hs
from ..services import incidents as inc_svc
from ..services import parent_messages as pm
from ..services import push as push_svc
from ..services import timeclock as tc
from ..services.billing import BillingError
from ..services.payment_providers import FakeProvider, PaymentProviderError, get_payment_provider
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/parent", tags=["parent"])


class HealthIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid"
    )  # unknown fields (like immunization status) are refused

    allergies: str | None = None
    medications: str | None = None
    conditions: str | None = None
    dietary: str | None = None
    special_instructions: str | None = None
    physician_name: str | None = None
    physician_phone: str | None = None
    physical_date: dt.date | None = None


class OutIn(BaseModel):
    note: str | None = Field(default=None, max_length=200)


def _guardian(db: Session, user: User) -> Guardian:
    g = families.guardian_for(db, user)
    if g is None:
        raise HTTPException(403, "this account is not linked to a family")
    return g


def _own_child(db: Session, g: Guardian, child_id: int) -> Child:
    """Unknown id and someone else's child look identical: not found."""
    for c in families.children_of(db, g):
        if c.id == child_id:
            return c
    raise HTTPException(404, "child not found")


def _run(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except att.AttendanceError as e:
        raise HTTPException(409, str(e)) from e


def _enabled(db: Session) -> None:
    if not get_setting(db, "parent_checkin_enabled"):
        raise HTTPException(
            403, "check-in from the portal is turned off; please see the front desk"
        )


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    g = _guardian(db, user)
    now = utcnow()
    kids = []
    for c in families.children_of(db, g):
        link = db.query(ChildGuardian).filter_by(child_id=c.id, guardian_id=g.id, active=True).one()
        kids.append({
            "id": c.id, "name": c.name, "can_pickup": link.can_pickup,
            "today": att.parent_status(db, c, now), "unread_messages": pm.unread_for_parent(db, c.id), "photo_consent": c.photo_consent,
        })  # fmt: skip
    return {"guardian": {"id": g.id, "name": g.name, "language": g.language}, "children": kids,
            "checkin_enabled": bool(get_setting(db, "parent_checkin_enabled"))}  # fmt: skip


class DailyEmailIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_report_email: bool


@router.get("/preferences")
def my_preferences(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    return {"daily_report_email": _guardian(db, user).daily_report_email}


@router.put("/preferences")
def set_preferences(
    body: DailyEmailIn, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    g.daily_report_email = body.daily_report_email
    audit.log(db, user, "update", "guardian_preferences", g.id)
    db.commit()
    return {"daily_report_email": g.daily_report_email}


@router.get("/children/{child_id}/attendance")
def history(
    child_id: int, days: int = 14, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    since = tc.local_date(db, utcnow()) - dt.timedelta(days=max(1, min(days, 90)))
    rows = (
        db.query(Attendance)
        .filter(Attendance.child_id == c.id, Attendance.day >= since, Attendance.voided.is_(False))
        .order_by(Attendance.day.desc(), Attendance.id.desc())
    )
    return [
        {"day": a.day, "status": a.status, "checked_in_at": a.checked_in_at, "checked_out_at": a.checked_out_at,
         "dropped_off_by": a.dropped_off_by, "picked_up_by": a.picked_up_by}
        for a in rows
    ]  # fmt: skip


@router.post("/children/{child_id}/check-in", status_code=201)
def check_in(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    _enabled(db)
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    row = _run(att.check_in, db, c, utcnow(), guardian=g)
    audit.log(db, user, "parent_check_in", "attendance", row.id, after={"child_id": c.id})
    db.commit()
    return {"id": row.id}


@router.post("/children/{child_id}/check-out")
def check_out(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    _enabled(db)
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    row = _run(att.check_out, db, c, utcnow(), guardian=g)
    audit.log(db, user, "parent_check_out", "attendance", row.id, after={"child_id": c.id})
    db.commit()
    return {"id": row.id}


@router.get("/children/{child_id}/health")
def get_health(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    audit.log(db, user, "view", "child_health", c.id)
    db.commit()
    return hs.parent_view(hs.get_or_none(db, c.id))


@router.put("/children/{child_id}/health")
def put_health(
    child_id: int, body: HealthIn, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    try:
        rec, changed = hs.apply(
            db,
            c,
            body.model_dump(exclude_unset=True),
            user,
            tc.local_date(db, utcnow()),
            by_parent=True,
        )
    except (hs.HealthError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    audit.log(
        db, user, "parent_update", "child_health", c.id, after={"fields": changed}
    )  # names only
    db.commit()
    return hs.parent_view(rec)


@router.get("/children/{child_id}/pickups")
def pickups(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    return families.pickup_options(db, c.id)


class MessageIn(BaseModel):
    body: str = Field(max_length=2000)


@router.get("/children/{child_id}/updates")
def updates(
    child_id: int, days: int = 14, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    """Daily reports the teachers have sent. Drafts are never shown."""
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    since = tc.local_date(db, utcnow()) - dt.timedelta(days=max(1, min(days, 90)))
    reps = (
        db.query(DailyReport)
        .filter(
            DailyReport.child_id == c.id,
            DailyReport.day >= since,
            DailyReport.published_at.is_not(None),
        )
        .order_by(DailyReport.day.desc())
    )
    return [daily_care.parent_report(db, r) for r in reps]


@router.get("/children/{child_id}/incidents")
def incidents(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    rows = (
        db.query(Incident)
        .filter(
            Incident.child_id == c.id,
            Incident.shared_with_parent.is_(True),
            Incident.voided.is_(False),
        )
        .order_by(Incident.occurred_at.desc())
    )
    audit.log(db, user, "view", "incident_list", c.id)
    db.commit()
    return [inc_svc.parent_row(i) for i in rows]


@router.post("/children/{child_id}/incidents/{incident_id}/acknowledge")
def acknowledge(
    child_id: int,
    incident_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(parent_user),
) -> dict:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    i = db.get(Incident, incident_id)
    if i is None or i.child_id != c.id:
        raise HTTPException(404, "report not found")
    try:
        inc_svc.acknowledge(i, user, utcnow())
    except inc_svc.IncidentError as e:
        raise HTTPException(404, "report not found") from e
    audit.log(db, user, "acknowledge", "incident", i.id)
    db.commit()
    return {"ok": True}


@router.get("/children/{child_id}/messages")
def get_messages(
    child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> list[dict]:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    pm.mark_read(db, c.id, utcnow(), reader_is_parent=True)
    db.commit()
    return [pm.msg_dict(db, m) for m in pm.thread(db, c.id)]


@router.post("/children/{child_id}/messages", status_code=201)
def post_message(
    child_id: int, body: MessageIn, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    try:
        m = pm.send(db, c, user, utcnow(), body.body, from_parent=True)
    except pm.MessageError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "create", "parent_message", m.id, after={"child_id": c.id})
    db.commit()
    return {"id": m.id}


class ConsentIn(BaseModel):
    photo_consent: bool


@router.put("/children/{child_id}/photo-consent")
def photo_consent(
    child_id: int, body: ConsentIn, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> dict:
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    before = c.photo_consent
    c.photo_consent = body.photo_consent
    audit.log(db, user, "update", "photo_consent", c.id, before=before, after=body.photo_consent)
    db.commit()
    return {"photo_consent": c.photo_consent}


@router.get("/children/{child_id}/photos/{photo_id}")
def view_photo(
    child_id: int, photo_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)
) -> Response:
    """Only photos from days the teachers have sent, only for the parent's own child."""
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    p = db.get(CarePhoto, photo_id)
    rep = db.query(DailyReport).filter_by(child_id=c.id, day=p.day).one_or_none() if p else None
    if p is None or p.child_id != c.id or p.voided or rep is None or rep.published_at is None:
        raise HTTPException(404, "photo not found")
    return Response(p.data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


class SubIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(max_length=600)
    p256dh: str = Field(max_length=200)
    auth: str = Field(max_length=100)


class EndpointIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(max_length=600)


class PrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prefs: dict[str, bool]


def _push(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except push_svc.PushError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/push")
def push_state(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    cfg = get_config()
    return {
        "available": (cfg.push_provider != "off" or cfg.native_push_provider != "off")
        and bool(get_setting(db, "push_enabled")),
        "native_available": cfg.native_push_provider != "off"
        and bool(get_setting(db, "push_enabled")),
        "public_key": cfg.vapid_public_key if cfg.push_provider == "webpush" else "",
        "devices": push_svc.device_count(db, user.id),
        "prefs": push_svc.prefs_for(db, user.id),
        "kinds": {k: push_svc.KINDS[k][0] for k in push_svc.PARENT_KINDS},
        "locked": sorted(push_svc.ALWAYS_ON - push_svc.TEST_KINDS),
        "test_mode": bool(get_setting(db, "test_mode")),
    }


@router.post("/push/subscribe", status_code=201)
def push_subscribe(body: SubIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    _guardian(db, user)
    _push(push_svc.subscribe, db, user.id, body.endpoint, body.p256dh, body.auth)
    audit.log(db, user, "create", "push_subscription", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


class DeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: str = Field(max_length=10)
    token: str = Field(max_length=512)


class DeviceTokenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(max_length=512)


@router.post("/push/device", status_code=201)
def push_device(body: DeviceIn, request: Request, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    """The store app registers this phone's notification token (Firebase)."""
    _push(push_svc.register_device, db, user.id, body.platform, body.token, getattr(request.state, "mobile_session_id", None))  # fmt: skip
    audit.log(db, user, "create", "device_token", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


@router.post("/push/device/remove")
def push_device_remove(body: DeviceTokenIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    push_svc.remove_device(db, user.id, body.token.strip())
    audit.log(db, user, "delete", "device_token", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


@router.post("/push/unsubscribe")
def push_unsubscribe(body: EndpointIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    push_svc.unsubscribe(db, user.id, body.endpoint)
    audit.log(db, user, "delete", "push_subscription", user.id)
    db.commit()
    return {"devices": push_svc.device_count(db, user.id)}


@router.put("/push/preferences")
def push_preferences(body: PrefsIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    prefs = _push(push_svc.set_prefs, db, user.id, body.prefs)
    db.commit()
    return {"prefs": prefs}


@router.post("/push/test")
def push_test(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    """Queue a test notification for this family's own devices."""
    if not get_setting(db, "push_enabled"):
        raise HTTPException(409, "notifications are not turned on yet; please ask the front desk")
    now = utcnow()
    m = push_svc.notify_user(db, user.id, "test", now, f"test-{now:%Y%m%d%H%M%S%f}", urgent=True)
    db.commit()
    if m is None:
        raise HTTPException(409, "turn on notifications on this phone first")
    return {"status": m.status, "note": "Test mode is on, so nothing real is sent." if m.status == "held" else "It should arrive within a minute."}  # fmt: skip


@router.get("/announcements")
def announcements(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:
    return ann_svc.parent_list(db, _guardian(db, user))


@router.get("/announcements/photos/{photo_id}")
def announcement_photo(photo_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> Response:  # fmt: skip
    """Only for announcements this family may see, and only while every child shown still has consent."""
    g = _guardian(db, user)
    p = db.get(AnnouncementPhoto, photo_id)
    a = db.get(Announcement, p.announcement_id) if p else None
    if (
        p is None
        or a is None
        or not ann_svc.visible_to_parent(db, g, a)
        or not ann_svc.consent_ok(db, a)
    ):
        raise HTTPException(404, "photo not found")
    return Response(p.data, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


class SignIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    typed_name: str = Field(max_length=200)
    agree: bool
    consent_electronic: bool
    password: str = Field(max_length=200)


class DeclineIn(BaseModel):
    reason: str = Field(max_length=300)


def _my_contract(
    db: Session, user: User, child_id: int, contract_id: int
) -> tuple[Contract, ContractSigner]:
    """A parent sees an agreement only if they are one of its signers and it has been sent."""
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    k = db.get(Contract, contract_id)
    s = cs.my_signer(k, user, db) if k else None
    if k is None or s is None or k.child_id != c.id or k.status == "draft":
        raise HTTPException(404, "agreement not found")
    return k, s


@router.get("/children/{child_id}/contracts")
def contracts(child_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:  # fmt: skip
    g = _guardian(db, user)
    c = _own_child(db, g, child_id)
    now = utcnow()
    out = []
    for k in db.query(Contract).filter(Contract.child_id == c.id, Contract.status != "draft").order_by(Contract.id.desc()):  # fmt: skip
        s = cs.my_signer(k, user, db)
        if s is not None:
            out.append(cs.parent_row(k, s, now))
    return out


@router.get("/children/{child_id}/contracts/{contract_id}")
def contract_detail(child_id: int, contract_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    k, s = _my_contract(db, user, child_id, contract_id)
    audit.log(db, user, "view", "contract", k.id)
    db.commit()
    return cs.parent_row(k, s, utcnow(), body=True)


@router.post("/children/{child_id}/contracts/{contract_id}/sign")
def sign_contract(child_id: int, contract_id: int, body: SignIn, request: Request, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    from .contracts import reauth

    k, _ = _my_contract(db, user, child_id, contract_id)
    reauth(user, body.password)
    ip = request.client.host if request.client else None
    try:
        cs.sign(db, k, user, utcnow(), body.typed_name, body.agree, body.consent_electronic, ip, request.headers.get("user-agent"))  # fmt: skip
    except cs.ContractError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "sign", "contract", k.id)
    db.commit()
    return {"status": k.status}


@router.post("/children/{child_id}/contracts/{contract_id}/decline")
def decline_contract(child_id: int, contract_id: int, body: DeclineIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    k, _ = _my_contract(db, user, child_id, contract_id)
    try:
        cs.decline(k, db, user, utcnow(), body.reason)
    except cs.ContractError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "decline", "contract", k.id)
    db.commit()
    return {"status": k.status}


@router.get("/children/{child_id}/contracts/{contract_id}/pdf")
def contract_pdf(child_id: int, contract_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> Response:  # fmt: skip
    k, _ = _my_contract(db, user, child_id, contract_id)
    try:
        data = cs.pdf(db, k, utcnow())
    except cs.ContractError as e:
        raise HTTPException(422, str(e)) from e
    audit.log(db, user, "download", "contract", k.id)
    db.commit()
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="agreement-{k.id}.pdf"', "Cache-Control": "private, no-store"})  # fmt: skip


# ---------------------------------------------------------------- invoices and auto-pay
class AutoPayIn(BaseModel):
    agree: bool


class FakeIn(BaseModel):
    session_id: str = Field(max_length=120)
    paid: bool = True


def _billing(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except BillingError as e:
        raise HTTPException(409, str(e)) from e
    except PaymentProviderError as e:
        raise HTTPException(503, str(e)) from e


def _my_invoice(db: Session, g: Guardian, invoice_id: int) -> Invoice:
    inv = db.get(Invoice, invoice_id)
    if inv is None or inv.guardian_id != g.id or inv.status != "open":
        raise HTTPException(404, "invoice not found")
    return inv


@router.get("/invoices")
def my_invoices(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> list[dict]:
    g = _guardian(db, user)
    today = tc.local_date(db, utcnow())
    rows = db.query(Invoice).filter(Invoice.guardian_id == g.id, Invoice.status == "open").order_by(Invoice.id.desc()).all()  # fmt: skip
    return [billing.parent_row(db, i, today) for i in rows]


@router.get("/invoices/{invoice_id}")
def my_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    g = _guardian(db, user)
    return billing.parent_row(db, _my_invoice(db, g, invoice_id), tc.local_date(db, utcnow()), detail=True)  # fmt: skip


@router.post("/invoices/{invoice_id}/pay")
def pay_invoice(invoice_id: int, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    g = _guardian(db, user)
    inv = _my_invoice(db, g, invoice_id)
    provider = _billing(get_payment_provider, get_config())
    url = _billing(payments.start_checkout, db, provider, get_config(), g, inv)
    audit.log(db, user, "billing.checkout_started", "invoice", inv.id)
    db.commit()
    return {"url": url}


@router.get("/autopay")
def my_autopay(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    return payments.autopay_view(db, _guardian(db, user))


@router.post("/autopay/setup")
def autopay_setup(body: AutoPayIn, request: Request, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    g = _guardian(db, user)
    provider = _billing(get_payment_provider, get_config())
    ip = request.client.host if request.client else None
    url = _billing(payments.start_autopay_setup, db, provider, get_config(), g, body.agree, ip, utcnow())  # fmt: skip
    audit.log(db, user, "billing.autopay_setup_started", "guardian", g.id)
    db.commit()
    return {"url": url}


@router.post("/autopay/off")
def autopay_off(db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:
    g = _guardian(db, user)
    _billing(payments.disable_autopay, db, g, utcnow())
    audit.log(db, user, "billing.autopay_off", "guardian", g.id)
    db.commit()
    return payments.autopay_view(db, g)


@router.post("/checkout/{session_id}/sync")
def sync_checkout(session_id: str, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    g = _guardian(db, user)
    provider = _billing(get_payment_provider, get_config())
    result = _billing(payments.sync_session, db, provider, g, session_id, utcnow())
    db.commit()
    return {"result": result}


@router.post("/dev/fake-complete")
def fake_complete(body: FakeIn, db: Session = Depends(get_db), user: User = Depends(parent_user)) -> dict:  # fmt: skip
    """Stands in for the hosted payment page. Exists only for the fake provider outside production."""
    cfg = get_config()
    provider = _billing(get_payment_provider, cfg)
    if not isinstance(provider, FakeProvider) or cfg.is_production:
        raise HTTPException(404, "not found")
    g = _guardian(db, user)
    ps = db.get(PaymentSession, body.session_id)
    if ps is None or ps.guardian_id != g.id:
        raise HTTPException(404, "checkout not found")
    ev = _billing(provider.complete, body.session_id, paid=body.paid)
    result = _billing(payments.handle_event, db, provider, ev, utcnow())
    db.commit()
    return {"result": result}
