"""Time clock: kiosk punches, PIN lockout, badges, schedule board, corrections, overtime, payroll."""

import datetime as dt

import pytest

from app.models import AuditEntry, Schedule, Setting, Shift, StaffProfile, TimeEntry, User
from app.security import hash_password
from app.seed_demo import seed_demo_center
from app.services import timeclock as tc
from tests.conftest import PASSWORD

MON = dt.date(2026, 12, 7)
T0 = dt.datetime(2026, 12, 7, 14, 0, tzinfo=dt.UTC)  # 8:00 in Coralville


@pytest.fixture()
def clock(monkeypatch):
    state = {"now": T0}
    monkeypatch.setattr("app.routers.timeclock.utcnow", lambda: state["now"])
    return state


@pytest.fixture()
def demo(db):
    seed_demo_center(db, MON)
    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    db.commit()
    return db


def uid(db, email):
    return db.query(User).filter_by(email=email).one().id


def device(db, as_user, name="Front desk"):
    token = (
        as_user("director@demo.example").post("/api/kiosks", json={"name": name}).json()["token"]
    )
    return {"X-Kiosk-Token": token}


def punch(client, hdr, user, pin="123456"):
    return client.http.post("/api/kiosk/punch", json={"user_id": user, "pin": pin}, headers=hdr)


# ---------------------------------------------------------------- kiosk basics
def test_kiosk_needs_a_registered_tablet(demo, as_user):
    c = as_user("teacher@demo.example")
    assert c.http.get("/api/kiosk/staff").status_code == 403
    assert c.http.get("/api/kiosk/staff", headers={"X-Kiosk-Token": "nope"}).status_code == 403
    assert c.post("/api/kiosks", json={"name": "x"}).status_code == 403  # only admin or director
    hdr = device(demo, as_user)
    names = [r["name"] for r in c.http.get("/api/kiosk/staff", headers=hdr).json()]
    assert (
        "Demo Lead Two" in names and "Demo Director" not in names
    )  # salaried director is not listed


def test_punch_in_out_and_break_make_one_day_total(demo, as_user, clock):
    hdr = device(demo, as_user)
    c = as_user("teacher@demo.example")
    me = uid(demo, "lead2@demo.example")
    steps = [(0, "in"), (240, "out"), (270, "in"), (510, "out")]  # 8:00-12:00, 12:30-16:30
    for minutes, expect in steps:
        clock["now"] = T0 + dt.timedelta(minutes=minutes)
        r = punch(c, hdr, me)
        assert r.status_code == 200 and r.json()["action"] == expect
    assert r.json()["worked_today_minutes"] == 480
    assert (
        as_user("lead2@demo.example").get(f"/api/me/time?week_start={MON}").json()["total_hours"]
        == 8.0
    )
    mine = as_user("lead2@demo.example").get(f"/api/me/time?week_start={MON}").json()["entries"]
    assert len(mine) == 2  # a break just makes two stretches
    assert (
        as_user("lead3@demo.example").get(f"/api/me/time?week_start={MON}").json()["entries"] == []
    )


def test_double_tap_and_wrong_pin_lockout(demo, as_user, clock):
    hdr = device(demo, as_user)
    c = as_user("teacher@demo.example")
    me = uid(demo, "lead2@demo.example")
    assert punch(c, hdr, me).status_code == 200
    clock["now"] = T0 + dt.timedelta(seconds=5)
    assert punch(c, hdr, me).status_code == 409  # double tap ignored
    clock["now"] = T0 + dt.timedelta(minutes=1)
    for _ in range(4):
        assert punch(c, hdr, me, "000000").status_code == 401
    assert punch(c, hdr, me, "000000").status_code == 401  # fifth wrong try locks
    assert punch(c, hdr, me).status_code == 429  # even the right PIN is refused now
    clock["now"] = T0 + dt.timedelta(minutes=10)
    assert punch(c, hdr, me).status_code == 200  # lock expired


def test_director_and_unknown_people_cannot_punch(demo, as_user, clock):
    hdr = device(demo, as_user)
    c = as_user("teacher@demo.example")
    assert punch(c, hdr, uid(demo, "director@demo.example")).status_code == 403
    assert punch(c, hdr, 999999).status_code == 404
    assert c.http.post("/api/kiosk/punch", json={"user_id": 1}, headers=hdr).status_code == 422


