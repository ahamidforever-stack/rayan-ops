"""Staff roster, availability and time-off requests, training and records, compliance matrix."""

import csv
import datetime as dt
import io
import secrets
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy.orm import Session

from ..config import get_config
from ..db import get_db
from ..deps import current_user, require_roles
from ..models import (
    EMPLOYMENT_TYPES,
    JOB_TITLE_ROLE,
    JOB_TITLES,
    REQUEST_KINDS,
    AvailabilityException,
    AvailabilityWindow,
    ChangeRequest,
    Role,
    Room,
    StaffProfile,
    TrainingRecord,
    TrainingType,
    User,
    utcnow,
)
from ..security import hash_password
from ..services import audit, training
from ..services import leads as lead_service
from ..services.followups import EmailRun
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["staff"])
MANAGERS = require_roles(*Role.MANAGERS)
ADMIN_DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)


def _hhmm(t: dt.time | None) -> str | None:
    return t.strftime("%H:%M") if t else None


def _profile(db: Session, user_id: int) -> StaffProfile:
    p = db.query(StaffProfile).filter_by(user_id=user_id).one_or_none()
    if p is None:
        raise HTTPException(404, "staff member not found")
    return p


def _today(db: Session) -> dt.date:
    return utcnow().astimezone(lead_service.tz(db)).date()


def _base(p: StaffProfile) -> dict:
    u = p.user
    return {
        "user_id": u.id, "name": u.name, "email": u.email, "role": u.role, "language": u.language,
        "active": u.active, "job_title": p.job_title, "employment_type": p.employment_type,
        "start_date": p.start_date, "phone": p.phone, "max_weekly_hours": p.max_weekly_hours,
        "home_room_id": p.home_room_id, "notes": p.notes,
    }  # fmt: skip


def _manager_row(p: StaffProfile) -> dict:
    """Pay is included here and nowhere else: this is only built for admin, director, office."""
    row = _base(p)
    row["hourly_rate"] = p.hourly_rate_cents / 100 if p.hourly_rate_cents is not None else None
    row["clock_required"] = p.clock_required
    row["has_pin"] = p.pin_hash is not None
    row["has_badge"] = p.badge_hash is not None
    return row


# ---------- roster ----------
class StaffIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    job_title: str
    employment_type: str = "full_time"
    start_date: dt.date | None = None
    phone: str | None = None
    hourly_rate: float | None = Field(default=None, ge=0, le=1000)
    max_weekly_hours: float | None = Field(default=None, gt=0, le=80)
    home_room_id: int | None = None
    language: str = "en"
    notes: str | None = None


class StaffPatch(BaseModel):
    name: str | None = None
    job_title: str | None = None
    employment_type: str | None = None
    start_date: dt.date | None = None
    phone: str | None = None
    hourly_rate: float | None = Field(default=None, ge=0, le=1000)
    max_weekly_hours: float | None = Field(default=None, gt=0, le=80)
    home_room_id: int | None = None
    language: str | None = None
    notes: str | None = None
    active: bool | None = None


def _check_staff_fields(db: Session, job_title, employment_type, language, home_room_id) -> None:
    if job_title is not None and job_title not in JOB_TITLES:
        raise HTTPException(422, f"job_title must be one of {', '.join(JOB_TITLES)}")
    if employment_type is not None and employment_type not in EMPLOYMENT_TYPES:
        raise HTTPException(422, f"employment_type must be one of {', '.join(EMPLOYMENT_TYPES)}")
    if language is not None and language not in ("en", "es", "ar"):
        raise HTTPException(422, "language must be en, es or ar")
    if home_room_id is not None and db.get(Room, home_room_id) is None:
        raise HTTPException(422, "room not found")


