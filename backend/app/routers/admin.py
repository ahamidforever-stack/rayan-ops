"""Users, settings, rooms, closed days, room combinations, audit log."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_roles
from ..models import (
    AuditEntry,
    ClosedDay,
    Role,
    Room,
    RoomCombination,
    Setting,
    User,
    utcnow,
)
from ..security import hash_password
from ..services import audit
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["admin"])

ADMIN = require_roles(Role.ADMIN)
ADMIN_DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)
MANAGERS = require_roles(*Role.MANAGERS)


# ---------- users ----------
class UserIn(BaseModel):
    email: EmailStr
    name: str
    role: str
    language: str = "en"
    password: str = Field(min_length=12)


class UserPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    language: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, min_length=12)


def _user_row(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name, "role": u.role,
        "language": u.language, "active": u.active, "totp_enabled": u.totp_enabled,
    }  # fmt: skip


@router.get("/users")
def list_users(db: Session = Depends(get_db), _: User = Depends(ADMIN)):
    return [_user_row(u) for u in db.query(User).order_by(User.name)]


@router.post("/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), actor: User = Depends(ADMIN)):
    if body.role not in Role.ALL:
        raise HTTPException(422, f"role must be one of {', '.join(Role.ALL)}")
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "email already in use")
    u = User(
        email=body.email.lower(), name=body.name, role=body.role,
        language=body.language, password_hash=hash_password(body.password),
    )  # fmt: skip
    db.add(u)
    db.flush()
    audit.log(db, actor, "create", "user", u.id, after=_user_row(u))
    db.commit()
    return _user_row(u)


@router.patch("/users/{user_id}")
def update_user(
    user_id: int, body: UserPatch, db: Session = Depends(get_db), actor: User = Depends(ADMIN)
):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "no such user")
    before = _user_row(u)
    data = body.model_dump(exclude_unset=True)
    if "role" in data and data["role"] not in Role.ALL:
        raise HTTPException(422, "unknown role")
    if "password" in data:
        u.password_hash = hash_password(data.pop("password"))
        u.sessions_valid_after = utcnow()
    for k, v in data.items():
        setattr(u, k, v)
    audit.log(db, actor, "update", "user", u.id, before, _user_row(u))
    db.commit()
    return _user_row(u)


# ---------- settings ----------
class SettingIn(BaseModel):
    value: object


@router.get("/settings")
def list_settings(db: Session = Depends(get_db), _: User = Depends(MANAGERS)):
    return [
        {
            "key": s.key, "value": s.value, "scope": s.scope, "description": s.description,
            "needs_director_confirmation": s.needs_director_confirmation,
        }
        for s in db.query(Setting).order_by(Setting.key)
    ]  # fmt: skip


@router.put("/settings/{key}")
def update_setting(
    key: str,
    body: SettingIn,
    db: Session = Depends(get_db),
    actor: User = Depends(ADMIN_DIRECTOR),
):
    s = db.get(Setting, key)
    if not s:
        raise HTTPException(404, "no such setting")
    if s.scope == "system" and actor.role != Role.ADMIN:
        raise HTTPException(403, "only the admin can change system settings")
    if key == "licensed_capacity" and not isinstance(body.value, int):
        raise HTTPException(422, "capacity must be a whole number")
    before = s.value
    s.value = body.value
    s.needs_director_confirmation = (
        False if actor.role == Role.DIRECTOR else s.needs_director_confirmation
    )
    audit.log(db, actor, "update", "setting", key, before, body.value)
    db.commit()
    return {"key": key, "value": s.value}


# ---------- rooms ----------
class RoomPatch(BaseModel):
    capacity: int | None = Field(default=None, ge=0, le=500)
    age_min_months: int | None = None
    age_max_months: int | None = None
    ratio_children: int | None = Field(default=None, ge=1, le=30)
    mixed_ratio_children: int | None = Field(default=None, ge=1, le=30)
    max_group_size: int | None = Field(default=None, ge=1)


def _room_row(r: Room) -> dict:
    return {
        "id": r.id, "name": r.name, "capacity": r.capacity,
        "age_min_months": r.age_min_months, "age_max_months": r.age_max_months,
        "ratio": f"1:{r.ratio_children}", "ratio_children": r.ratio_children,
        "mixed_ratio_children": r.mixed_ratio_children, "max_group_size": r.max_group_size,
    }  # fmt: skip


@router.get("/rooms")
def list_rooms(db: Session = Depends(get_db), _: User = Depends(current_user)):
    rooms = db.query(Room).order_by(Room.sort_order).all()
    total = sum(r.capacity for r in rooms)
    licensed = get_setting(db, "licensed_capacity")
    return {
        "rooms": [_room_row(r) for r in rooms],
        "total_capacity": total,
        "licensed_capacity": licensed,
        "capacity_matches_license": total == licensed,
    }


@router.put("/rooms/{room_id}")
def update_room(
    room_id: int,
    body: RoomPatch,
    db: Session = Depends(get_db),
    actor: User = Depends(ADMIN_DIRECTOR),
):
    r = db.get(Room, room_id)
    if not r:
        raise HTTPException(404, "no such room")
    before = _room_row(r)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    audit.log(db, actor, "update", "room", r.id, before, _room_row(r))
    db.commit()
    return _room_row(r)


# ---------- closed days ----------
class ClosedDayIn(BaseModel):
    date: dt.date
    reason: str = ""


@router.get("/closed-days")
def list_closed(db: Session = Depends(get_db), _: User = Depends(current_user)):
    return [{"id": c.id, "date": c.date.isoformat(), "reason": c.reason}
            for c in db.query(ClosedDay).order_by(ClosedDay.date)]  # fmt: skip


@router.post("/closed-days", status_code=201)
def add_closed(body: ClosedDayIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)):
    if db.query(ClosedDay).filter_by(date=body.date).first():
        raise HTTPException(409, "that day is already marked closed")
    c = ClosedDay(date=body.date, reason=body.reason)
    db.add(c)
    db.flush()
    audit.log(
        db, actor, "create", "closed_day", c.id, after={"date": body.date, "reason": body.reason}
    )
    db.commit()
    return {"id": c.id, "date": c.date.isoformat(), "reason": c.reason}


@router.delete("/closed-days/{cid}", status_code=204)
def remove_closed(cid: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)):
    c = db.get(ClosedDay, cid)
    if not c:
        raise HTTPException(404, "no such closed day")
    audit.log(db, actor, "delete", "closed_day", c.id, before={"date": c.date, "reason": c.reason})
    db.delete(c)
    db.commit()


# ---------- room combinations ----------
class CombinationIn(BaseModel):
    room_ids: list[int] = Field(min_length=2)
    weekdays: list[int]
    start_time: str = Field(pattern=r"^\d\d:\d\d$")
    end_time: str = Field(pattern=r"^\d\d:\d\d$")


@router.get("/room-combinations")
def list_combos(db: Session = Depends(get_db), _: User = Depends(ADMIN_DIRECTOR)):
    return [
        {"id": c.id, "room_ids": c.room_ids, "weekdays": c.weekdays,
         "start_time": c.start_time, "end_time": c.end_time}
        for c in db.query(RoomCombination)
    ]  # fmt: skip


@router.post("/room-combinations", status_code=201)
def add_combo(
    body: CombinationIn, db: Session = Depends(get_db), actor: User = Depends(ADMIN_DIRECTOR)
):
    if any(d not in range(0, 5) for d in body.weekdays):
        raise HTTPException(422, "weekdays are 0 (Monday) to 4 (Friday)")
    if body.start_time >= body.end_time:
        raise HTTPException(422, "start must be before end")
    c = RoomCombination(**body.model_dump())
    db.add(c)
    db.flush()
    audit.log(db, actor, "create", "room_combination", c.id, after=body.model_dump())
    db.commit()
    return {"id": c.id, **body.model_dump()}


@router.delete("/room-combinations/{cid}")
def delete_combo(cid: int, db: Session = Depends(get_db), actor: User = Depends(ADMIN_DIRECTOR)):
    c = db.get(RoomCombination, cid)
    if c is None:
        raise HTTPException(404, "combination not found")
    audit.log(db, actor, "delete", "room_combination", c.id, before={"room_ids": c.room_ids})
    db.delete(c)
    db.commit()
    return {"deleted": cid}


# ---------- audit ----------
@router.get("/audit")
def list_audit(
    entity: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    _: User = Depends(ADMIN_DIRECTOR),
):
    q = db.query(AuditEntry).order_by(AuditEntry.id.desc())
    if entity:
        q = q.filter_by(entity=entity)
    return [
        {"id": a.id, "at": a.at.isoformat(), "user_id": a.user_id, "action": a.action,
         "entity": a.entity, "entity_id": a.entity_id, "before": a.before, "after": a.after}
        for a in q.limit(min(limit, 500))
    ]  # fmt: skip
