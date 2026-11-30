"""Text messages: record opt-ins (allowed even while texting is off) and the provider's reply webhook."""

import hmac

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import require_roles
from ..models import Role, SmsConsent, User
from ..services import audit, sms
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api/sms", tags=["sms"])
public = APIRouter(tags=["sms"])
MANAGERS = require_roles(*Role.MANAGERS)


class ConsentIn(BaseModel):
    phone: str
    source: str
    wording: str = Field(min_length=10, max_length=500)
    name: str = ""
    lead_id: int | None = None


def _row(c: SmsConsent) -> dict:
    return {
        "id": c.id, "phone_ending": c.phone[-4:], "name": c.name, "lead_id": c.lead_id, "source": c.source,
        "wording": c.wording, "opted_in_at": c.opted_in_at, "opted_out_at": c.opted_out_at,
        "active": c.opted_out_at is None,
    }  # fmt: skip


@router.get("/status")
def status(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return {
        "switched_on": bool(get_setting(db, "sms_enabled") and get_config().sms_enabled),
        "environment_switch": get_config().sms_enabled,
        "setting_switch": bool(get_setting(db, "sms_enabled")),
        "opted_in": db.query(SmsConsent).filter(SmsConsent.opted_out_at.is_(None)).count(),
        "opted_out": db.query(SmsConsent).filter(SmsConsent.opted_out_at.is_not(None)).count(),
    }


@router.get("/consents")
def consents(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return [_row(c) for c in db.query(SmsConsent).order_by(SmsConsent.opted_in_at.desc())]


@router.post("/consents", status_code=201)
def add_consent(
    body: ConsentIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    try:
        c = sms.record_opt_in(
            db, body.phone, body.source, body.wording, body.name, body.lead_id, None, actor.id
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit.log(
        db,
        actor,
        "sms_opt_in",
        "sms_consent",
        c.id,
        after={"ending": c.phone[-4:], "source": c.source},
    )
    db.commit()
    return _row(c)


@router.post("/consents/{cid}/opt-out")
def staff_opt_out(cid: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)) -> dict:
    c = db.get(SmsConsent, cid)
    if c is None:
        raise HTTPException(404, "not found")
    sms.opt_out(db, c.phone)
    audit.log(db, actor, "sms_opt_out", "sms_consent", c.id)
    db.commit()
    return _row(c)


@public.post("/api/webhooks/sms-inbound")
async def inbound(request: Request, x_webhook_secret: str = Header(default=""), db: Session = Depends(get_db)) -> dict:  # fmt: skip
    """Replies from the text provider. Always honors STOP, even while texting is switched off."""
    secret = str(get_setting(db, "sms_webhook_secret"))
    if not secret:
        raise HTTPException(503, "text webhook is not configured")
    if not hmac.compare_digest(x_webhook_secret, secret):
        raise HTTPException(401, "bad secret")
    ctype = request.headers.get("content-type", "")
    data = dict(await request.form()) if "form" in ctype else await request.json()
    return sms.handle_inbound(db, str(data.get("From", "")), str(data.get("Body", "")))
