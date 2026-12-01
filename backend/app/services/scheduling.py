"""Schedule analysis (what is covered, what is short) and the CP-SAT solver.

The solver is a plain constraint model: no AI model decides ratios or coverage. The same
input always gives the same output (one worker, fixed seed, deterministic time budget).
`analyze` is independent of the solver, so the same checks run live while a manager edits.
"""

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from ortools.sat.python import cp_model
from sqlalchemy.orm import Session

from ..models import (
    SUPPORT_TITLES,
    TEACHER_TITLES,
    AvailabilityException,
    AvailabilityWindow,
    Room,
    Schedule,
    Shift,
    StaffProfile,
    TrainingType,
    User,
)
from . import requirements as req
from . import training
from .settings_service import get_setting

TEACHER_SET = set(TEACHER_TITLES)
SUPPORT_SET = set(SUPPORT_TITLES)


# ------------------------------------------------------------------ helpers
def _hhmm(t: dt.time | None) -> str | None:
    return t.strftime("%H:%M") if t else None


def _mins(t: dt.time) -> int:
    return t.hour * 60 + t.minute


def _time(minutes: int) -> dt.time:
    return dt.time(minutes // 60, minutes % 60)


def shift_blocks(shift: Shift, grid: req.Grid) -> set[int]:
    """Blocks in which the person is on the floor: whole block inside the shift, not on break."""
    s, e = _mins(shift.start_time), _mins(shift.end_time)
    bs = _mins(shift.break_start) if shift.break_start else None
    be = _mins(shift.break_end) if shift.break_end else None
    out = set()
    for i in range(grid.count):
        b0 = grid.minutes_of(i)
        b1 = b0 + grid.block_min
        if s <= b0 and e >= b1 and not (bs is not None and be is not None and bs < b1 and be > b0):
            out.add(i)
    return out


@dataclass
class Staff:
    user_id: int
    name: str
    job_title: str
    employment: str
    cap: float
    home_room_id: int | None
    rate_cents: int | None
    phone: str | None
    is_teacher: bool
    is_lead: bool


@dataclass
class Context:
    db: Session
    grid: req.Grid
    rooms: list[Room]
    staff: dict[int, Staff]
    windows: dict[
        int, dict[int, list[tuple[int, int]]]
    ]  # user -> weekday -> [(start_min, end_min)]
    exceptions: dict[int, list[AvailabilityException]]
    min_adults: int
    lead_mode: str
    break_minutes: int
    break_after: float
    templates: list[dict]
    names: dict[int, str] = field(default_factory=dict)

    def available(self, user_id: int, day: dt.date, block: int) -> bool:
        b0 = self.grid.minutes_of(block)
        b1 = b0 + self.grid.block_min
        for ex in self.exceptions.get(user_id, []):
            if ex.start_date <= day <= ex.end_date:
                if ex.start_time is None or ex.end_time is None:
                    return False
                if _mins(ex.start_time) < b1 and _mins(ex.end_time) > b0:
                    return False
        wins = self.windows.get(user_id)
        if not wins:  # no pattern on file: treated as available (the screens flag this)
            return True
        return any(s <= b0 and e >= b1 for s, e in wins.get(day.weekday(), []))

    def has_pattern(self, user_id: int) -> bool:
        return bool(self.windows.get(user_id))


def load_context(db: Session) -> Context:
    grid = req.get_grid(db)
    rooms = req.ordered_rooms(db)
    cap_setting = float(get_setting(db, "max_weekly_hours"))
    staff: dict[int, Staff] = {}
    q = db.query(StaffProfile).join(User).filter(User.active.is_(True)).order_by(User.id)
    for p in q:
        cap = min(p.max_weekly_hours or cap_setting, cap_setting)
        staff[p.user_id] = Staff(
            p.user_id, p.user.name, p.job_title, p.employment_type, cap, p.home_room_id,
            p.hourly_rate_cents, p.phone, p.job_title in TEACHER_SET, p.job_title == "lead_teacher",
        )  # fmt: skip
    windows: dict[int, dict[int, list[tuple[int, int]]]] = defaultdict(lambda: defaultdict(list))
    for w in db.query(AvailabilityWindow).order_by(AvailabilityWindow.id):
        windows[w.user_id][w.weekday].append((_mins(w.start_time), _mins(w.end_time)))
    exceptions: dict[int, list[AvailabilityException]] = defaultdict(list)
    for ex in db.query(AvailabilityException):
        exceptions[ex.user_id].append(ex)
    return Context(
        db, grid, rooms, staff, windows, exceptions,
        int(get_setting(db, "min_adults_on_site")), get_setting(db, "lead_teacher_coverage"),
        int(get_setting(db, "break_minutes")), float(get_setting(db, "break_required_after_hours")),
        list(get_setting(db, "shift_templates")),
    )  # fmt: skip


def break_blocks(ctx: Context) -> int:
    return -(-ctx.break_minutes // ctx.grid.block_min)


def has_break(ctx: Context, paid_hours: float) -> bool:
    return paid_hours > ctx.break_after


def pattern_options(ctx: Context) -> list[dict]:
    """Every shift the solver may use: template x break position. Times are in blocks."""
    out = []
    lo = int(float(get_setting(ctx.db, "break_window_start_hours")) * 60 // ctx.grid.block_min)
    hi = int(float(get_setting(ctx.db, "break_window_end_hours")) * 60 // ctx.grid.block_min)
    for ti, t in enumerate(ctx.templates):
        start_min = _mins(req.hm(t["start"]))
        sb = (start_min - ctx.grid.open_min) // ctx.grid.block_min
        paid = float(t["paid_hours"])
        paid_blocks = int(paid * 60 // ctx.grid.block_min)
        brk = break_blocks(ctx) if has_break(ctx, paid) else 0
        span = paid_blocks + brk
        if sb < 0 or sb + span > ctx.grid.count:
            continue  # does not fit inside opening hours
        offsets = [o for o in range(lo, hi + 1) if o + brk < span] if brk else [0]
        for off in offsets:
            blocks = [
                b for b in range(sb, sb + span) if not (brk and sb + off <= b < sb + off + brk)
            ]
            out.append({"t": ti, "name": t["name"], "sb": sb, "span": span, "off": off if brk else None,
                        "brk": brk, "blocks": blocks, "paid_blocks": paid_blocks})  # fmt: skip
    return out


def validate_templates(db: Session, templates: list[dict]) -> list[str]:
    """Plain-language problems with a list of shift patterns. Empty list = fine."""
    grid = req.get_grid(db)
    errors: list[str] = []
    if not templates:
        return ["add at least one shift pattern"]
    if len(templates) > 15:
        errors.append("use at most 15 patterns")
    names = [str(t.get("name", "")).strip() for t in templates]
    if any(not n or len(n) > 30 for n in names):
        errors.append("every pattern needs a name of up to 30 characters")
    if len(set(n.lower() for n in names)) != len(names):
        errors.append("pattern names must be different")
    break_after = float(get_setting(db, "break_required_after_hours"))
    brk = -(-int(get_setting(db, "break_minutes")) // grid.block_min)
    for t in templates:
        label = str(t.get("name", "")).strip() or "a pattern"
        try:
            start = _mins(req.hm(str(t["start"])))
            paid = float(t["paid_hours"])
        except (KeyError, ValueError, TypeError):
            errors.append(f"{label}: needs a start time and paid hours")
            continue
        if (start - grid.open_min) % grid.block_min:
            errors.append(f"{label}: start must be on the half hour")
            continue
        if not 1 <= paid <= 10 or (paid * 60) % grid.block_min:
            errors.append(f"{label}: paid hours must be between 1 and 10, in half hours")
            continue
        span = int(paid * 60 // grid.block_min) + (brk if paid > break_after else 0)
        if start < grid.open_min or start + span * grid.block_min > grid.close_min:
            errors.append(f"{label}: does not fit inside opening hours (including the break)")
    return errors


# ------------------------------------------------------------------ analysis
@dataclass
class Issue:
    kind: str
    severity: str  # error | warning
    date: dt.date
    start: str | None
    end: str | None
    room_ids: list[int]
    message: str
    required: int | None = None
    scheduled: int | None = None
    children: int | None = None
    user_id: int | None = None
    suggestions: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "kind": self.kind, "severity": self.severity, "date": self.date, "start": self.start,
            "end": self.end, "room_ids": self.room_ids, "message": self.message,
            "required": self.required, "scheduled": self.scheduled, "children": self.children,
            "user_id": self.user_id, "suggestions": self.suggestions,
        }  # fmt: skip


def active_shifts(schedule: Schedule) -> list[Shift]:
    return [s for s in schedule.shifts if s.status == "scheduled"]


def weekly_hours(shifts: list[Shift]) -> dict[int, float]:
    hours: dict[int, float] = defaultdict(float)
    for s in shifts:
        hours[s.user_id] += s.paid_hours
    return hours


def _merge(blocks: list[tuple[int, tuple]], grid: req.Grid) -> list[tuple[int, int, tuple]]:
    """Joins consecutive blocks that carry the same value into (first, last, value) runs."""
    runs: list[tuple[int, int, tuple]] = []
    for b, val in sorted(blocks, key=lambda x: x[0]):
        if runs and runs[-1][1] == b - 1 and runs[-1][2] == val:
            runs[-1] = (runs[-1][0], b, val)
        else:
            runs.append((b, b, val))
    return runs


def candidates(
    ctx: Context, schedule: Schedule, day: dt.date, first: int, last: int, leads_only: bool = False,
    teachers_only: bool = True, limit: int = 5,
) -> list[dict]:  # fmt: skip
    """Staff who could cover blocks first..last, fewest hours first (the call-out order)."""
    shifts = active_shifts(schedule)
    hours = weekly_hours(shifts)
    busy = {s.user_id for s in shifts if s.date == day}
    need_hours = max(4.0, (last - first + 1) * ctx.grid.block_min / 60)
    out = []
    for st in ctx.staff.values():
        if (
            st.user_id in busy
            or (teachers_only and not st.is_teacher)
            or (leads_only and not st.is_lead)
        ):
            continue
        if any(not ctx.available(st.user_id, day, b) for b in range(first, last + 1)):
            continue
        h = hours.get(st.user_id, 0.0)
        if h + min(need_hours, 4.0) > st.cap:
            continue
        out.append({"user_id": st.user_id, "name": st.name, "job_title": st.job_title,
                    "hours_this_week": h, "headroom": st.cap - h, "phone": st.phone})  # fmt: skip
    out.sort(key=lambda c: (c["hours_this_week"], c["name"]))
    return out[:limit]


def analyze(db: Session, schedule: Schedule, ctx: Context | None = None) -> list[Issue]:
    ctx = ctx or load_context(db)
    grid = ctx.grid
    rooms = {r.id: r for r in ctx.rooms}
    shifts = active_shifts(schedule)
    issues: list[Issue] = []
    days = req.open_dates(db, schedule.week_start)
    children = req.children_for_week(db)
    needs_by_day = {d: req.day_needs(db, d, children) for d in days}
    by_day: dict[dt.date, list[Shift]] = defaultdict(list)
    for s in shifts:
        by_day[s.date].append(s)

    def rname(ids) -> str:
        return " + ".join(rooms[i].name for i in ids if i in rooms)

    def span(first: int, last: int) -> tuple[str, str]:
        return _hhmm(grid_time(grid.minutes_of(first))) or "", _hhmm(
            grid_time(grid.minutes_of(last) + grid.block_min)
        ) or ""

    for d in days:
        day_shifts = by_day.get(d, [])
        presence: dict[int, set[int]] = {s.id: shift_blocks(s, grid) for s in day_shifts}
        teacher_shifts = [
            s for s in day_shifts if s.user_id in ctx.staff and ctx.staff[s.user_id].is_teacher
        ]
        # ratio coverage per room group
        ratio_runs: dict[tuple[int, ...], list[tuple[int, tuple]]] = defaultdict(list)
        for need in needs_by_day[d].needs:
            if need.required == 0:
                continue
            have = sum(
                1
                for s in teacher_shifts
                if s.room_id in need.rooms and need.block in presence[s.id]
            )
            if have < need.required:
                ratio_runs[need.rooms].append((need.block, (need.required, have, need.children)))
            if ctx.lead_mode == "all_blocks":
                leads = [
                    s
                    for s in teacher_shifts
                    if ctx.staff[s.user_id].is_lead
                    and s.room_id in need.rooms
                    and need.block in presence[s.id]
                ]
                if not leads:
                    ratio_runs[need.rooms + (-1,)].append((need.block, (1, 0, need.children)))
        for rooms_key, blocks in ratio_runs.items():
            is_lead = rooms_key and rooms_key[-1] == -1
            ids = rooms_key[:-1] if is_lead else rooms_key
            for first, last, (required, have, kids) in _merge(blocks, grid):
                a, b = span(first, last)
                if is_lead:
                    msg = f"{d:%a} {a}-{b} {rname(ids)}: no lead teacher while {kids} children are present"
                    issue = Issue("lead", "error", d, a, b, list(ids), msg, 1, 0, kids)
                    issue.suggestions = candidates(ctx, schedule, d, first, last, leads_only=True)
                else:
                    msg = f"{d:%a} {a}-{b} {rname(ids)}: needs {required} teacher(s), has {have} ({kids} children)"
                    issue = Issue("ratio", "error", d, a, b, list(ids), msg, required, have, kids)
                    issue.suggestions = candidates(ctx, schedule, d, first, last)
                issues.append(issue)
        if ctx.lead_mode == "daily":
            for rid, peak in needs_by_day[d].children_by_room.items():
                if peak and not any(
                    ctx.staff[s.user_id].is_lead and s.room_id == rid for s in teacher_shifts
                ):
                    msg = f"{d:%a} {rooms[rid].name}: no lead teacher scheduled today"
                    issue = Issue("lead", "error", d, None, None, [rid], msg, 1, 0, peak)
                    issue.suggestions = candidates(
                        ctx, schedule, d, 0, grid.count - 1, leads_only=True
                    )
                    issues.append(issue)
        # minimum adults on site
        adult_runs: list[tuple[int, tuple]] = []
        for i in range(grid.count):
            n = sum(1 for s in day_shifts if i in presence[s.id])
            if n < ctx.min_adults:
                adult_runs.append((i, (n,)))
        for first, last, (n,) in _merge(adult_runs, grid):
            a, b = span(first, last)
            issue = Issue(
                "adults",
                "error",
                d,
                a,
                b,
                [],
                f"{d:%a} {a}-{b}: {n} adult(s) on site, minimum is {ctx.min_adults}",
                ctx.min_adults,
                n,
            )
            issue.suggestions = candidates(ctx, schedule, d, first, last, teachers_only=False)
            issues.append(issue)
        # one shift a day, a room for every teacher, availability
        seen: dict[int, int] = defaultdict(int)
        for s in day_shifts:
            seen[s.user_id] += 1
            st = ctx.staff.get(s.user_id)
            who = st.name if st else f"user {s.user_id}"
            if seen[s.user_id] == 2:
                issues.append(
                    Issue(
                        "double",
                        "error",
                        d,
                        None,
                        None,
                        [],
                        f"{who} has two shifts on {d:%a}",
                        user_id=s.user_id,
                    )
                )
            if st and st.is_teacher and s.room_id is None:
                issues.append(
                    Issue(
                        "no_room",
                        "error",
                        d,
                        _hhmm(s.start_time),
                        _hhmm(s.end_time),
                        [],
                        f"{who} has no room on {d:%a}; unassigned teachers do not count toward ratios",
                        user_id=s.user_id,
                    )
                )
            if st and any(
                not ctx.available(s.user_id, d, b)
                for b in range(grid.count)
                if _mins(s.start_time) <= grid.minutes_of(b) < _mins(s.end_time)
            ):
                issues.append(
                    Issue(
                        "availability",
                        "error",
                        d,
                        _hhmm(s.start_time),
                        _hhmm(s.end_time),
                        [],
                        f"{who} is not available for {d:%a} {_hhmm(s.start_time)}-{_hhmm(s.end_time)}",
                        user_id=s.user_id,
                    )
                )
        # current CPR / first aid among the people in each room
        for rid in needs_by_day[d].children_by_room:
            member_ids = sorted({s.user_id for s in teacher_shifts if s.room_id == rid})
            if not member_ids:
                continue
            for ttype in db.query(TrainingType).filter_by(active=True, safety_critical=True):
                stats = {}
                for uid in member_ids:
                    prof = db.query(StaffProfile).filter_by(user_id=uid).one_or_none()
                    if prof:
                        stats[uid] = training.item_status(db, ttype, prof, d).status
                if stats and not any(v in ("current", "expiring") for v in stats.values()):
                    bad = ", ".join(
                        f"{ctx.staff[u].name} ({v})" for u, v in stats.items() if u in ctx.staff
                    )
                    issues.append(
                        Issue(
                            "safety",
                            "warning",
                            d,
                            None,
                            None,
                            [rid],
                            f"{d:%a} {rooms[rid].name}: nobody on shift has current {ttype.name} ({bad})",
                        )
                    )
    # weekly cap
    for uid, h in weekly_hours(shifts).items():
        st = ctx.staff.get(uid)
        if st and h > st.cap + 1e-9:
            issues.append(
                Issue(
                    "cap",
                    "error",
                    schedule.week_start,
                    None,
                    None,
                    [],
                    f"{st.name} is scheduled {h:g} hours, the weekly limit is {st.cap:g}",
                    user_id=uid,
                )
            )
    issues.sort(key=lambda i: (i.date, i.start or "", i.kind))
    return issues


def grid_time(minutes: int) -> dt.time:
    return _time(minutes)


# ------------------------------------------------------------------ support staff pattern
def pattern_shifts(db: Session, schedule: Schedule, ctx: Context) -> list[Shift]:
    """Director, cook and office assistant work their approved weekly pattern."""
    out = []
    grid = ctx.grid
    for d in req.open_dates(db, schedule.week_start):
        for st in ctx.staff.values():
            if st.job_title not in SUPPORT_SET or not ctx.has_pattern(st.user_id):
                continue
            avail = [ctx.available(st.user_id, d, b) for b in range(grid.count)]
            best: tuple[int, int] | None = None
            i = 0
            while i < grid.count:
                if avail[i]:
                    j = i
                    while j + 1 < grid.count and avail[j + 1]:
                        j += 1
                    if best is None or (j - i) > (best[1] - best[0]):
                        best = (i, j)
                    i = j + 1
                else:
                    i += 1
            if best is None or best[1] - best[0] < 1:
                continue
            first, last = best
            span_blocks = last - first + 1
            paid_h = span_blocks * grid.block_min / 60
            br_s = br_e = None
            if has_break(ctx, paid_h):
                bb = break_blocks(ctx)
                off = min(int(4 * 60 // grid.block_min), span_blocks - bb - 1)
                br_s = _time(grid.minutes_of(first + off))
                br_e = _time(grid.minutes_of(first + off + bb))
                paid_h -= bb * grid.block_min / 60
            out.append(Shift(
                schedule_id=schedule.id, user_id=st.user_id, date=d,
                start_time=_time(grid.minutes_of(first)), end_time=_time(grid.minutes_of(last) + grid.block_min),
                break_start=br_s, break_end=br_e, room_id=None, label="pattern", paid_hours=paid_h,
                source="pattern", locked=False,
            ))  # fmt: skip
    return out


# ------------------------------------------------------------------ solver
@dataclass
class SolveResult:
    status: str
    objective: float | None
    shifts: int
    issues: list[Issue]


# Fallbacks only; the director's values live in the `solver_weights` setting.
SOLVER_WEIGHT_DEFAULTS = {
    "ratio_gap": 10000, "adult_gap": 10000, "lead_gap": 3000, "substitute_hour": 40,
    "full_time_hour": 8, "part_time_hour": 10, "off_home_room": 6, "part_time_target_deviation": 2,
}  # fmt: skip


def solve(db: Session, schedule: Schedule) -> SolveResult:
    ctx = load_context(db)
    grid = ctx.grid
    # keep manual and locked shifts, rebuild everything else
    for s in list(schedule.shifts):
        if not s.locked and s.source in ("solver", "pattern"):
            schedule.shifts.remove(s)
    db.flush()
    for s in pattern_shifts(db, schedule, ctx):
        if not any(
            k.user_id == s.user_id and k.date == s.date and k.status == "scheduled"
            for k in schedule.shifts
        ):
            schedule.shifts.append(s)
    db.flush()

    days = req.open_dates(db, schedule.week_start)
    children = req.children_for_week(db)
    needs = {d: req.day_needs(db, d, children) for d in days}
    room_ids_with_kids = sorted(
        {r for d in days for r, n in needs[d].children_by_room.items() if n}
    )
    room_ids = room_ids_with_kids or ([ctx.rooms[0].id] if ctx.rooms else [])
    patterns = pattern_options(ctx)
    fixed = [s for s in schedule.shifts if s.status == "scheduled"]
    fixed_staff_day = {(s.user_id, s.date) for s in fixed}
    fixed_hours = weekly_hours(fixed)

    w = {**SOLVER_WEIGHT_DEFAULTS, **dict(get_setting(db, "solver_weights") or {})}
    m = cp_model.CpModel()
    # coverage[(date, block, room)] -> list of (var) ; lead_cover same for lead teachers
    cover: dict[tuple, list] = defaultdict(list)
    lead_cover: dict[tuple, list] = defaultdict(list)
    adults: dict[tuple, list] = defaultdict(list)
    hours_terms: dict[int, list] = defaultdict(list)
    cost_terms: list = []
    staff_day_vars: dict[tuple[int, dt.date], list] = defaultdict(list)
    all_vars: list[tuple] = []  # (var, staff, date, pattern, room)

    teachers = [st for st in ctx.staff.values() if st.is_teacher]
    for st in teachers:
        for d in days:
            if (st.user_id, d) in fixed_staff_day:
                continue
            for pi, p in enumerate(patterns):
                if any(
                    not ctx.available(st.user_id, d, b) for b in range(p["sb"], p["sb"] + p["span"])
                ):
                    continue
                for rid in room_ids:
                    v = m.new_bool_var(f"z_{st.user_id}_{d.isoformat()}_{pi}_{rid}")
                    all_vars.append((v, st, d, p, rid))
                    staff_day_vars[(st.user_id, d)].append(v)
                    for b in p["blocks"]:
                        cover[(d, b, rid)].append(v)
                        adults[(d, b)].append(v)
                        if st.is_lead:
                            lead_cover[(d, b, rid)].append(v)
                    hrs2 = p["paid_blocks"] * grid.block_min // 30  # paid half hours
                    hours_terms[st.user_id].append(hrs2 * v)
                    unit = (
                        w["substitute_hour"]
                        if st.job_title == "substitute"
                        else (
                            w["full_time_hour"]
                            if st.employment == "full_time"
                            else w["part_time_hour"]
                        )
                    )
                    cost_terms.append(unit * hrs2 * v)
                    if st.home_room_id and rid != st.home_room_id:
                        cost_terms.append(w["off_home_room"] * v)
    for vs in staff_day_vars.values():
        m.add(sum(vs) <= 1)

    # fixed shifts contribute constants
    fixed_cover: dict[tuple, int] = defaultdict(int)
    fixed_lead: dict[tuple, int] = defaultdict(int)
    fixed_adults: dict[tuple, int] = defaultdict(int)
    for s in fixed:
        fst = ctx.staff.get(s.user_id)
        for b in shift_blocks(s, grid):
            fixed_adults[(s.date, b)] += 1
            if fst and fst.is_teacher and s.room_id:
                fixed_cover[(s.date, b, s.room_id)] += 1
                if fst.is_lead:
                    fixed_lead[(s.date, b, s.room_id)] += 1

    # weekly cap (hard) and part-time target
    for st in teachers:
        terms = hours_terms.get(st.user_id, [])
        const2 = int(round(fixed_hours.get(st.user_id, 0.0) * 2))
        if terms:
            m.add(sum(terms) + const2 <= int(st.cap * 2))
            if st.employment == "part_time":
                target2 = int(float(get_setting(db, "part_time_target_hours")) * 2)
                dev = m.new_int_var(0, 200, f"dev_{st.user_id}")
                m.add(dev >= sum(terms) + const2 - target2)
                m.add(dev >= target2 - sum(terms) - const2)
                cost_terms.append(w["part_time_target_deviation"] * dev)

    gap_terms: list = []
    # ratio coverage per group and block
    for d in days:
        for need in needs[d].needs:
            if need.required == 0:
                continue
            expr = sum(v for r in need.rooms for v in cover.get((d, need.block, r), []))
            const = sum(fixed_cover.get((d, need.block, r), 0) for r in need.rooms)
            gap = m.new_int_var(0, need.required, f"gap_{d.isoformat()}_{need.block}_{need.rooms}")
            m.add(expr + const + gap >= need.required)
            gap_terms.append(w["ratio_gap"] * gap)
            if ctx.lead_mode == "all_blocks":
                lexpr = sum(v for r in need.rooms for v in lead_cover.get((d, need.block, r), []))
                lconst = sum(fixed_lead.get((d, need.block, r), 0) for r in need.rooms)
                lg = m.new_bool_var(f"lgap_{d.isoformat()}_{need.block}_{need.rooms}")
                m.add(lexpr + lconst + lg >= 1)
                gap_terms.append(w["lead_gap"] * lg)
        if ctx.lead_mode == "daily":
            for rid, peak in needs[d].children_by_room.items():
                if not peak:
                    continue
                lvars = [v for (v, st, dd, p, r) in all_vars if dd == d and r == rid and st.is_lead]
                lconst = any(k[0] == d and k[2] == rid and cnt for k, cnt in fixed_lead.items())
                lg = m.new_bool_var(f"dlead_{d.isoformat()}_{rid}")
                m.add(sum(lvars) + (1 if lconst else 0) + lg >= 1)
                gap_terms.append(w["lead_gap"] * lg)
        for b in range(grid.count):
            ag = m.new_int_var(0, ctx.min_adults, f"ad_{d.isoformat()}_{b}")
            m.add(sum(adults.get((d, b), [])) + fixed_adults.get((d, b), 0) + ag >= ctx.min_adults)
            gap_terms.append(w["adult_gap"] * ag)

    budget = float(get_setting(db, "solver_deterministic_seconds"))

    def run(limit: float) -> tuple[cp_model.CpSolver, Any]:
        sv = cp_model.CpSolver()
        sv.parameters.num_workers = 1
        sv.parameters.random_seed = 7
        sv.parameters.max_deterministic_time = limit
        return sv, sv.solve(m)

    # pass 1: fewest uncovered blocks; pass 2: lowest cost with that coverage kept
    gap_total = sum(gap_terms)
    m.minimize(gap_total)
    solver, status = run(budget / 2)
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        best_gap = int(round(solver.objective_value))
        m.add(gap_total <= best_gap)
        m.clear_hints()
        m.minimize(sum(cost_terms))
        solver2, status2 = run(budget / 2)
        if status2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            solver, status = solver2, status2
    name = solver.status_name(status)
    created = 0
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for v, st, d, p, rid in all_vars:
            if solver.value(v):
                start = grid.minutes_of(p["sb"])
                end = start + p["span"] * grid.block_min
                br_s = br_e = None
                if p["brk"]:
                    br_s = _time(start + p["off"] * grid.block_min)
                    br_e = _time(start + (p["off"] + p["brk"]) * grid.block_min)
                schedule.shifts.append(Shift(
                    schedule_id=schedule.id, user_id=st.user_id, date=d, start_time=_time(start),
                    end_time=_time(end), break_start=br_s, break_end=br_e, room_id=rid, label=p["name"],
                    paid_hours=p["paid_blocks"] * grid.block_min / 60, source="solver", locked=False,
                ))  # fmt: skip
                created += 1
    db.flush()
    return SolveResult(
        name, solver.objective_value if status in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None,
        created, analyze(db, schedule, ctx),
    )  # fmt: skip