def test_badge_scan_and_replacement(demo, as_user, clock):
    hdr = device(demo, as_user)
    director = as_user("director@demo.example")
    me = uid(demo, "lead2@demo.example")
    first = director.post(f"/api/staff/{me}/badge").json()
    assert first["image"].startswith("data:image/png;base64,")
    secret = tc.new_badge(demo, demo.query(StaffProfile).filter_by(user_id=me).one())[
        0
    ]  # a newer badge
    demo.commit()
    old = director.http.post("/api/kiosk/punch", json={"badge": "RB-not-the-secret"}, headers=hdr)
    assert old.status_code == 401
    ok = director.http.post("/api/kiosk/punch", json={"badge": secret}, headers=hdr)
    assert ok.status_code == 200 and ok.json()["action"] == "in"


def test_tablet_can_be_limited_to_the_center_network(demo, as_user):
    hdr = device(demo, as_user)
    demo.get(Setting, "kiosk_allowed_ips").value = ["10.1.2.3"]
    demo.commit()
    assert (
        as_user("teacher@demo.example").http.get("/api/kiosk/staff", headers=hdr).status_code == 403
    )
    k = next(
        x
        for x in as_user("director@demo.example").get("/api/kiosks").json()
        if x["name"] == "Front desk"
    )
    demo.get(Setting, "kiosk_allowed_ips").value = []
    demo.commit()
    as_user("director@demo.example").delete(f"/api/kiosks/{k['id']}")
    assert (
        as_user("teacher@demo.example").http.get("/api/kiosk/staff", headers=hdr).status_code == 403
    )


def test_pin_must_be_digits(demo, as_user):
    d = as_user("director@demo.example")
    me = uid(demo, "lead2@demo.example")
    assert d.post(f"/api/staff/{me}/pin", json={"pin": "12ab"}).status_code == 422
    assert d.post(f"/api/staff/{me}/pin", json={"pin": "4821"}).json()["pin"] == "4821"
    generated = d.post(f"/api/staff/{me}/pin", json={}).json()["pin"]
    assert generated.isdigit() and len(generated) == 6
    assert as_user("teacher@demo.example").post(f"/api/staff/{me}/pin", json={}).status_code == 403


# ---------------------------------------------------------------- board against the schedule
def test_board_shows_late_and_no_punch_and_missing_clock_out(demo, as_user, clock):
    s = Schedule(week_start=MON, status="published")
    demo.add(s)
    demo.flush()
    a, b, c3 = (
        uid(demo, e) for e in ("lead2@demo.example", "lead3@demo.example", "assist1@demo.example")
    )
    for u in (a, b, c3):
        demo.add(Shift(schedule_id=s.id, user_id=u, date=MON, start_time=dt.time(8), end_time=dt.time(16), paid_hours=7.5, source="manual"))  # fmt: skip
    demo.add(
        TimeEntry(user_id=c3, clock_in=T0 - dt.timedelta(days=1, hours=-1))
    )  # left open yesterday
    demo.commit()
    hdr = device(demo, as_user)
    clock["now"] = T0 + dt.timedelta(minutes=12)  # 8:12, lead2 is late
    client = as_user("teacher@demo.example")
    assert punch(client, hdr, a).status_code == 200
    # lead3 never clocked in
    rows = {
        r["name"]: r
        for r in as_user("office@demo.example")
        .get(f"/api/timeclock/board?date={MON}")
        .json()["rows"]
    }
    assert rows["Demo Lead Two"]["status"] == "in_late"
    assert rows["Demo Lead Three"]["status"] == "no_punch"
    assert "missing_clock_out" in rows["Demo Assistant One"]["flags"]
    assert "Demo Director" not in rows
    assert as_user("teacher@demo.example").get("/api/timeclock/board").status_code == 403


# ---------------------------------------------------------------- corrections
def entry_body(user, start, end, reason="forgot to clock out"):
    return {"user_id": user, "clock_in": start.isoformat(), "clock_out": end.isoformat() if end else None, "reason": reason}  # fmt: skip


