"""Weekly schedules: solve, edit with live checks, publish, swaps, call-outs, cost, sign-in."""

import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import current_user, require_roles
from ..models import Role, Schedule, Setting, Shift, ShiftSwap, StaffProfile, User, utcnow
from ..services import audit, daily
from ..services import push as push_svc
from ..services import requirements as req
from ..services import scheduling as sch
from ..services.followups import EmailRun
from ..services.settings_service import get_setting

router = APIRouter(prefix="/api", tags=["scheduling"])
MANAGERS = require_roles(*Role.MANAGERS)
APPROVERS = require_roles(Role.ADMIN, Role.DIRECTOR, Role.OFFICE)


def _hhmm(t: dt.time | None) -> str | None:
    return t.strftime("%H:%M") if t else None


def _sched(db: Session, schedule_id: int) -> Schedule:
    s = db.get(Schedule, schedule_id)
    if s is None:
        raise HTTPException(404, "schedule not found")
    return s


def _shift(db: Session, shift_id: int) -> Shift:
    s = db.get(Shift, shift_id)
    if s is None:
        raise HTTPException(404, "shift not found")
    return s


def _shift_row(s: Shift) -> dict:
    return {
        "id": s.id, "user_id": s.user_id, "user": s.user.name, "date": s.date,
        "start": _hhmm(s.start_time), "end": _hhmm(s.end_time),
        "break_start": _hhmm(s.break_start), "break_end": _hhmm(s.break_end),
        "room_id": s.room_id, "label": s.label, "paid_hours": s.paid_hours, "source": s.source,
        "locked": s.locked, "status": s.status, "confirmed": s.confirmed_at is not None,
    }  # fmt: skip


def _detail(db: Session, s: Schedule) -> dict:
    ctx = sch.load_context(db)
    issues = sch.analyze(db, s, ctx)
    hours = sch.weekly_hours(sch.active_shifts(s))
    return {
        "id": s.id, "week_start": s.week_start, "status": s.status, "solver_status": s.solver_status,
        "published_at": s.published_at,
        "shifts": [_shift_row(x) for x in s.shifts],
        "issues": [i.as_dict() for i in issues],
        "errors": sum(1 for i in issues if i.severity == "error"),
        "warnings": sum(1 for i in issues if i.severity == "warning"),
        "hours": [
            {"user_id": uid, "name": ctx.staff[uid].name if uid in ctx.staff else str(uid),
             "hours": h, "cap": ctx.staff[uid].cap if uid in ctx.staff else None}
            for uid, h in sorted(hours.items())
        ],
        "staff": [
            {"user_id": st.user_id, "name": st.name, "job_title": st.job_title, "is_teacher": st.is_teacher,
             "has_pattern": ctx.has_pattern(st.user_id)}
            for st in ctx.staff.values()
        ],
    }  # fmt: skip


class ScheduleIn(BaseModel):
    week_start: dt.date

    @model_validator(mode="after")
    def _monday(self) -> "ScheduleIn":
        if self.week_start.weekday() != 0:
            raise ValueError("week_start must be a Monday")
        return self


