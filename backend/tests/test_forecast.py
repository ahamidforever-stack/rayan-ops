"""Phase 4: forecast scenarios, shortfall and overstaffing alerts, dashboard, reports, digest."""

import datetime as dt

import pytest

from app.models import (
    Lead,
    LeadStatus,
    Message,
    MessageTemplate,
    Schedule,
    Shift,
    StaffProfile,
    User,
)
from app.security import hash_password
from app.seed_demo import seed_demo_center
from app.services import followups, forecast, metrics, reports
from tests.conftest import PASSWORD

MON = dt.date(2026, 12, 7)
NOW = dt.datetime(2026, 12, 7, 15, 0, tzinfo=dt.UTC)  # 9:00 Monday in Coralville


@pytest.fixture()
def demo(db):
    seed_demo_center(db, MON)
    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    return db


def add_lead(db, status, start, program="preschool", days=None, n=1):
    for i in range(n):
        db.add(
            Lead(
                parent_name=f"Demo Parent {status} {i}", email=f"p{status}{i}@demo.example", source="website",
                status=status, program=program, start_date_wanted=start, schedule_days=days,
            )
        )  # fmt: skip
    db.commit()


def week(data, monday):
    return next(w for w in data["weeks"] if w["week_start"] == monday)


def test_weighted_lead_changes_only_the_expected_scenario_for_its_room_and_week(demo):
    before = forecast.build(demo, MON)
    start = MON + dt.timedelta(days=14)
    add_lead(
        demo, LeadStatus.PENDING_PAPERWORK, start, "preschool", n=10
    )  # 10 x 80% x 1.1 (busy December) = 8.8 children
    after = forecast.build(demo, MON)
    room = next(r["id"] for r in after["rooms"] if r["name"] == "Preschool")
    key = str(room)
    b, a = week(before, start)["scenarios"], week(after, start)["scenarios"]
    assert a["confirmed"]["rooms"][key] == b["confirmed"]["rooms"][key]  # enrolled children only
    assert a["expected"]["rooms"][key]["children_peak"] == pytest.approx(b["expected"]["rooms"][key]["children_peak"] + 8.8)  # fmt: skip
    assert (
        a["optimistic"]["rooms"][key]["children_peak"]
        > a["expected"]["rooms"][key]["children_peak"]
    )
    # the week before their start date is unchanged, and the weeks after include them
    earlier = week(after, start - dt.timedelta(days=7))["scenarios"]["expected"]["rooms"][key]
    assert (
        earlier == week(before, start - dt.timedelta(days=7))["scenarios"]["expected"]["rooms"][key]
    )
    later = week(after, start + dt.timedelta(days=7))["scenarios"]["expected"]["rooms"][key]
    assert later["children_peak"] > week(before, start + dt.timedelta(days=7))["scenarios"]["expected"]["rooms"][key]["children_peak"]  # fmt: skip


def test_leads_without_a_start_date_or_age_are_listed_not_guessed(demo):
    add_lead(demo, LeadStatus.INTERESTED, None)
    add_lead(demo, LeadStatus.INTERESTED, MON, program=None)
    data = forecast.build(demo, MON)
    assert {s["reason"] for s in data["skipped_leads"]} == {
        "no start date",
        "no birth date or program",
    }
    assert any(a["kind"] == "leads_ignored" for a in data["alerts"])


def test_weights_and_season_come_from_settings(demo):
    from app.models import Setting

    start = MON + dt.timedelta(days=7)
    add_lead(
        demo, LeadStatus.TOURED, start, "preschool", n=4
    )  # 4 x 25% x 1.1 = 1.1 children in December
    key = str(next(r["id"] for r in forecast.build(demo, MON)["rooms"] if r["name"] == "Preschool"))
    base = week(forecast.build(demo, MON), start)["scenarios"]["expected"]["rooms"][key][
        "children_peak"
    ]
    demo.merge(Setting(key="forecast_seasonal_factors", value={"12": 0.5}, scope="operations", description="x", needs_director_confirmation=True))  # fmt: skip
    demo.commit()
    slow = week(forecast.build(demo, MON), start)["scenarios"]["expected"]["rooms"][key][
        "children_peak"
    ]
    assert base - slow == pytest.approx(0.6)  # 1.1 becomes 0.5: 4 x .25 x (1.1 - 0.5)