def test_only_director_or_office_correct_records_and_every_change_is_logged(demo, as_user, clock):
    clock["now"] = T0 + dt.timedelta(days=2)
    me = uid(demo, "lead2@demo.example")
    office = as_user("office@demo.example")
    r = office.post("/api/timeclock/entries", json=entry_body(me, T0, T0 + dt.timedelta(hours=8)))
    assert r.status_code == 201 and r.json()["minutes"] == 480 and r.json()["edited"]
    eid = r.json()["id"]
    assert office.post("/api/timeclock/entries", json=entry_body(me, T0 + dt.timedelta(hours=1), T0 + dt.timedelta(hours=2))).status_code == 409  # overlap  # fmt: skip
    assert (
        office.post(
            "/api/timeclock/entries", json=entry_body(me, T0, T0 - dt.timedelta(hours=1))
        ).status_code
        == 422
    )
    assert office.post("/api/timeclock/entries", json=entry_body(me, T0 + dt.timedelta(days=5), None)).status_code == 422  # future  # fmt: skip
    assert office.post("/api/timeclock/entries", json={**entry_body(me, T0, None), "reason": "x"}).status_code == 422  # reason needed  # fmt: skip
    naive = {**entry_body(me, T0, None), "clock_in": "2026-12-07T08:00:00"}
    assert (
        office.post("/api/timeclock/entries", json=naive).status_code == 422
    )  # time zone required
    assert as_user("teacher@demo.example").post("/api/timeclock/entries", json=entry_body(me, T0, None)).status_code == 403  # fmt: skip
    assert as_user("admin@demo.example").put(f"/api/timeclock/entries/{eid}", json=entry_body(me, T0, T0 + dt.timedelta(hours=7))).status_code == 403  # fmt: skip
    edit = office.put(f"/api/timeclock/entries/{eid}", json=entry_body(me, T0, T0 + dt.timedelta(hours=7), "left early"))  # fmt: skip
    assert edit.json()["minutes"] == 420 and edit.json()["edit_reason"] == "left early"
    assert office.post(
        f"/api/timeclock/entries/{eid}/void", json={"reason": "entered twice"}
    ).json()["voided"]
    assert (
        office.get(f"/api/timeclock/entries?start={MON}&end={MON}").json() == []
    )  # voided entries are hidden
    assert demo.query(TimeEntry).count() == 1  # never deleted
    actions = [a.action for a in demo.query(AuditEntry).filter_by(entity="time_entry")]
    assert actions == ["add", "edit", "void"]


# ---------------------------------------------------------------- hours, overtime, payroll
def add_hours(db, email, day, hours, start_h=8):
    u = uid(db, email)
    s = dt.datetime.combine(
        day, dt.time(start_h + 6), tzinfo=dt.UTC
    )  # 6 hours ahead of Coralville in winter
    db.add(
        TimeEntry(user_id=u, clock_in=s, clock_out=s + dt.timedelta(hours=hours), source="manual")
    )
    db.commit()


def test_overtime_is_counted_per_week_and_payroll_totals(demo, as_user):
    email = "assist1@demo.example"
    prof = demo.query(StaffProfile).filter_by(user_id=uid(demo, email)).one()
    prof.hourly_rate_cents = 2000
    demo.commit()
    for i in range(5):  # 9 hours x 5 days = 45 in week one
        add_hours(demo, email, MON + dt.timedelta(days=i), 9)
    add_hours(demo, email, MON + dt.timedelta(days=7), 8)  # 8 hours in week two
    office = as_user("office@demo.example")
    data = office.get(f"/api/timeclock/hours?start={MON}&end={MON + dt.timedelta(days=13)}").json()
    row = next(r for r in data["rows"] if r["name"] == "Demo Assistant One")
    assert (row["regular_hours"], row["overtime_hours"], row["total_hours"]) == (48.0, 5.0, 53.0)
    assert row["gross_cents"] == round(48 * 2000 + 5 * 2000 * 1.5)
    assert all(r["name"] != "Demo Director" for r in data["rows"])
    csv_text = office.get(
        f"/api/timeclock/payroll.csv?start={MON}&end={MON + dt.timedelta(days=13)}"
    )
    assert csv_text.headers["content-type"].startswith("text/csv")
    lines = csv_text.text.strip().splitlines()
    assert (
        lines[0].startswith("Employee ID,First name,Last name,Job title,Period start")
        and len(lines) == 2
    )
    slim = office.get(f"/api/timeclock/payroll.csv?format=gusto&start={MON}&end={MON + dt.timedelta(days=13)}").text.strip().splitlines()  # fmt: skip
    assert slim[0] == "First name,Last name,Regular hours,Overtime hours" and slim[1].endswith(
        "48.00,5.00"
    )
    assert "48.00,5.00,20.00,1110.00" in lines[1]
    assert ",Demo,Assistant One," in lines[1] or "Demo Assistant,One" in lines[1]
    assert f",{MON + dt.timedelta(days=11)}," in lines[1]  # pay date = Friday of week two
    assert (
        as_user("teacher@demo.example").get("/api/timeclock/payroll.csv").status_code == 403
    )  # no pay for staff
    default_period = office.get("/api/timeclock/hours").json()
    assert (dt.date.fromisoformat(default_period["end"]) - dt.date.fromisoformat(default_period["start"])).days == 13  # fmt: skip


