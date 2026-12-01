"""Phase 6: classroom routines and daily tasks."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_roles
from ..models import Role, Room, RoutineTask, TaskAssignment, User, utcnow
from ..services import audit, classroom
from ..services import timeclock as tc
from ..services.classroom import TaskError

router = APIRouter(prefix="/api/tasks", tags=["classroom tasks"])
MANAGERS = require_roles(*Role.MANAGERS)
DIRECTOR = require_roles(Role.ADMIN, Role.DIRECTOR)


def _guard(fn, *args):
    try:
        return fn(*args)
    except TaskError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


def _today(db: Session) -> dt.date:
    return utcnow().astimezone(tc.tz(db)).date()


# ---------------------------------------------------------------- views
@router.get("/me")
def my_day(
    date: dt.date | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    return classroom.my_day(db, user, date or _today(db), utcnow())


@router.get("/board")
def board(
    date: dt.date | None = None, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    return classroom.day_board(db, date or _today(db), utcnow())


@router.get("/attention")
def attention(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    return classroom.attention(db, _today(db), utcnow())


# ---------------------------------------------------------------- tick off
class DoneIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)


class ReassignIn(BaseModel):
    user_id: int | None = None


@router.post("/assignments/{assignment_id}/done")
def done(
    assignment_id: int,
    body: DoneIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    return _guard(classroom.mark_done, db, assignment_id, user, body.note, utcnow())


@router.post("/assignments/{assignment_id}/undo")
def undo(
    assignment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    return _guard(classroom.undo, db, assignment_id, user, utcnow())


@router.post("/assignments/{assignment_id}/take")
def take(
    assignment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    return _guard(classroom.take, db, assignment_id, user, utcnow())


@router.post("/assignments/{assignment_id}/reassign")
def reassign(
    assignment_id: int,
    body: ReassignIn,
    db: Session = Depends(get_db),
    actor: User = Depends(MANAGERS),
) -> dict:
    return _guard(classroom.reassign, db, assignment_id, body.user_id, actor, utcnow())


@router.get("/staff")
def room_staff(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    """People a manager may hand a task to."""
    return [
        {"id": u.id, "name": u.name}
        for u in db.query(User)
        .filter(User.active.is_(True), User.role.in_((Role.TEACHER, Role.SUBSTITUTE, Role.DIRECTOR, Role.OFFICE)))
        .order_by(User.name)
    ]  # fmt: skip


# ---------------------------------------------------------------- routine editor
class RoutineIn(BaseModel):
    room_id: int
    name: str = Field(min_length=1, max_length=120)
    time_of_day: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    parts: int = Field(default=1, ge=1, le=8)
    part_label: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=300)
    active: bool = True


def _routine_row(t: RoutineTask) -> dict:
    return {
        "id": t.id, "room_id": t.room_id, "room": t.room.name, "name": t.name,
        "time_of_day": t.time_of_day.strftime("%H:%M"), "parts": t.parts,
        "part_label": t.part_label, "notes": t.notes, "active": t.active, "confirmed": t.confirmed,
    }  # fmt: skip


def _hm(text: str) -> dt.time:
    h, m = text.split(":")
    return dt.time(int(h), int(m))


@router.get("/routines")
def routines(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    rows = db.query(RoutineTask).join(Room).order_by(Room.sort_order, RoutineTask.time_of_day, RoutineTask.id)  # fmt: skip
    return [_routine_row(t) for t in rows]


@router.post("/routines", status_code=201)
def add_routine(
    body: RoutineIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    if db.get(Room, body.room_id) is None:
        raise HTTPException(404, "room not found")
    t = RoutineTask(
        room_id=body.room_id, name=body.name.strip(), time_of_day=_hm(body.time_of_day),
        parts=body.parts, part_label=body.part_label, notes=body.notes, active=body.active,
        confirmed=actor.role in (Role.ADMIN, Role.DIRECTOR),
    )  # fmt: skip
    db.add(t)
    db.flush()
    audit.log(db, actor, "routine_add", "routine_task", t.id, None, _routine_row(t))
    db.commit()
    return _routine_row(t)


@router.put("/routines/{task_id}")
def edit_routine(
    task_id: int, body: RoutineIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    t = db.get(RoutineTask, task_id)
    if t is None:
        raise HTTPException(404, "task not found")
    before = _routine_row(t)
    t.room_id, t.name, t.time_of_day = body.room_id, body.name.strip(), _hm(body.time_of_day)
    t.parts, t.part_label, t.notes, t.active = body.parts, body.part_label, body.notes, body.active
    t.confirmed = actor.role in (
        Role.ADMIN,
        Role.DIRECTOR,
    )  # an office edit needs the director again
    audit.log(db, actor, "routine_edit", "routine_task", t.id, before, _routine_row(t))
    db.commit()
    classroom.generate_day(db, _today(db))
    return _routine_row(t)


@router.post("/routines/{task_id}/confirm")
def confirm_routine(
    task_id: int, db: Session = Depends(get_db), actor: User = Depends(DIRECTOR)
) -> dict:
    t = db.get(RoutineTask, task_id)
    if t is None:
        raise HTTPException(404, "task not found")
    t.confirmed = True
    audit.log(db, actor, "routine_confirm", "routine_task", t.id)
    db.commit()
    return _routine_row(t)


@router.post("/routines/confirm-room/{room_id}")
def confirm_room(
    room_id: int, db: Session = Depends(get_db), actor: User = Depends(DIRECTOR)
) -> dict:
    rows = db.query(RoutineTask).filter_by(room_id=room_id).all()
    for t in rows:
        t.confirmed = True
    audit.log(db, actor, "routine_confirm_room", "room", room_id)
    db.commit()
    return {"confirmed": len(rows)}


@router.delete("/routines/{task_id}", status_code=204)
def delete_routine(
    task_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> None:
    t = db.get(RoutineTask, task_id)
    if t is None:
        raise HTTPException(404, "task not found")
    if db.query(TaskAssignment).filter_by(task_id=t.id).first():
        t.active = False  # history stays; the task just stops being assigned
        audit.log(db, actor, "routine_deactivate", "routine_task", t.id)
    else:
        audit.log(db, actor, "routine_delete", "routine_task", t.id, _routine_row(t))
        db.delete(t)
    db.commit()
    classroom.generate_day(db, _today(db))