@router.get("/staff")
def roster(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    today = _today(db)
    rows = []
    for p in db.query(StaffProfile).join(User).order_by(User.name):
        row = _manager_row(p)
        counts: dict[str, int] = {}
        for it in training.person_items(db, p, today):
            counts[it.status] = counts.get(it.status, 0) + 1
        row["training"] = counts
        rows.append(row)
    return rows


@router.post("/staff", status_code=201)
def add_staff(body: StaffIn, actor: User = Depends(ADMIN_DIRECTOR), db: Session = Depends(get_db)):
    _check_staff_fields(db, body.job_title, body.employment_type, body.language, body.home_room_id)
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "email already in use")
    temp = secrets.token_urlsafe(12)
    u = User(
        email=body.email.lower(), name=body.name, role=JOB_TITLE_ROLE[body.job_title],
        language=body.language, password_hash=hash_password(temp), must_change_password=True,
    )  # fmt: skip
    db.add(u)
    db.flush()
    p = StaffProfile(
        user_id=u.id, job_title=body.job_title, employment_type=body.employment_type,
        start_date=body.start_date, phone=body.phone, max_weekly_hours=body.max_weekly_hours,
        hourly_rate_cents=round(body.hourly_rate * 100) if body.hourly_rate is not None else None,
        home_room_id=body.home_room_id, notes=body.notes,
        clock_required=body.job_title != "director",  # the director is salaried
    )  # fmt: skip
    db.add(p)
    db.flush()
    audit.log(db, actor, "create", "staff", u.id, after=_manager_row(p))
    db.commit()
    return {**_manager_row(p), "temporary_password": temp}