def test_rounding_setting_and_missing_rate_are_reported(demo, as_user):
    demo.get(Setting, "punch_rounding_minutes").value = 15
    demo.commit()
    u = uid(demo, "assist2@demo.example")
    s = dt.datetime(2026, 12, 7, 14, 7, tzinfo=dt.UTC)
    demo.add(
        TimeEntry(user_id=u, clock_in=s, clock_out=s + dt.timedelta(hours=8, minutes=1))
    )  # 8:07 to 16:08
    demo.commit()
    data = (
        as_user("director@demo.example").get(f"/api/timeclock/hours?start={MON}&end={MON}").json()
    )
    row = next(r for r in data["rows"] if r["name"] == "Demo Assistant Two")
    assert row["total_hours"] == 8.25  # 8:00 to 16:15
    assert data["missing_rate"] == []  # demo staff all have a pay rate


def test_period_boundaries_follow_the_anchor(demo):
    # the app starts fresh on the Monday after the 27 Nov 2026 payday
    assert tc.period_for(demo, dt.date(2026, 12, 4)) == (
        dt.date(2026, 11, 30),
        dt.date(2026, 12, 13),
    )
    assert tc.period_for(demo, dt.date(2026, 12, 14))[0] == dt.date(2026, 12, 14)
    assert tc.period_for(demo, dt.date(2026, 11, 27)) == (
        dt.date(2026, 11, 16),
        dt.date(2026, 11, 29),
    )


def test_spreadsheet_formula_guard():
    from app.routers.timeclock import _safe

    assert _safe("=cmd()") == "'=cmd()" and _safe("Maria Lopez") == "Maria Lopez"


def test_director_sets_a_day_total_when_someone_forgot_to_punch(demo, as_user, clock):
    clock["now"] = T0 + dt.timedelta(days=3)  # Thursday Dec 10, 8:00
    me = uid(demo, "lead2@demo.example")
    demo.add(TimeEntry(user_id=me, clock_in=T0))  # forgot to clock out on Monday
    demo.commit()
    director = as_user("director@demo.example")
    body = {
        "user_id": me,
        "date": str(MON),
        "hours": 7.5,
        "reason": "forgot to clock out, confirmed with her",
    }
    r = director.post("/api/timeclock/day-hours", json=body)
    assert r.status_code == 200 and r.json()["hours_after"] == 7.5
    entries = director.get(f"/api/timeclock/entries?start={MON}&end={MON}&user_id={me}").json()
    assert (
        len(entries) == 1
        and entries[0]["minutes"] == 450
        and entries[0]["edit_reason"].startswith("forgot")
    )
    assert (
        demo.query(TimeEntry).filter_by(user_id=me, voided=True).count() == 1
    )  # old one kept, marked removed
    assert (
        director.post(
            "/api/timeclock/day-hours", json={**body, "hours": 0, "reason": "was absent"}
        ).status_code
        == 200
    )
    assert director.get(f"/api/timeclock/entries?start={MON}&end={MON}&user_id={me}").json() == []
    assert director.post("/api/timeclock/day-hours", json={**body, "hours": 20}).status_code == 422
    assert (
        director.post("/api/timeclock/day-hours", json={**body, "date": "2026-12-20"}).status_code
        == 422
    )  # future
    assert (
        director.post("/api/timeclock/day-hours", json={**body, "reason": "x"}).status_code == 422
    )
    assert (
        as_user("teacher@demo.example").post("/api/timeclock/day-hours", json=body).status_code
        == 403
    )
    assert (
        as_user("admin@demo.example").post("/api/timeclock/day-hours", json=body).status_code == 403
    )
    assert [a.action for a in demo.query(AuditEntry).filter_by(action="set_day_hours")] == [
        "set_day_hours"
    ] * 2
