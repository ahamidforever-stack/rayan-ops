"""Phase 3 acceptance tests: requirements, solver (demo center), gaps, safety, publish, swaps."""

import datetime as dt

import pytest

from app.models import (
    AvailabilityException,
    Child,
    Message,
    MessageTemplate,
    Schedule,
    Setting,
    Shift,
    StaffProfile,
    TrainingRecord,
    TrainingType,
    User,
)
from app.security import hash_password
from app.seed_demo import seed_demo_center
from app.services import requirements as req
from app.services import scheduling as sch
from tests.conftest import PASSWORD

TODAY = dt.date.today()
WEEK = TODAY + dt.timedelta(days=7 - TODAY.weekday())  # next Monday


@pytest.fixture()
def demo(db):
    seed_demo_center(db, TODAY)
    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    return db


def user(db, email):
    return db.query(User).filter_by(email=email).one()


def new_schedule(db):
    s = Schedule(week_start=WEEK)
    db.add(s)
    db.flush()
    return s


def fast(db, seconds=2):
    db.get(Setting, "solver_deterministic_seconds").value = seconds
    db.commit()


# ------------------------------------------------------------ requirements
def test_required_teachers_follow_ratios(demo):
    needs = req.day_needs(demo, WEEK)
    rooms = {r.name: r for r in req.ordered_rooms(demo)}
    by_room: dict[int, int] = {}
    for n in needs.needs:
        if len(n.rooms) == 1:
            by_room[n.rooms[0]] = max(by_room.get(n.rooms[0], 0), n.required)
    infant_peak = needs.children_by_room[rooms["Infant"].id]
    assert by_room[rooms["Infant"].id] == -(-infant_peak // 4)
    assert by_room[rooms["Preschool"].id] == -(-needs.children_by_room[rooms["Preschool"].id] // 10)


def test_child_moves_rooms_by_age(demo):
    rooms = req.ordered_rooms(demo)
    cfg = req.settings_cfg(demo)
    child = Child(name="Demo Age", active=True, dob=TODAY.replace(year=TODAY.year - 2, day=1))
    pl = req.placement(rooms, child, TODAY, cfg)
    assert pl is not None and pl.room_id == rooms[1].id
    old = Child(name="Demo Old", active=True, dob=TODAY.replace(year=TODAY.year - 9))
    assert req.placement(rooms, old, TODAY, cfg) is None


# ------------------------------------------------------------ solver acceptance
def test_demo_center_schedule_meets_rules_and_is_repeatable(demo):
    s = new_schedule(demo)
    first = sch.solve(demo, s)
    assert first.status in ("OPTIMAL", "FEASIBLE")
    assert [i.message for i in first.issues if i.severity == "error"] == []
    ctx = sch.load_context(demo)
    for uid, hours in sch.weekly_hours(sch.active_shifts(s)).items():
        assert hours <= ctx.staff[uid].cap
    for sh in sch.active_shifts(s):  # breaks on long shifts, one shift a day
        if sh.paid_hours > 5:
            assert sh.break_start and sh.break_end
    days = {(sh.user_id, sh.date) for sh in s.shifts}
    assert len(days) == len(s.shifts)

    def sig():
        return sorted((x.user_id, x.date, x.start_time, x.break_start, x.room_id) for x in s.shifts)

    before = sig()
    sch.solve(demo, s)
    assert sig() == before  # same input, same output


def test_exact_gap_is_reported_with_cover_suggestions(demo):
    fast(demo)
    teachers = [p.user_id for p in demo.query(StaffProfile) if p.job_title in sch.TEACHER_SET]
    monday = WEEK
    for uid in teachers:
        demo.add(AvailabilityException(user_id=uid, kind="unavailable", start_date=monday, end_date=monday))  # fmt: skip
    demo.commit()
    s = new_schedule(demo)
    result = sch.solve(demo, s)
    ratio = [i for i in result.issues if i.kind == "ratio" and i.date == monday]
    assert ratio and all(i.scheduled == 0 and (i.required or 0) >= 1 for i in ratio)
    assert any("needs" in i.message and "has 0" in i.message for i in ratio)
    assert any(i.kind == "adults" for i in result.issues)


def test_expired_cpr_only_room_is_warned(demo):
    s = new_schedule(demo)
    lead = user(demo, "lead2@demo.example")
    toddler = next(r for r in req.ordered_rooms(demo) if r.name == "Toddler")
    for tt in demo.query(TrainingType).filter_by(safety_critical=True):
        for rec in demo.query(TrainingRecord).filter_by(user_id=lead.id, type_id=tt.id):
            rec.completed_on = TODAY - dt.timedelta(days=900)
            rec.expires_on = TODAY - dt.timedelta(days=10)
    demo.add(Shift(schedule_id=s.id, user_id=lead.id, date=WEEK, start_time=dt.time(8), end_time=dt.time(16), room_id=toddler.id, paid_hours=7.5, source="manual"))  # fmt: skip
    demo.commit()
    issues = sch.analyze(demo, s)
    warn = [i for i in issues if i.kind == "safety" and i.date == WEEK]
    assert warn and all(i.severity == "warning" for i in warn)
    assert "Toddler" in warn[0].message


def test_availability_and_cap_are_errors(demo):
    s = new_schedule(demo)
    sub = user(demo, "sub@demo.example")
    demo.add(AvailabilityException(user_id=sub.id, kind="unavailable", start_date=WEEK, end_date=WEEK))  # fmt: skip
    for i in range(5):
        demo.add(Shift(schedule_id=s.id, user_id=sub.id, date=WEEK + dt.timedelta(days=i), start_time=dt.time(6, 30), end_time=dt.time(16, 0), paid_hours=9, source="manual"))  # fmt: skip
    demo.commit()
    kinds = {i.kind for i in sch.analyze(demo, s) if i.severity == "error"}
    assert {"availability", "cap", "no_room"} <= kinds


# ------------------------------------------------------------ API: children
def test_children_api_and_transitions(demo, as_user):
    director = as_user("director@demo.example")
    rows = director.get("/api/children").json()
    assert len(rows) == 24
    r = director.post("/api/children", json={"name": "Demo New", "dob": str(TODAY.replace(year=TODAY.year - 1)), "slots": [{"weekday": 0, "start": "08:00", "end": "12:00"}]})  # fmt: skip
    assert r.status_code == 201
    assert director.post("/api/children", json={"name": "Dup Day", "dob": str(TODAY), "slots": [{"weekday": 0, "start": "08:00", "end": "12:00"}, {"weekday": 0, "start": "13:00", "end": "14:00"}]}).status_code == 422  # fmt: skip
    assert isinstance(director.get("/api/children/transitions").json(), list)
    summary = director.get("/api/children/summary").json()
    assert summary["capacity"] == 58
    assert as_user("teacher@demo.example").get("/api/children").status_code == 403


# ------------------------------------------------------------ API: publish, confirm, cost, sign-in
def test_publish_requires_acknowledgement_then_emails_with_calendar(demo, as_user):
    demo.get(Setting, "test_mode").value = False
    demo.commit()
    director = as_user("director@demo.example")
    sid = director.post("/api/schedules", json={"week_start": str(WEEK)}).json()["id"]
    assert director.post("/api/schedules", json={"week_start": str(WEEK)}).status_code == 409
    assert director.post("/api/schedules", json={"week_start": str(WEEK + dt.timedelta(days=1))}).status_code == 422  # fmt: skip
    blocked = director.post(f"/api/schedules/{sid}/publish", json={})
    assert blocked.status_code == 409  # nobody is scheduled, so every room is short
    fast(demo, 3)
    assert director.post(f"/api/schedules/{sid}/solve").status_code == 200
    r = director.post(f"/api/schedules/{sid}/publish", json={"acknowledge_errors": True})
    assert r.status_code == 200 and r.json()["status"] == "published"
    sent = demo.query(Message).filter(Message.idempotency_key.like(f"sched-{sid}-%")).all()
    assert sent and all(m.attachments and m.attachments[0]["type"] == "text/calendar" for m in sent)
    assert director.post(f"/api/schedules/{sid}/solve").status_code == 409  # published: no re-solve
    teacher = as_user("teacher@demo.example")
    mine = teacher.get(f"/api/me/schedule?week_start={WEEK}").json()
    assert mine["published"]
    if mine["shifts"]:
        assert teacher.post(f"/api/me/shifts/{mine['shifts'][0]['id']}/confirm").json()["confirmed"]
    assert teacher.get("/api/me/schedule.ics").headers["content-type"].startswith("text/calendar")
    cost = director.get(f"/api/schedules/{sid}/cost").json()
    assert cost["total_cents"] > 0
    assert teacher.get(f"/api/schedules/{sid}/cost").status_code == 403  # pay is managers only
    pdf = director.get(f"/api/schedules/{sid}/signin.pdf?date={WEEK}")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    sheet = director.get(f"/api/schedules/{sid}/signin?date={WEEK}").json()
    assert len(sheet["rooms"]) == 3


def test_edit_shift_live_warnings(demo, as_user):
    director = as_user("director@demo.example")
    sid = director.post("/api/schedules", json={"week_start": str(WEEK)}).json()["id"]
    lead = user(demo, "lead3@demo.example")
    body = {"user_id": lead.id, "date": str(WEEK), "start": "08:00", "end": "16:00", "break_start": "12:00", "break_end": "12:30", "room_id": None}  # fmt: skip
    detail = director.post(f"/api/schedules/{sid}/shifts", json=body).json()
    assert any(i["kind"] == "no_room" for i in detail["issues"])
    shift = detail["shifts"][0]
    assert shift["paid_hours"] == 7.5 and shift["locked"]
    assert director.post(f"/api/schedules/{sid}/shifts", json={**body, "end": "07:00"}).status_code == 422  # fmt: skip
    after = director.delete(f"/api/shifts/{shift['id']}").json()
    assert after["shifts"] == []


# ------------------------------------------------------------ swaps and call-outs
def _published_with_shift(demo, director):
    sid = director.post("/api/schedules", json={"week_start": str(WEEK)}).json()["id"]
    lead = user(demo, "lead2@demo.example")
    toddler = next(r for r in req.ordered_rooms(demo) if r.name == "Toddler")
    director.post(f"/api/schedules/{sid}/shifts", json={"user_id": lead.id, "date": str(WEEK), "start": "08:00", "end": "16:30", "break_start": "12:00", "break_end": "12:30", "room_id": toddler.id})  # fmt: skip
    director.post(f"/api/schedules/{sid}/publish", json={"acknowledge_errors": True})
    return sid, demo.query(Shift).filter_by(schedule_id=sid, user_id=lead.id).one()


def test_swap_needs_colleague_then_manager(demo, as_user):
    director = as_user("director@demo.example")
    sid, shift = _published_with_shift(demo, director)
    lead = as_user("lead2@demo.example")
    friend = user(demo, "assist3@demo.example")
    r = lead.post("/api/swaps", json={"shift_id": shift.id, "colleague_id": friend.id, "note": "appointment"})  # fmt: skip
    assert r.status_code == 201
    swap_id = r.json()["id"]
    assert director.post(f"/api/swaps/{swap_id}/decide", json={"approve": True}).status_code == 409  # colleague has not answered  # fmt: skip
    assert lead.post(f"/api/swaps/{swap_id}/respond", json={"accept": True}).status_code == 404  # only the colleague answers  # fmt: skip
    assert as_user("assist3@demo.example").post(f"/api/swaps/{swap_id}/respond", json={"accept": True}).json()["status"] == "pending_manager"  # fmt: skip
    assert as_user("teacher@demo.example").post(f"/api/swaps/{swap_id}/decide", json={"approve": True}).status_code == 403  # fmt: skip
    done = director.post(
        f"/api/swaps/{swap_id}/decide", json={"approve": True, "note": "ok"}
    ).json()
    assert done["status"] == "approved"
    demo.refresh(shift)
    assert shift.user_id == friend.id


def test_swap_blocked_when_colleague_already_works_that_day(demo, as_user):
    director = as_user("director@demo.example")
    sid, shift = _published_with_shift(demo, director)
    other = user(demo, "assist3@demo.example")
    demo.add(Shift(schedule_id=sid, user_id=other.id, date=WEEK, start_time=dt.time(8), end_time=dt.time(12), paid_hours=4, source="manual"))  # fmt: skip
    demo.commit()
    r = as_user("lead2@demo.example").post("/api/swaps", json={"shift_id": shift.id, "colleague_id": other.id})  # fmt: skip
    assert r.status_code == 409 and "already works" in r.json()["detail"]


def test_call_out_list_ranks_by_fewest_hours(demo, as_user):
    director = as_user("director@demo.example")
    sid, shift = _published_with_shift(demo, director)
    # give one candidate a heavy week so they rank last
    busy = user(demo, "assist4@demo.example")
    for i in range(1, 4):
        demo.add(Shift(schedule_id=sid, user_id=busy.id, date=WEEK + dt.timedelta(days=i), start_time=dt.time(8), end_time=dt.time(16), paid_hours=8, source="manual"))  # fmt: skip
    demo.commit()
    data = director.get(f"/api/shifts/{shift.id}/callout").json()
    hours = [c["hours_this_week"] for c in data["candidates"]]
    assert hours == sorted(hours) and data["candidates"]
    assert all(c["user_id"] != shift.user_id for c in data["candidates"])
    pick = data["candidates"][0]["user_id"]
    out = director.post(
        f"/api/shifts/{shift.id}/call-out", json={"replacement_user_id": pick}
    ).json()
    assert any(s["status"] == "called_out" for s in out["shifts"])
    assert any(s["user_id"] == pick and s["status"] == "scheduled" for s in out["shifts"])