@router.get("/staff/{user_id}")
def staff_detail(user_id: int, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    p = _profile(db, user_id)
    return {**_manager_row(p), **_self_extras(db, p)}


@router.patch("/staff/{user_id}")
def edit_staff(
    user_id: int,
    body: StaffPatch,
    actor: User = Depends(ADMIN_DIRECTOR),
    db: Session = Depends(get_db),
):
    p = _profile(db, user_id)
    data = body.model_dump(exclude_unset=True)
    _check_staff_fields(
        db,
        data.get("job_title"),
        data.get("employment_type"),
        data.get("language"),
        data.get("home_room_id"),
    )
    if p.user.role == Role.ADMIN:
        raise HTTPException(422, "administrator accounts are managed under Users")
    before = _manager_row(p)
    if "hourly_rate" in data:
        rate = data.pop("hourly_rate")
        p.hourly_rate_cents = round(rate * 100) if rate is not None else None
    if "name" in data and data["name"]:
        p.user.name = data.pop("name")
    if "language" in data and data["language"]:
        p.user.language = data.pop("language")
    if "active" in data and data["active"] is not None:
        p.user.active = data.pop("active")
    if "job_title" in data and data["job_title"]:
        p.job_title = data.pop("job_title")
        p.user.role = JOB_TITLE_ROLE[p.job_title]
    for k, v in data.items():
        setattr(p, k, v)
    audit.log(db, actor, "update", "staff", user_id, before, _manager_row(p))
    db.commit()
    return _manager_row(p)


# ---------- own view (no pay) ----------
def _self_extras(db: Session, p: StaffProfile) -> dict:
    today = _today(db)
    windows = (
        db.query(AvailabilityWindow)
        .filter_by(user_id=p.user_id)
        .order_by(AvailabilityWindow.weekday, AvailabilityWindow.start_time)
    )
    exc = (
        db.query(AvailabilityException)
        .filter_by(user_id=p.user_id)
        .order_by(AvailabilityException.start_date)
    )
    reqs = (
        db.query(ChangeRequest)
        .filter_by(user_id=p.user_id)
        .order_by(ChangeRequest.id.desc())
        .limit(30)
    )
    return {
        "training": [i.as_dict() for i in training.person_items(db, p, today)],
        "availability": [
            {"weekday": w.weekday, "start": _hhmm(w.start_time), "end": _hhmm(w.end_time)}
            for w in windows
        ],
        "exceptions": [
            {
                "id": e.id,
                "kind": e.kind,
                "start_date": e.start_date,
                "end_date": e.end_date,
                "start": _hhmm(e.start_time),
                "end": _hhmm(e.end_time),
                "reason": e.reason,
            }
            for e in exc
        ],  # fmt: skip
        "requests": [_request_row(r) for r in reqs],
    }


@router.get("/me/profile")
def my_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.query(StaffProfile).filter_by(user_id=user.id).one_or_none()
    if p is None:
        return {
            "user_id": user.id,
            "name": user.name,
            "role": user.role,
            "training": [],
            "availability": [],
            "exceptions": [],
            "requests": [],
        }
    return {**_base(p), **_self_extras(db, p)}


# ---------- availability and time off ----------
class Window(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start: dt.time
    end: dt.time

    @model_validator(mode="after")
    def _order(self):
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class RequestIn(BaseModel):
    kind: str
    note: str | None = Field(default=None, max_length=500)
    windows: list[Window] | None = None  # weekly
    start_date: dt.date | None = None  # time_off, unavailable
    end_date: dt.date | None = None
    start: dt.time | None = None  # unavailable, part of the day
    end: dt.time | None = None

    @model_validator(mode="after")
    def _check(self):
        if self.kind not in REQUEST_KINDS:
            raise ValueError(f"kind must be one of {', '.join(REQUEST_KINDS)}")
        if self.kind == "weekly":
            if self.windows is None:
                raise ValueError(
                    "send the whole weekly pattern as windows (an empty list means not available)"
                )
        else:
            if not self.start_date or not self.end_date or self.end_date < self.start_date:
                raise ValueError("start_date and end_date are required, end not before start")
            if (self.start is None) != (self.end is None) or (
                self.start and self.end and self.end <= self.start
            ):
                raise ValueError(
                    "give both start and end times, end after start, or neither for all day"
                )
        return self


def _summary(r: ChangeRequest) -> str:
    d = r.data
    if r.kind == "weekly":
        n = len(d.get("windows", []))
        return (
            f"a new weekly availability pattern ({n} blocks)"
            if n
            else "a weekly pattern with no availability"
        )
    when = (
        d["start_date"]
        if d["start_date"] == d["end_date"]
        else f"{d['start_date']} to {d['end_date']}"
    )
    label = "time off" if r.kind == "time_off" else "unavailable"
    return f"{label} {when}"


def _request_row(r: ChangeRequest) -> dict:
    return {
        "id": r.id, "user_id": r.user_id, "kind": r.kind, "data": r.data, "note": r.note,
        "status": r.status, "created_at": r.created_at, "decided_at": r.decided_at,
        "decision_note": r.decision_note, "summary": _summary(r),
    }  # fmt: skip


def _data(body: RequestIn) -> dict:
    if body.kind == "weekly":
        return {
            "windows": [
                {"weekday": w.weekday, "start": _hhmm(w.start), "end": _hhmm(w.end)}
                for w in body.windows or []
            ]
        }
    return {
        "start_date": body.start_date.isoformat() if body.start_date else None,
        "end_date": body.end_date.isoformat() if body.end_date else None,
        "start": _hhmm(body.start), "end": _hhmm(body.end),
    }  # fmt: skip


def _mail(db: Session, users: list[User], template: str, key: str, ctx: dict) -> None:
    EmailRun(db, utcnow()).staff(users, template, key, ctx)


def _apply(db: Session, r: ChangeRequest) -> None:
    if r.kind == "weekly":
        _set_weekly(db, r.user_id, r.data["windows"])
    else:
        d = r.data
        db.add(AvailabilityException(
            user_id=r.user_id, kind=r.kind, start_date=dt.date.fromisoformat(d["start_date"]),
            end_date=dt.date.fromisoformat(d["end_date"]),
            start_time=dt.time.fromisoformat(d["start"]) if d.get("start") else None,
            end_time=dt.time.fromisoformat(d["end"]) if d.get("end") else None,
            reason=r.note,
        ))  # fmt: skip


def _set_weekly(db: Session, user_id: int, windows: list[dict]) -> None:
    db.query(AvailabilityWindow).filter_by(user_id=user_id).delete()
    for w in windows:
        db.add(AvailabilityWindow(
            user_id=user_id, weekday=w["weekday"],
            start_time=dt.time.fromisoformat(w["start"]), end_time=dt.time.fromisoformat(w["end"]),
        ))  # fmt: skip


@router.post("/me/requests", status_code=201)
def submit_request(
    body: RequestIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    r = ChangeRequest(user_id=user.id, kind=body.kind, data=_data(body), note=body.note)
    db.add(r)
    db.flush()
    managers = (
        db.query(User)
        .filter(User.active.is_(True), User.role.in_((Role.DIRECTOR, Role.OFFICE)))
        .all()
    )
    ctx = {"staff_name": user.name, "request_summary": _summary(r)}
    _mail(db, managers, "change_request_submitted", f"chreq-{r.id}-submitted", ctx)
    db.commit()
    return _request_row(r)


@router.post("/me/requests/{request_id}/cancel")
def cancel_request(
    request_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    r = db.get(ChangeRequest, request_id)
    if r is None or r.user_id != user.id:
        raise HTTPException(404, "request not found")
    if r.status != "pending":
        raise HTTPException(422, "only pending requests can be cancelled")
    r.status = "cancelled"
    db.commit()
    return _request_row(r)


@router.get("/requests")
def list_requests(
    status: str = "pending", user: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    names = {u.id: u.name for u in db.query(User)}
    q = db.query(ChangeRequest).filter(ChangeRequest.status == status).order_by(ChangeRequest.id)
    return [{**_request_row(r), "name": names.get(r.user_id)} for r in q]


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=500)


@router.post("/requests/{request_id}/decide")
def decide_request(
    request_id: int,
    body: DecisionIn,
    actor: User = Depends(MANAGERS),
    db: Session = Depends(get_db),
):
    r = db.get(ChangeRequest, request_id)
    if r is None:
        raise HTTPException(404, "request not found")
    if r.status != "pending":
        raise HTTPException(422, f"this request was already {r.status}")
    r.status = "approved" if body.approve else "denied"
    r.decided_by_id, r.decided_at, r.decision_note = actor.id, utcnow(), body.note
    if body.approve:
        _apply(db, r)
    audit.log(
        db, actor, r.status, "change_request", r.id, after={"user": r.user_id, "kind": r.kind}
    )
    staff = db.get(User, r.user_id)
    if staff:
        ctx = {
            "staff_name": staff.name, "request_summary": _summary(r), "decision": r.status,
            "decision_note": body.note or "Thank you.", "director_name": get_setting(db, "director_display_name"),
        }  # fmt: skip
        _mail(db, [staff], "change_request_decision", f"chreq-{r.id}-decision", ctx)
    db.commit()
    return _request_row(r)


class WeeklyIn(BaseModel):
    windows: list[Window]


@router.put("/staff/{user_id}/availability")
def set_availability(
    user_id: int, body: WeeklyIn, actor: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    """A manager can set the weekly pattern directly (no request needed)."""
    _profile(db, user_id)
    _set_weekly(
        db,
        user_id,
        [
            {"weekday": w.weekday, "start": _hhmm(w.start), "end": _hhmm(w.end)}
            for w in body.windows
        ],
    )
    audit.log(db, actor, "availability", "staff", user_id, after={"blocks": len(body.windows)})
    db.commit()
    return {"ok": True}


@router.delete("/availability-exceptions/{exception_id}")
def delete_exception(
    exception_id: int, actor: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    e = db.get(AvailabilityException, exception_id)
    if e is None:
        raise HTTPException(404, "not found")
    audit.log(
        db,
        actor,
        "delete",
        "availability_exception",
        e.id,
        before={"user": e.user_id, "kind": e.kind},
    )
    db.delete(e)
    db.commit()
    return {"ok": True}


# ---------- training types ----------
class TypeIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = "training"
    renewal_months: int | None = Field(default=None, ge=1, le=240)
    due_days_after_start: int | None = Field(default=None, ge=0, le=730)
    hours_required: float | None = Field(default=None, gt=0)
    counts_hours: bool = False
    required_job_titles: list[str] = []
    safety_critical: bool = False
    active: bool = True


def _type_row(t: TrainingType) -> dict:
    return {
        "id": t.id, "name": t.name, "kind": t.kind, "renewal_months": t.renewal_months,
        "due_days_after_start": t.due_days_after_start, "hours_required": t.hours_required,
        "counts_hours": t.counts_hours, "required_job_titles": t.required_job_titles,
        "safety_critical": t.safety_critical, "active": t.active,
    }  # fmt: skip


def _check_type(body: TypeIn) -> None:
    if body.kind not in ("training", "record"):
        raise HTTPException(422, "kind must be training or record")
    bad = [j for j in body.required_job_titles if j not in JOB_TITLES]
    if bad:
        raise HTTPException(422, f"unknown job titles: {', '.join(bad)}")


@router.get("/training/types")
def list_types(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    return [
        _type_row(t)
        for t in db.query(TrainingType).order_by(TrainingType.sort_order, TrainingType.id)
    ]


@router.post("/training/types", status_code=201)
def add_type(body: TypeIn, actor: User = Depends(ADMIN_DIRECTOR), db: Session = Depends(get_db)):
    _check_type(body)
    if db.query(TrainingType).filter_by(name=body.name).first():
        raise HTTPException(409, "a type with this name already exists")
    nxt = (db.query(TrainingType).count()) + 1
    t = TrainingType(**body.model_dump(), sort_order=nxt)
    db.add(t)
    db.flush()
    audit.log(db, actor, "create", "training_type", t.id, after=_type_row(t))
    db.commit()
    return _type_row(t)


@router.put("/training/types/{type_id}")
def edit_type(
    type_id: int, body: TypeIn, actor: User = Depends(ADMIN_DIRECTOR), db: Session = Depends(get_db)
):
    _check_type(body)
    t = db.get(TrainingType, type_id)
    if t is None:
        raise HTTPException(404, "type not found")
    clash = (
        db.query(TrainingType)
        .filter(TrainingType.name == body.name, TrainingType.id != type_id)
        .first()
    )
    if clash:
        raise HTTPException(409, "a type with this name already exists")
    before = _type_row(t)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    audit.log(db, actor, "update", "training_type", t.id, before, _type_row(t))
    db.commit()
    return _type_row(t)


# ---------- records and certificates ----------
class RecordIn(BaseModel):
    user_id: int
    type_id: int
    completed_on: dt.date
    provider: str | None = Field(default=None, max_length=200)
    expires_on: dt.date | None = None
    hours: float | None = Field(default=None, gt=0, le=1000)
    notes: str | None = Field(default=None, max_length=500)


def _record_row(r: TrainingRecord) -> dict:
    return {
        "id": r.id, "user_id": r.user_id, "type_id": r.type_id, "completed_on": r.completed_on,
        "provider": r.provider, "expires_on": r.expires_on, "hours": r.hours,
        "has_certificate": bool(r.certificate_file), "certificate_name": r.certificate_name, "notes": r.notes,
    }  # fmt: skip


@router.get("/staff/{user_id}/training/records")
def person_records(user_id: int, user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    _profile(db, user_id)
    q = (
        db.query(TrainingRecord)
        .filter_by(user_id=user_id)
        .order_by(TrainingRecord.completed_on.desc())
    )
    return [_record_row(r) for r in q]


@router.post("/training/records", status_code=201)
def add_record(body: RecordIn, actor: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    _profile(db, body.user_id)
    t = db.get(TrainingType, body.type_id)
    if t is None:
        raise HTTPException(404, "training type not found")
    if body.completed_on > _today(db) + dt.timedelta(days=1):
        raise HTTPException(422, "completion date is in the future")
    if t.counts_hours and body.hours is None:
        raise HTTPException(422, "this type counts hours: enter the hours completed")
    expires = body.expires_on or training.expiry_for(t, body.completed_on)
    if expires and expires < body.completed_on:
        raise HTTPException(422, "expiry is before the completion date")
    r = TrainingRecord(
        user_id=body.user_id, type_id=t.id, completed_on=body.completed_on, provider=body.provider,
        expires_on=expires, hours=body.hours, notes=body.notes, created_by_id=actor.id,
    )  # fmt: skip
    db.add(r)
    db.flush()
    audit.log(db, actor, "create", "training_record", r.id, after=_record_row(r))
    db.commit()
    return _record_row(r)


@router.delete("/training/records/{record_id}")
def delete_record(
    record_id: int, actor: User = Depends(ADMIN_DIRECTOR), db: Session = Depends(get_db)
):
    r = db.get(TrainingRecord, record_id)
    if r is None:
        raise HTTPException(404, "record not found")
    audit.log(db, actor, "delete", "training_record", r.id, before=_record_row(r))
    _remove_file(r)
    db.delete(r)
    db.commit()
    return {"ok": True}


MAGIC = [
    (b"%PDF", "pdf", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "png", "image/png"),
    (b"\xff\xd8\xff", "jpg", "image/jpeg"),
]


def _dir() -> Path:
    d = Path(get_config().upload_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _remove_file(r: TrainingRecord) -> None:
    if r.certificate_file:
        (_dir() / r.certificate_file).unlink(missing_ok=True)
        r.certificate_file = r.certificate_name = None


@router.post("/training/records/{record_id}/certificate")
async def upload_certificate(
    record_id: int, file: UploadFile, actor: User = Depends(MANAGERS), db: Session = Depends(get_db)
):
    r = db.get(TrainingRecord, record_id)
    if r is None:
        raise HTTPException(404, "record not found")
    limit = int(get_setting(db, "certificate_max_mb")) * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"file is larger than {limit // (1024 * 1024)} MB")
    kind = next((ext for magic, ext, _ in MAGIC if data.startswith(magic)), None)
    if kind is None:
        raise HTTPException(422, "upload a PDF, PNG or JPEG file")
    _remove_file(r)
    stored = f"{uuid.uuid4().hex}.{kind}"
    (_dir() / stored).write_bytes(data)
    shown = (file.filename or f"certificate.{kind}").replace("\\", "/").split("/")[-1][:200]
    r.certificate_file, r.certificate_name = stored, shown
    audit.log(db, actor, "upload", "training_record", r.id, after={"file": shown})
    db.commit()
    return _record_row(r)


@router.get("/training/records/{record_id}/certificate")
def download_certificate(
    record_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    r = db.get(TrainingRecord, record_id)
    if (
        r is None
        or not r.certificate_file
        or (user.role not in Role.MANAGERS and r.user_id != user.id)
    ):
        raise HTTPException(404, "certificate not found")
    path = _dir() / r.certificate_file
    if not path.exists():
        raise HTTPException(404, "certificate file is missing")
    mime = next(
        (m for _, ext, m in MAGIC if r.certificate_file.endswith("." + ext)),
        "application/octet-stream",
    )
    return FileResponse(path, media_type=mime, filename=r.certificate_name or r.certificate_file)


# ---------- matrix, export ----------
@router.get("/training/matrix")
def compliance_matrix(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    return training.matrix(db, _today(db))


def _safe_cell(v) -> str:
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


@router.get("/training/export.csv")
def export_csv(user: User = Depends(MANAGERS), db: Session = Depends(get_db)):
    """One row per person and required item, for a licensing visit. No pay data."""
    today = _today(db)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(
        [
            "Staff",
            "Job title",
            "Start date",
            "Item",
            "Type",
            "Status",
            "Completed",
            "Expires",
            "Days left",
            "Provider",
            "Detail",
        ]
    )
    for p in db.query(StaffProfile).join(User).filter(User.active.is_(True)).order_by(User.name):
        for it in training.person_items(db, p, today):
            provider = None
            if it.record_id:
                rec = db.get(TrainingRecord, it.record_id)
                provider = rec.provider if rec else None
            w.writerow([_safe_cell(x) for x in (
                p.user.name, p.job_title, p.start_date, it.type_name, it.kind, it.status,
                it.completed_on, it.expires_on, it.days_left, provider, it.detail,
            )])  # fmt: skip
    return Response(
        out.getvalue(), media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="training-{today}.csv"'},
    )  # fmt: skip


@router.post("/training/alerts/run")
def run_alerts(user: User = Depends(ADMIN_DIRECTOR), db: Session = Depends(get_db)):
    return training.run_training_alerts(db)