@router.get("/schedules")
def list_schedules(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return [
        {
            "id": s.id,
            "week_start": s.week_start,
            "status": s.status,
            "solver_status": s.solver_status,
        }
        for s in db.query(Schedule).order_by(Schedule.week_start.desc())
    ]


@router.post("/schedules", status_code=201)
def create_schedule(
    body: ScheduleIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    if db.query(Schedule).filter_by(week_start=body.week_start).first():
        raise HTTPException(409, "that week already has a schedule")
    s = Schedule(week_start=body.week_start, status="draft")
    db.add(s)
    db.flush()
    audit.log(db, actor, "create", "schedule", s.id, after={"week": body.week_start})
    db.commit()
    return _detail(db, s)


@router.get("/schedules/{schedule_id}")
def get_schedule(
    schedule_id: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    return _detail(db, _sched(db, schedule_id))


@router.post("/schedules/{schedule_id}/solve")
def solve(schedule_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)) -> dict:
    s = _sched(db, schedule_id)
    if s.status == "published":
        raise HTTPException(409, "this week is already published; unpublish by editing shifts is not allowed, create changes as call-outs or swaps")  # fmt: skip
    result = sch.solve(db, s)
    s.solver_status = result.status
    s.solved_at = utcnow()
    audit.log(db, actor, "solve", "schedule", s.id, after={"status": result.status})
    db.commit()
    return _detail(db, s)


class ShiftIn(BaseModel):
    user_id: int
    date: dt.date
    start: dt.time
    end: dt.time
    break_start: dt.time | None = None
    break_end: dt.time | None = None
    room_id: int | None = None
    label: str | None = None


def _paid(start: dt.time, end: dt.time, bs: dt.time | None, be: dt.time | None) -> float:
    total = (end.hour * 60 + end.minute) - (start.hour * 60 + start.minute)
    if bs and be:
        total -= (be.hour * 60 + be.minute) - (bs.hour * 60 + bs.minute)
    return total / 60


def _apply(db: Session, s: Shift, body: ShiftIn) -> None:
    if body.end <= body.start:
        raise HTTPException(422, "end must be after start")
    if (body.break_start is None) != (body.break_end is None):
        raise HTTPException(422, "give both break start and end, or neither")
    if body.break_start and body.break_end:
        if not (body.start <= body.break_start < body.break_end <= body.end):
            raise HTTPException(422, "the break must be inside the shift")
    if db.get(User, body.user_id) is None:
        raise HTTPException(422, "unknown staff member")
    s.user_id, s.date = body.user_id, body.date
    s.start_time, s.end_time = body.start, body.end
    s.break_start, s.break_end = body.break_start, body.break_end
    s.room_id, s.label = body.room_id, body.label or "custom"
    s.paid_hours = _paid(body.start, body.end, body.break_start, body.break_end)
    s.source, s.locked = "manual", True


def _editable(s: Schedule) -> None:
    if s.status == "published":
        raise HTTPException(409, "this week is published; use call-out or swap")


@router.post("/schedules/{schedule_id}/shifts", status_code=201)
def add_shift(
    schedule_id: int, body: ShiftIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    s = _sched(db, schedule_id)
    _editable(s)
    shift = Shift(schedule_id=s.id, user_id=body.user_id, date=body.date, start_time=body.start, end_time=body.end, paid_hours=0)  # fmt: skip
    _apply(db, shift, body)
    s.shifts.append(shift)
    db.flush()
    audit.log(
        db, actor, "create", "shift", shift.id, after={"user": body.user_id, "date": body.date}
    )
    db.commit()
    return _detail(db, s)


@router.put("/shifts/{shift_id}")
def edit_shift(
    shift_id: int, body: ShiftIn, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    shift = _shift(db, shift_id)
    _editable(shift.schedule)
    _apply(db, shift, body)
    audit.log(
        db, actor, "update", "shift", shift.id, after={"user": body.user_id, "date": body.date}
    )
    db.commit()
    return _detail(db, shift.schedule)


@router.delete("/shifts/{shift_id}")
def delete_shift(
    shift_id: int, db: Session = Depends(get_db), actor: User = Depends(MANAGERS)
) -> dict:
    shift = _shift(db, shift_id)
    s = shift.schedule
    _editable(s)
    audit.log(
        db, actor, "delete", "shift", shift.id, before={"user": shift.user_id, "date": shift.date}
    )
    s.shifts.remove(shift)
    db.commit()
    return _detail(db, s)


class PublishIn(BaseModel):
    acknowledge_errors: bool = False


def _ctx(db: Session) -> dict:
    return {"director_name": get_setting(db, "director_display_name")}


def _shift_text(s: Shift) -> str:
    text = f"{s.date:%a %b %d}: {_hhmm(s.start_time)}-{_hhmm(s.end_time)}"
    if s.room:
        text += f", {s.room.name}"
    if s.break_start and s.break_end:
        text += f" (break {_hhmm(s.break_start)}-{_hhmm(s.break_end)})"
    return text


@router.post("/schedules/{schedule_id}/publish")
def publish(
    schedule_id: int,
    body: PublishIn,
    db: Session = Depends(get_db),
    actor: User = Depends(MANAGERS),
) -> dict:
    s = _sched(db, schedule_id)
    issues = sch.analyze(db, s)
    errors = [i for i in issues if i.severity == "error"]
    if errors and not body.acknowledge_errors:
        raise HTTPException(409, {"message": "The schedule still has problems. Fix them or confirm to publish anyway.", "errors": [i.message for i in errors]})  # fmt: skip
    now = utcnow()
    s.status, s.published_at, s.published_by_id = "published", now, actor.id
    run = EmailRun(db, now)
    by_user: dict[int, list[Shift]] = {}
    for sh in sch.active_shifts(s):
        by_user.setdefault(sh.user_id, []).append(sh)
    stamp = now.strftime("%Y%m%d%H%M%S")
    for uid, shifts in by_user.items():
        user = db.get(User, uid)
        if user is None or not user.active:
            continue
        shifts.sort(key=lambda x: (x.date, x.start_time))
        ctx = {
            "staff_name": user.name, "week_label": f"{s.week_start:%b %d, %Y}",
            "shift_list": "\n".join(_shift_text(x) for x in shifts), **_ctx(db),
        }  # fmt: skip
        run.staff([user], "schedule_published", f"sched-{s.id}-{stamp}", ctx, attachments=daily.ics_attachment(db, shifts))  # fmt: skip
        push_svc.notify_user(db, uid, "staff_shift", now, f"sched-{s.id}-{stamp}-{uid}")
    audit.log(db, actor, "publish", "schedule", s.id, after={"errors_acknowledged": len(errors)})
    db.commit()
    return _detail(db, s)


# ---------------------------------------------------------------- shift patterns
DIRECTORS = require_roles(Role.ADMIN, Role.DIRECTOR)


class PatternIn(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    start: str = Field(pattern=r"^\d\d:\d\d$")
    paid_hours: float


def _patterns(db: Session) -> list[dict]:
    out = []
    after = float(get_setting(db, "break_required_after_hours"))
    brk = int(get_setting(db, "break_minutes"))
    for t in get_setting(db, "shift_templates"):
        start = req.hm(t["start"])
        paid = float(t["paid_hours"])
        span = int(paid * 60) + (brk if paid > after else 0)
        end = (start.hour * 60 + start.minute + span) % (24 * 60)
        out.append({"name": t["name"], "start": t["start"], "paid_hours": paid, "ends": f"{end // 60:02d}:{end % 60:02d}", "unpaid_break_minutes": brk if paid > after else 0})  # fmt: skip
    return out


@router.get("/shift-patterns")
def get_patterns(db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> list[dict]:
    return _patterns(db)


@router.put("/shift-patterns")
def put_patterns(
    body: list[PatternIn], db: Session = Depends(get_db), actor: User = Depends(DIRECTORS)
) -> list[dict]:
    items = [p.model_dump() for p in body]
    problems = sch.validate_templates(db, items)
    if problems:
        raise HTTPException(422, "; ".join(problems))
    s = db.get(Setting, "shift_templates")
    if s is None:
        raise HTTPException(404, "setting missing")
    before = s.value
    s.value = items
    if actor.role == Role.DIRECTOR:
        s.needs_director_confirmation = False
    audit.log(db, actor, "update", "shift_patterns", "shift_templates", before, items)
    db.commit()
    return _patterns(db)


# ---------------------------------------------------------------- call-out
@router.get("/shifts/{shift_id}/callout")
def callout_list(shift_id: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)) -> dict:
    shift = _shift(db, shift_id)
    ctx = sch.load_context(db)
    grid = ctx.grid
    blocks = sorted(sch.shift_blocks(shift, grid)) or [0]
    first, last = blocks[0], blocks[-1]
    lead = ctx.staff.get(shift.user_id).is_lead if shift.user_id in ctx.staff else False  # type: ignore[union-attr]
    cands = sch.candidates(ctx, shift.schedule, shift.date, first, last, leads_only=False, limit=20)
    cands = [c for c in cands if c["user_id"] != shift.user_id]
    if lead:
        for c in cands:
            c["is_lead"] = ctx.staff[c["user_id"]].is_lead
    return {"shift": _shift_row(shift), "candidates": cands}


class CalloutIn(BaseModel):
    replacement_user_id: int | None = None


@router.post("/shifts/{shift_id}/call-out")
def call_out(
    shift_id: int,
    body: CalloutIn,
    db: Session = Depends(get_db),
    actor: User = Depends(MANAGERS),
) -> dict:
    shift = _shift(db, shift_id)
    shift.status = "called_out"
    if body.replacement_user_id:
        if db.query(Shift).filter_by(schedule_id=shift.schedule_id, user_id=body.replacement_user_id, date=shift.date, status="scheduled").first():  # fmt: skip
            raise HTTPException(409, "that person already works that day")
        shift.schedule.shifts.append(Shift(
            schedule_id=shift.schedule_id, user_id=body.replacement_user_id, date=shift.date,
            start_time=shift.start_time, end_time=shift.end_time, break_start=shift.break_start,
            break_end=shift.break_end, room_id=shift.room_id, label=shift.label,
            paid_hours=shift.paid_hours, source="manual", locked=True,
        ))  # fmt: skip
        push_svc.notify_user(db, body.replacement_user_id, "staff_callout", utcnow(), f"callout-{shift.id}-{body.replacement_user_id}")  # fmt: skip
    audit.log(
        db, actor, "call_out", "shift", shift.id, after={"replacement": body.replacement_user_id}
    )
    db.commit()
    return _detail(db, shift.schedule)


# ---------------------------------------------------------------- cost
@router.get("/schedules/{schedule_id}/cost")
def labor_cost(
    schedule_id: int, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    s = _sched(db, schedule_id)
    rates = {p.user_id: p.hourly_rate_cents for p in db.query(StaffProfile)}
    by_day: dict[dt.date, int] = {}
    by_user: dict[int, dict] = {}
    missing = set()
    for sh in sch.active_shifts(s):
        rate = rates.get(sh.user_id)
        if rate is None:
            missing.add(sh.user.name)
            continue
        cents = round(sh.paid_hours * rate)
        by_day[sh.date] = by_day.get(sh.date, 0) + cents
        row = by_user.setdefault(
            sh.user_id, {"user_id": sh.user_id, "name": sh.user.name, "hours": 0.0, "cents": 0}
        )
        row["hours"] += sh.paid_hours
        row["cents"] += cents
    return {
        "week_start": s.week_start, "total_cents": sum(by_day.values()),
        "by_day": [{"date": d, "cents": c} for d, c in sorted(by_day.items())],
        "by_person": sorted(by_user.values(), key=lambda r: r["name"]),
        "missing_rate": sorted(missing),
    }  # fmt: skip


# ---------------------------------------------------------------- sign-in
@router.get("/schedules/{schedule_id}/signin")
def signin(
    schedule_id: int, date: dt.date, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> dict:
    return daily.signin_sheet(db, date, _sched(db, schedule_id).shifts)


@router.get("/schedules/{schedule_id}/signin.pdf")
def signin_pdf(
    schedule_id: int, date: dt.date, db: Session = Depends(get_db), _: User = Depends(MANAGERS)
) -> Response:
    pdf = daily.signin_pdf(db, date, _sched(db, schedule_id).shifts)
    return Response(pdf, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="signin-{date}.pdf"'})  # fmt: skip


# ---------------------------------------------------------------- my schedule
@router.get("/me/schedule")
def my_schedule(
    week_start: dt.date, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    s = db.query(Schedule).filter_by(week_start=week_start, status="published").first()
    shifts = [_shift_row(x) for x in (s.shifts if s else []) if x.user_id == user.id and x.status == "scheduled"]  # fmt: skip
    return {"week_start": week_start, "published": s is not None, "shifts": shifts}


@router.get("/me/schedule.ics")
def my_ics(db: Session = Depends(get_db), user: User = Depends(current_user)) -> Response:
    today = dt.date.today()
    shifts = (
        db.query(Shift)
        .join(Schedule)
        .filter(
            Schedule.status == "published",
            Shift.user_id == user.id,
            Shift.status == "scheduled",
            Shift.date >= today,
        )
        .all()  # fmt: skip
    )
    return Response(daily.ics(db, shifts), media_type="text/calendar")


@router.post("/me/shifts/{shift_id}/confirm")
def confirm(
    shift_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    shift = _shift(db, shift_id)
    if shift.user_id != user.id or shift.schedule.status != "published":
        raise HTTPException(404, "shift not found")
    shift.confirmed_at = shift.confirmed_at or utcnow()
    db.commit()
    return _shift_row(shift)


@router.get("/me/colleagues")
def colleagues(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    return [
        {"user_id": p.user_id, "name": p.user.name}
        for p in db.query(StaffProfile)
        .join(User)
        .filter(User.active.is_(True), User.id != user.id)
        .order_by(User.name)  # fmt: skip
        if p.job_title in sch.TEACHER_SET
    ]


# ---------------------------------------------------------------- swaps
class SwapIn(BaseModel):
    shift_id: int
    colleague_id: int
    note: str | None = Field(default=None, max_length=300)


class SwapRespond(BaseModel):
    accept: bool


class SwapDecide(BaseModel):
    approve: bool
    note: str | None = Field(default=None, max_length=300)


def _swap_row(sw: ShiftSwap, db: Session) -> dict:
    shift = db.get(Shift, sw.shift_id)
    req_u, col_u = db.get(User, sw.requester_id), db.get(User, sw.colleague_id)
    return {
        "id": sw.id, "status": sw.status, "note": sw.note, "decision_note": sw.decision_note,
        "created_at": sw.created_at, "shift_id": sw.shift_id,
        "shift": _shift_text(shift) if shift else None,
        "requester_id": sw.requester_id, "requester": req_u.name if req_u else None,
        "colleague_id": sw.colleague_id, "colleague": col_u.name if col_u else None,
    }  # fmt: skip


def _managers(db: Session) -> list[User]:
    return db.query(User).filter(User.active.is_(True), User.role.in_((Role.DIRECTOR, Role.OFFICE))).all()  # fmt: skip


def _swap_problem(db: Session, shift: Shift, colleague_id: int) -> str | None:
    ctx = sch.load_context(db)
    st = ctx.staff.get(colleague_id)
    if st is None:
        return "that person is not on the staff roster"
    if db.query(Shift).filter_by(schedule_id=shift.schedule_id, user_id=colleague_id, date=shift.date, status="scheduled").first():  # fmt: skip
        return f"{st.name} already works that day"
    blocks = sch.shift_blocks(shift, ctx.grid)
    if any(not ctx.available(colleague_id, shift.date, b) for b in blocks):
        return f"{st.name} is not available at those times"
    hours = sch.weekly_hours(sch.active_shifts(shift.schedule)).get(colleague_id, 0.0)
    if hours + shift.paid_hours > st.cap + 1e-9:
        return f"{st.name} would go over the {st.cap:g}-hour weekly limit"
    return None


@router.post("/swaps", status_code=201)
def request_swap(
    body: SwapIn, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    shift = _shift(db, body.shift_id)
    if shift.user_id != user.id or shift.schedule.status != "published" or shift.status != "scheduled":  # fmt: skip
        raise HTTPException(404, "shift not found")
    if shift.date < dt.date.today():
        raise HTTPException(409, "that shift is in the past")
    if body.colleague_id == user.id:
        raise HTTPException(422, "pick a colleague")
    problem = _swap_problem(db, shift, body.colleague_id)
    if problem:
        raise HTTPException(409, problem)
    if db.query(ShiftSwap).filter(ShiftSwap.shift_id == shift.id, ShiftSwap.status.in_(("pending_colleague", "pending_manager"))).first():  # fmt: skip
        raise HTTPException(409, "this shift already has an open swap")
    sw = ShiftSwap(shift_id=shift.id, requester_id=user.id, colleague_id=body.colleague_id, note=body.note)  # fmt: skip
    db.add(sw)
    db.flush()
    col = db.get(User, body.colleague_id)
    if col:
        ctx = {
            "staff_name": col.name,
            "requester_name": user.name,
            "shift_description": _shift_text(shift),
        }
        EmailRun(db, utcnow()).staff([col], "swap_request", f"swap-{sw.id}-request", ctx)
        push_svc.notify_user(db, col.id, "staff_swap", utcnow(), f"swap-{sw.id}-request")
    audit.log(db, user, "create", "shift_swap", sw.id, after={"shift": shift.id, "colleague": body.colleague_id})  # fmt: skip
    db.commit()
    return _swap_row(sw, db)


@router.get("/swaps")
def list_swaps(db: Session = Depends(get_db), user: User = Depends(current_user)) -> list[dict]:
    q = db.query(ShiftSwap).order_by(ShiftSwap.created_at.desc())
    if user.role not in Role.MANAGERS:
        q = q.filter((ShiftSwap.requester_id == user.id) | (ShiftSwap.colleague_id == user.id))
    return [_swap_row(sw, db) for sw in q.limit(100)]


@router.post("/swaps/{swap_id}/respond")
def respond_swap(
    swap_id: int,
    body: SwapRespond,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
) -> dict:
    sw = db.get(ShiftSwap, swap_id)
    if sw is None or sw.colleague_id != user.id:
        raise HTTPException(404, "swap not found")
    if sw.status != "pending_colleague":
        raise HTTPException(409, "this swap was already answered")
    sw.colleague_at = utcnow()
    shift = _shift(db, sw.shift_id)
    requester = db.get(User, sw.requester_id)
    if body.accept:
        sw.status = "pending_manager"
        ctx = {
            "requester_name": requester.name if requester else "", "colleague_name": user.name,
            "shift_description": _shift_text(shift), "staff_name": "Manager",
        }  # fmt: skip
        EmailRun(db, utcnow()).staff(
            _managers(db), "swap_needs_approval", f"swap-{sw.id}-approval", ctx
        )
        for m in _managers(db):
            push_svc.notify_user(db, m.id, "staff_swap", utcnow(), f"swap-{sw.id}-approval-{m.id}")
    else:
        sw.status = "declined"
        if requester:
            ctx = {"staff_name": requester.name, "shift_description": _shift_text(shift), "decision": "declined by your colleague", "decision_note": "Please ask someone else.", **_ctx(db)}  # fmt: skip
            EmailRun(db, utcnow()).staff(
                [requester], "swap_decision", f"swap-{sw.id}-decision", ctx
            )
            push_svc.notify_user(db, requester.id, "staff_swap", utcnow(), f"swap-{sw.id}-declined")
    audit.log(db, user, "respond", "shift_swap", sw.id, after={"accept": body.accept})
    db.commit()
    return _swap_row(sw, db)


@router.post("/swaps/{swap_id}/decide")
def decide_swap(
    swap_id: int, body: SwapDecide, db: Session = Depends(get_db), actor: User = Depends(APPROVERS)
) -> dict:
    sw = db.get(ShiftSwap, swap_id)
    if sw is None:
        raise HTTPException(404, "swap not found")
    if sw.status != "pending_manager":
        raise HTTPException(409, "this swap is not waiting for approval")
    shift = _shift(db, sw.shift_id)
    description = _shift_text(shift)
    if body.approve:
        problem = _swap_problem(db, shift, sw.colleague_id)
        if problem:
            raise HTTPException(409, problem)
        shift.user_id, shift.confirmed_at, shift.source, shift.locked = sw.colleague_id, None, "manual", True  # fmt: skip
        sw.status = "approved"
    else:
        sw.status = "denied"
    sw.decided_by_id, sw.decided_at, sw.decision_note = actor.id, utcnow(), body.note
    people = [u for u in (db.get(User, sw.requester_id), db.get(User, sw.colleague_id)) if u]
    word = "approved" if body.approve else "denied"
    for u in people:
        ctx = {"staff_name": u.name, "shift_description": description, "decision": word, "decision_note": body.note or "Thank you.", **_ctx(db)}  # fmt: skip
        EmailRun(db, utcnow()).staff([u], "swap_decision", f"swap-{sw.id}-decision", ctx)
        push_svc.notify_user(db, u.id, "staff_swap", utcnow(), f"swap-{sw.id}-decided-{u.id}")
    audit.log(db, actor, word, "shift_swap", sw.id)
    db.commit()
    return _swap_row(sw, db)


@router.post("/swaps/{swap_id}/cancel")
def cancel_swap(
    swap_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
) -> dict:
    sw = db.get(ShiftSwap, swap_id)
    if sw is None or sw.requester_id != user.id:
        raise HTTPException(404, "swap not found")
    if sw.status not in ("pending_colleague", "pending_manager"):
        raise HTTPException(409, "this swap is already closed")
    sw.status = "cancelled"
    db.commit()
    return _swap_row(sw, db)