def _drop_all_teachers(db):
    for p in db.query(StaffProfile).filter(StaffProfile.job_title.in_(("lead_teacher", "assistant_teacher", "floater", "substitute"))):  # fmt: skip
        p.user.active = False
    db.commit()


def test_urgent_shortfall_emails_director_and_office_once(demo):
    _drop_all_teachers(demo)
    data = forecast.build(demo, MON)
    urgent = [e for e in data["episodes"]["expected"] if e["urgent"]]
    assert urgent and "start recruiting now" in urgent[0]["text"]
    out = forecast.run_alerts(demo, NOW)
    assert out["urgent"] >= 1 and out["queued"] >= 2
    msgs = demo.query(Message).filter(Message.subject.like("%Urgent: not enough teachers%")).all()
    assert {m.intended_recipient for m in msgs} >= {"director@demo.example", "office@demo.example"}
    again = forecast.run_alerts(demo, NOW + dt.timedelta(minutes=5))
    assert again["queued"] == 0  # same shortage, same week: no duplicate email
    assert demo.query(Message).filter(
        Message.subject.like("%Urgent: not enough teachers%")
    ).count() == len(msgs)


def test_urgent_email_can_go_out_on_a_weekend(demo):
    _drop_all_teachers(demo)
    saturday = dt.datetime(2026, 12, 12, 16, 0, tzinfo=dt.UTC)
    forecast.run_alerts(demo, saturday)
    m = demo.query(Message).filter(Message.subject.like("%Urgent%")).first()
    assert m is not None and m.send_after <= saturday  # urgent bypasses weekend quiet hours


def test_a_shortage_far_away_is_a_warning_with_a_hire_by_date_and_sends_nothing(demo):
    add_lead(demo, LeadStatus.PENDING_PAPERWORK, MON + dt.timedelta(days=56), "infant", n=60)
    data = forecast.build(demo, MON)
    eps = data["episodes"]["expected"]
    assert eps and not eps[0]["urgent"]
    assert eps[0]["hire_by"] == eps[0]["first_date"] - dt.timedelta(days=21)
    assert "start recruiting by" in eps[0]["text"]
    assert forecast.run_alerts(demo, NOW)["queued"] == 0
    assert data["episodes"]["confirmed"] == []  # the enrolled children alone are fine


def test_minimum_two_adults_is_reported_on_its_own_line(demo):
    wk = forecast.build(demo, MON)["weeks"][0]
    assert wk["min_adults"]["needed_hours"] == pytest.approx(2 * 11.5 * 5)
    assert wk["min_adults"]["available_hours"] >= wk["min_adults"]["needed_hours"]


def _overstaff(db, weeks=3, teachers_per_day=9):
    people = db.query(StaffProfile).filter(StaffProfile.job_title.in_(("lead_teacher", "assistant_teacher", "floater"))).all()  # fmt: skip
    room = 1
    for w in range(weeks):
        monday = MON + dt.timedelta(days=7 * w)
        sched = Schedule(week_start=monday, status="draft")
        db.add(sched)
        db.flush()
        for d in range(5):
            for p in people[:teachers_per_day]:
                db.add(Shift(schedule_id=sched.id, user_id=p.user_id, date=monday + dt.timedelta(days=d), start_time=dt.time(7), end_time=dt.time(16), room_id=room, paid_hours=8.5, source="manual"))  # fmt: skip
    db.commit()


def test_overstaffing_suggests_only_the_three_allowed_actions_and_shows_cost(demo):
    for p in demo.query(StaffProfile):
        p.hourly_rate_cents = 2000
    demo.commit()
    _overstaff(demo)
    over = forecast.build(demo, MON)["overstaffing"]
    assert over["findings"], "three heavy weeks in a row should be flagged"
    f = over["findings"][0]
    assert f["weeks"] >= 2 and f["excess_hours"] > 0 and f["excess_cents"] and f["excess_cents"] > 0
    assert [s["action"] for s in f["suggestions"]] == list(forecast.ALLOWED_OVERSTAFF_ACTIONS)
    assert set(forecast.ALLOWED_OVERSTAFF_ACTIONS) == {
        "shorter_shifts",
        "move_teacher",
        "unpaid_time_off",
    }


