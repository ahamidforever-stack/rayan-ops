"""Photos for daily updates. One child per photo, only with the family's consent. Every upload
is re-encoded as a plain JPEG, which removes camera data such as GPS location."""

import datetime as dt
import io

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import CarePhoto, Child, User
from . import daily_care
from . import timeclock as tc
from .settings_service import get_setting

MAX_BYTES = 6 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 1600
ALLOWED = {"JPEG", "PNG", "WEBP"}


class PhotoError(Exception):
    """A problem the person can fix; the message is safe to show."""


def clean(raw: bytes) -> tuple[bytes, int, int]:
    if not raw:
        raise PhotoError("choose a photo")
    if len(raw) > MAX_BYTES:
        raise PhotoError("that photo is too large (6 MB at most)")
    try:
        probe = Image.open(io.BytesIO(raw))
        fmt = probe.format
        if fmt not in ALLOWED:
            raise PhotoError("use a JPEG, PNG or WebP photo")
        if probe.width * probe.height > MAX_PIXELS:
            raise PhotoError("that photo has too many pixels")
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))) or probe
        img.load()
    except PhotoError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError) as e:
        raise PhotoError("that file is not a readable photo") from e
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=85)  # no exif argument: nothing is carried over
    return out.getvalue(), img.width, img.height


def add(
    db: Session, child: Child, user: User, now: dt.datetime, raw: bytes, caption: str | None
) -> CarePhoto:
    if not child.photo_consent:
        raise PhotoError("this family has not agreed to photos; ask the office")
    day = tc.local_date(db, now)
    rep = daily_care.report_for(db, child.id, day)
    if rep is not None and rep.published_at is not None:
        raise PhotoError("this day was already sent to the family")
    limit = int(get_setting(db, "photo_max_per_child_day") or 10)
    n = (
        db.query(func.count(CarePhoto.id))
        .filter(CarePhoto.child_id == child.id, CarePhoto.day == day, CarePhoto.voided.is_(False))
        .scalar()
    )
    if n >= limit:
        raise PhotoError(f"{limit} photos a day is the most for one child")
    data, w, h = clean(raw)
    row = CarePhoto(child_id=child.id, day=day, data=data, width=w, height=h, caption=(caption or "").strip() or None, uploaded_by_id=user.id)  # fmt: skip
    db.add(row)
    db.flush()
    return row


def for_day(db: Session, child_id: int, day: dt.date) -> list[CarePhoto]:
    return list(
        db.query(CarePhoto)
        .filter(CarePhoto.child_id == child_id, CarePhoto.day == day, CarePhoto.voided.is_(False))
        .order_by(CarePhoto.id)
    )


def meta(p: CarePhoto) -> dict:
    return {"id": p.id, "caption": p.caption, "width": p.width, "height": p.height}