def test_one_heavy_week_is_not_flagged(demo):
    _overstaff(demo, weeks=1)
    assert forecast.build(demo, MON)["overstaffing"]["findings"] == []


# ---------------------------------------------------------------- dashboard, reports, digest
def test_dashboard_has_every_metric_and_is_manager_only(demo, as_user):
    d = as_user("director@demo.example").get("/api/dashboard")
    assert d.status_code == 200
    body = d.json()
    for key in ("occupancy", "ratio", "alerts", "hours", "labor", "leads", "training", "approvals", "clock", "schedules", "totals"):  # fmt: skip
        assert key in body
    assert len(body["hours"]) == 12 and len(body["labor"]) == 8
    assert {"funnel", "by_source", "response"} <= set(body["leads"])
    assert as_user("teacher@demo.example").get("/api/dashboard").status_code == 403
    assert as_user("teacher@demo.example").get("/api/forecast").status_code == 403


def test_every_report_runs_on_screen_and_as_csv(demo, as_user):
    c = as_user("director@demo.example")
    cat = c.get("/api/reports/catalog").json()
    assert {r["key"] for r in cat} == set(reports.CATALOG)
    for r in cat:
        js = c.get(f"/api/reports/run/{r['key']}")
        assert js.status_code == 200, r["key"]
        assert js.json()["tables"]
        csv_resp = c.get(f"/api/reports/run/{r['key']}?format=csv")
        assert csv_resp.status_code == 200 and csv_resp.headers["content-type"].startswith(
            "text/csv"
        )
    assert c.get("/api/reports/run/nope").status_code == 404
    assert c.get("/api/reports/run/leads?start=2026-01-01&end=2024-01-01").status_code == 422
    assert (
        as_user("teacher@demo.example").get("/api/reports/run/hours").status_code == 403
    )  # no pay data


def test_csv_neutralises_spreadsheet_formulas():
    rep = {"title": "=x", "description": "d", "summary": [["+a", "-b"]], "tables": [{"title": "t", "columns": ["@c"], "rows": [["=1+1"]]}]}  # fmt: skip
    text = reports.to_csv(rep)
    assert "'=x" in text and "'=1+1" in text and "'@c" in text and "'+a" in text


def test_monday_digest_has_staffing_and_team_sections(demo):
    _drop_all_teachers(demo)
    text = followups.build_digest(demo, NOW)
    assert "STAFFING" in text and "URGENT" in text and "TEAM AND SCHEDULES" in text
    assert "Waiting for your approval" in text and "Training and records" in text


def test_lead_funnel_counts_stages(demo):
    add_lead(demo, LeadStatus.NEW, None)
    add_lead(demo, LeadStatus.INTERESTED, None)
    add_lead(demo, LeadStatus.ACTIVE, None)
    m = metrics.lead_metrics(demo)
    f = {x["stage"]: x["count"] for x in m["funnel"]}
    assert (
        f["Enquiries"] >= 3
        and f["Enquiries"] >= f["Toured"] >= f["Ready to enroll"] >= f["Enrolled"] >= 1
    )


def test_dashboard_stays_fast_with_25_staff_and_100_leads(demo, as_user):
    import random
    import time

    from app.models import StaffProfile

    rnd = random.Random(3)
    for i in range(16):
        u = User(
            email=f"perf{i}@demo.example", name=f"Perf Staff {i}", role="teacher", password_hash="x"
        )
        demo.add(u)
        demo.flush()
        demo.add(StaffProfile(user_id=u.id, job_title="assistant_teacher", employment_type="full_time", start_date=dt.date(2025, 9, 1), hourly_rate_cents=1700))  # fmt: skip
    for i in range(100):
        demo.add(Lead(parent_name=f"Perf Parent {i}", email=f"pp{i}@demo.example", source="website", status=rnd.choice(["toured", "interested", "pending_paperwork", "waiting_for_cca", "new"]), program=rnd.choice(["infant", "toddler", "preschool"]), start_date_wanted=MON + dt.timedelta(days=rnd.randint(7, 80))))  # fmt: skip
    demo.commit()
    c = as_user("director@demo.example")
    t = time.perf_counter()
    assert c.get("/api/dashboard").status_code == 200
    assert c.get("/api/forecast").status_code == 200
    assert time.perf_counter() - t < 5.0, "dashboard plus forecast should take well under 5 seconds"
