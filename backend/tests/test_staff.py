"""Phase 2 acceptance tests: training status and alerts (fake clock), pay privacy, requests."""

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app.models import (
    AvailabilityException,
    AvailabilityWindow,
    Message,
    MessageTemplate,
    Setting,
    StaffProfile,
    TrainingRecord,
    TrainingType,
    User,
)
from app.security import hash_password
from app.services import training
from tests.conftest import PASSWORD

CHI = ZoneInfo("America/Chicago")


def at(y, m, d, h=10):
    return dt.datetime(y, m, d, h, tzinfo=CHI).astimezone(dt.UTC)


NOW = at(2026, 12, 1)  # a Tuesday
TODAY = dt.date(2026, 12, 1)


@pytest.fixture()
def ready(db):
    for t in db.query(MessageTemplate):
        t.current.approved_at = dt.datetime.now(dt.UTC)
    db.get(Setting, "test_mode").value = False
    db.commit()
    return db


def user(db, email):
    return db.query(User).filter_by(email=email).one()


def ttype(db, name):
    return db.query(TrainingType).filter_by(name=name).one()


def record(db, email, type_name, completed, expires=None, hours=None):
    u = user(db, email)
    t = ttype(db, type_name)
    exp = expires or training.expiry_for(t, completed)
    r = TrainingRecord(
        user_id=u.id, type_id=t.id, completed_on=completed, expires_on=exp, hours=hours
    )
    db.add(r)
    db.commit()
    return r


def msgs(db, contains):
    return [m for m in db.query(Message) if contains in (m.idempotency_key or "")]


def cpr_keys(db, email):
    u = user(db, email)
    cpr = ttype(db, "Pediatric CPR")
    return msgs(db, f"train-{u.id}-{cpr.id}-")


def window(m):
    """Keys look like train-<user>-<type>-YYYY-MM-DD-<window>-<recipient>."""
    return int(m.idempotency_key.split("-")[6])


def run(db, now):
    return training.run_training_alerts(db, now)


# ---- status ----
def test_status_current_expiring_expired_missing(db):
    p = db.query(StaffProfile).filter_by(user_id=user(db, "teacher@demo.example").id).one()
    cpr = ttype(db, "Pediatric CPR")
    assert training.item_status(db, cpr, p, TODAY).status == "missing"
    record(
        db, "teacher@demo.example", "Pediatric CPR", TODAY, expires=TODAY + dt.timedelta(days=200)
    )
    assert training.item_status(db, cpr, p, TODAY).status == "current"
    assert training.item_status(db, cpr, p, TODAY + dt.timedelta(days=150)).status == "expiring"
    assert training.item_status(db, cpr, p, TODAY + dt.timedelta(days=201)).status == "expired"


def test_expiry_calculated_from_renewal_period(db):
    cpr = ttype(db, "Pediatric CPR")  # 24 months
    assert training.expiry_for(cpr, dt.date(2026, 1, 31)) == dt.date(2028, 1, 31)
    assert training.expiry_for(cpr, dt.date(2024, 2, 29)) == dt.date(2026, 2, 28)
    assert training.expiry_for(ttype(db, "Safety training"), TODAY) is None


def test_professional_development_counts_hours_in_last_twelve_months(db):
    p = db.query(StaffProfile).filter_by(user_id=user(db, "teacher@demo.example").id).one()
    pd = ttype(db, "Annual professional development hours")
    pd.hours_required = 20
    record(db, "teacher@demo.example", pd.name, TODAY - dt.timedelta(days=30), hours=12)
    record(db, "teacher@demo.example", pd.name, TODAY - dt.timedelta(days=400), hours=50)  # too old
    it = training.item_status(db, pd, p, TODAY)
    assert it.status == "missing" and it.detail == "12 of 20 hours"
    record(db, "teacher@demo.example", pd.name, TODAY - dt.timedelta(days=5), hours=8)
    assert training.item_status(db, pd, p, TODAY).status == "current"


# ---- alerts ----
def test_alerts_at_60_30_and_7_days_to_staff_and_director_only(ready):
    record(
        ready, "teacher@demo.example", "Pediatric CPR", TODAY, expires=TODAY + dt.timedelta(days=60)
    )
    run(ready, NOW)
    run(ready, NOW)  # repeat run changes nothing
    first = cpr_keys(ready, "teacher@demo.example")
    assert sorted(m.intended_recipient for m in first) == [
        "director@demo.example",
        "teacher@demo.example",
    ]
    assert {window(m) for m in first} == {60}

    run(ready, NOW + dt.timedelta(days=29))  # 31 days left: still the 60-day window
    assert len(cpr_keys(ready, "teacher@demo.example")) == 2
    run(ready, NOW + dt.timedelta(days=31))  # 29 days left
    run(ready, NOW + dt.timedelta(days=54))  # 6 days left
    windows = [window(m) for m in cpr_keys(ready, "teacher@demo.example")]
    assert sorted(windows) == [7, 7, 30, 30, 60, 60]
    recipients = {m.intended_recipient for m in cpr_keys(ready, "teacher@demo.example")}
    assert recipients == {"director@demo.example", "teacher@demo.example"}  # not office, not admin


def test_item_entered_late_gets_only_its_current_window(ready):
    record(
        ready, "teacher@demo.example", "Pediatric CPR", TODAY, expires=TODAY + dt.timedelta(days=20)
    )
    run(ready, NOW)
    windows = [window(m) for m in cpr_keys(ready, "teacher@demo.example")]
    assert windows == [30, 30]


def test_expired_item_gets_daily_reminder_once_per_day(ready):
    record(
        ready,
        "teacher@demo.example",
        "Pediatric CPR",
        TODAY - dt.timedelta(days=800),
        expires=TODAY - dt.timedelta(days=3),
    )
    t = user(ready, "teacher@demo.example")
    run(ready, NOW)
    run(ready, NOW + dt.timedelta(hours=3))
    assert len(msgs(ready, f"train-overdue-{t.id}-")) == 1
    run(ready, NOW + dt.timedelta(days=1))
    assert len(msgs(ready, f"train-overdue-{t.id}-")) == 2
    body = msgs(ready, f"train-overdue-{t.id}-")[0].body
    assert "Pediatric CPR: expired" in body
    assert msgs(ready, "train-overdue-dir-")  # one summary for the director


def test_missing_items_wait_for_grace_period_after_start_date(ready):
    t = user(ready, "teacher@demo.example")
    ready.query(StaffProfile).filter_by(user_id=t.id).one().start_date = TODAY - dt.timedelta(
        days=5
    )
    ready.commit()
    run(ready, NOW)
    assert not msgs(ready, f"train-overdue-{t.id}-")  # 5 days in, inside the 14-day grace
    run(ready, NOW + dt.timedelta(days=12))  # day 17
    assert len(msgs(ready, f"train-overdue-{t.id}-")) == 1


def test_unapproved_staff_template_blocks_quietly(db):
    record(
        db, "teacher@demo.example", "Pediatric CPR", TODAY, expires=TODAY + dt.timedelta(days=10)
    )
    result = run(db, NOW)
    assert result["queued"] == 0 and result["blocked"] > 0


def test_safety_cover_reports_expired_cpr(db):
    t = user(db, "teacher@demo.example")
    assert training.safety_cover(db, [t.id], TODAY)["Pediatric CPR"] is False
    record(
        db, "teacher@demo.example", "Pediatric CPR", TODAY, expires=TODAY + dt.timedelta(days=100)
    )
    assert training.safety_cover(db, [t.id], TODAY)["Pediatric CPR"] is True
    assert (
        training.safety_cover(db, [t.id], TODAY + dt.timedelta(days=101))["Pediatric CPR"] is False
    )


# ---- pay and roles ----
def test_pay_is_hidden_from_teachers_and_visible_to_managers(db, as_user):
    t = user(db, "teacher@demo.example")
    db.query(StaffProfile).filter_by(user_id=t.id).one().hourly_rate_cents = 1850
    db.commit()
    teacher = as_user("teacher@demo.example")
    assert teacher.get("/api/staff").status_code == 403
    assert teacher.get(f"/api/staff/{t.id}").status_code == 403
    mine = teacher.get("/api/me/profile").json()
    assert "hourly_rate" not in mine and "hourly_rate_cents" not in str(mine)
    assert teacher.get("/api/training/matrix").status_code == 403
    office = as_user("office@demo.example")
    rows = {r["email"]: r for r in office.get("/api/staff").json()}
    assert rows["teacher@demo.example"]["hourly_rate"] == 18.5


def test_only_admin_and_director_can_add_or_edit_staff(as_user):
    body = {
        "name": "New Teacher",
        "email": "new@demo.example",
        "job_title": "assistant_teacher",
        "hourly_rate": 16.25,
    }
    assert as_user("office@demo.example").post("/api/staff", json=body).status_code == 403
    assert as_user("teacher@demo.example").post("/api/staff", json=body).status_code == 403
    r = as_user("director@demo.example").post("/api/staff", json=body)
    assert (
        r.status_code == 201 and r.json()["role"] == "teacher" and r.json()["hourly_rate"] == 16.25
    )
    assert as_user("director@demo.example").post("/api/staff", json=body).status_code == 409
    bad = as_user("director@demo.example").post(
        "/api/staff", json={**body, "email": "x@demo.example", "job_title": "pilot"}
    )
    assert bad.status_code == 422


def test_new_staff_must_change_password_before_anything_else(db, as_user):
    from tests.conftest import Client

    director = as_user("director@demo.example")
    r = director.post(
        "/api/staff",
        json={"name": "Nina New", "email": "nina@demo.example", "job_title": "floater"},
    )
    temp = r.json()["temporary_password"]
    c = Client(db)
    assert (
        c.http.post(
            "/api/auth/login", json={"email": "nina@demo.example", "password": temp}
        ).status_code
        == 200
    )
    assert c.get("/api/rooms").status_code == 403
    assert c.get("/api/auth/me").json()["must_change_password"] is True
    assert (
        c.post(
            "/api/auth/password", json={"current_password": temp, "new_password": "short"}
        ).status_code
        == 422
    )
    ok = c.post(
        "/api/auth/password",
        json={"current_password": temp, "new_password": "A-new-long-password-1"},
    )
    assert ok.status_code == 200
    assert c.get("/api/rooms").status_code == 200


def test_edit_staff_changes_role_and_is_audited(db, as_user):
    from app.models import AuditEntry

    director = as_user("director@demo.example")
    t = user(db, "teacher@demo.example")
    r = director.patch(f"/api/staff/{t.id}", json={"job_title": "cook", "hourly_rate": 20})
    assert r.status_code == 200 and user(db, "teacher@demo.example").role == "cook"
    assert db.query(AuditEntry).filter_by(entity="staff", action="update").count() == 1


# ---- certificates ----
PDF = b"%PDF-1.4\n%fake demo certificate\n"


def test_certificate_upload_download_and_access(db, as_user):
    rec = record(db, "teacher@demo.example", "Pediatric CPR", TODAY)
    office = as_user("office@demo.example")
    ok = office.http.post(
        f"/api/training/records/{rec.id}/certificate",
        files={"file": ("cpr.pdf", PDF, "application/pdf")},
        headers=office._h(),
    )
    assert ok.status_code == 200 and ok.json()["has_certificate"]
    bad = office.http.post(
        f"/api/training/records/{rec.id}/certificate",
        files={"file": ("run.exe", b"MZ\x90\x00", "application/octet-stream")},
        headers=office._h(),
    )
    assert bad.status_code == 422
    assert office.get(f"/api/training/records/{rec.id}/certificate").content == PDF
    assert (
        as_user("teacher@demo.example")
        .get(f"/api/training/records/{rec.id}/certificate")
        .status_code
        == 200
    )
    other = User(
        email="other@demo.example",
        name="Other",
        role="teacher",
        password_hash=hash_password(PASSWORD),
    )
    db.add(other)
    db.commit()
    assert (
        as_user("other@demo.example").get(f"/api/training/records/{rec.id}/certificate").status_code
        == 404
    )


def test_certificate_too_large_is_refused(db, as_user):
    rec = record(db, "teacher@demo.example", "Pediatric CPR", TODAY)
    db.get(Setting, "certificate_max_mb").value = 1
    db.commit()
    office = as_user("office@demo.example")
    r = office.http.post(
        f"/api/training/records/{rec.id}/certificate",
        files={"file": ("big.pdf", PDF + b"0" * (1024 * 1024 + 10), "application/pdf")},
        headers=office._h(),
    )
    assert r.status_code == 413


def test_record_validation_and_expiry_calculation(db, as_user):
    office = as_user("office@demo.example")
    t = user(db, "teacher@demo.example")
    cpr = ttype(db, "Pediatric CPR")
    r = office.post(
        "/api/training/records",
        json={"user_id": t.id, "type_id": cpr.id, "completed_on": "2026-01-15"},
    )
    assert r.status_code == 201 and r.json()["expires_on"] == "2028-01-15"
    future = office.post(
        "/api/training/records",
        json={"user_id": t.id, "type_id": cpr.id, "completed_on": "2099-01-01"},
    )
    assert future.status_code == 422
    pd = ttype(db, "Annual professional development hours")
    nohours = office.post(
        "/api/training/records",
        json={"user_id": t.id, "type_id": pd.id, "completed_on": "2026-01-15"},
    )
    assert nohours.status_code == 422


# ---- matrix and export ----
def test_matrix_shows_missing_and_export_is_safe(db, as_user):
    director = as_user("director@demo.example")
    director.post(
        "/api/staff",
        json={"name": "=HYPERLINK(1)", "email": "evil@demo.example", "job_title": "cook"},
    )
    m = director.get("/api/training/matrix").json()
    cook = next(r for r in m["rows"] if r["name"] == "Demo Cook")
    statuses = {c["status"] for c in cook["cells"].values() if c}
    assert "missing" in statuses
    csv_text = director.get("/api/training/export.csv").text
    assert "Pediatric CPR" in csv_text and "'=HYPERLINK(1)" in csv_text
    assert "hourly" not in csv_text.lower()


# ---- requests ----
def test_weekly_availability_request_approval_flow(ready, as_user):
    teacher = as_user("teacher@demo.example")
    body = {
        "kind": "weekly",
        "windows": [
            {"weekday": 0, "start": "07:00", "end": "15:00"},
            {"weekday": 2, "start": "07:00", "end": "15:00"},
        ],
    }
    r = teacher.post("/api/me/requests", json=body)
    assert r.status_code == 201
    rid = r.json()["id"]
    assert ready.query(AvailabilityWindow).count() == 0  # not applied until approved
    submitted = msgs(ready, f"chreq-{rid}-submitted")
    assert {m.intended_recipient for m in submitted} == {
        "director@demo.example",
        "office@demo.example",
    }
    assert teacher.post(f"/api/requests/{rid}/decide", json={"approve": True}).status_code == 403
    office = as_user("office@demo.example")
    assert len(office.get("/api/requests").json()) == 1
    assert (
        office.post(
            f"/api/requests/{rid}/decide", json={"approve": True, "note": "Works for us"}
        ).status_code
        == 200
    )
    assert ready.query(AvailabilityWindow).count() == 2
    decision = msgs(ready, f"chreq-{rid}-decision")
    assert len(decision) == 1 and decision[0].intended_recipient == "teacher@demo.example"
    assert "approved" in decision[0].body
    assert office.post(f"/api/requests/{rid}/decide", json={"approve": False}).status_code == 422


def test_time_off_request_and_denial(ready, as_user):
    teacher = as_user("teacher@demo.example")
    r = teacher.post(
        "/api/me/requests",
        json={
            "kind": "time_off",
            "start_date": "2026-12-23",
            "end_date": "2026-12-26",
            "note": "Family trip",
        },
    )
    assert r.status_code == 201
    director = as_user("director@demo.example")
    director.post(f"/api/requests/{r.json()['id']}/decide", json={"approve": True})
    exc = ready.query(AvailabilityException).one()
    assert exc.kind == "time_off" and exc.end_date == dt.date(2026, 12, 26)
    r2 = teacher.post(
        "/api/me/requests",
        json={"kind": "time_off", "start_date": "2026-12-30", "end_date": "2026-12-31"},
    )
    director.post(
        f"/api/requests/{r2.json()['id']}/decide", json={"approve": False, "note": "Short staffed"}
    )
    assert ready.query(AvailabilityException).count() == 1
    bad = teacher.post(
        "/api/me/requests",
        json={"kind": "time_off", "start_date": "2026-12-30", "end_date": "2026-12-01"},
    )
    assert bad.status_code == 422


def test_teacher_cannot_cancel_someone_elses_request_and_can_cancel_own(db, as_user):
    teacher = as_user("teacher@demo.example")
    r = teacher.post(
        "/api/me/requests",
        json={
            "kind": "unavailable",
            "start_date": "2026-12-10",
            "end_date": "2026-12-10",
            "start": "13:00",
            "end": "17:00",
        },
    )
    rid = r.json()["id"]
    assert as_user("cook@demo.example").post(f"/api/me/requests/{rid}/cancel").status_code == 404
    assert teacher.post(f"/api/me/requests/{rid}/cancel").json()["status"] == "cancelled"


def test_manager_can_set_weekly_pattern_directly(db, as_user):
    t = user(db, "teacher@demo.example")
    office = as_user("office@demo.example")
    r = office.put(
        f"/api/staff/{t.id}/availability",
        json={"windows": [{"weekday": 1, "start": "06:30", "end": "14:30"}]},
    )
    assert r.status_code == 200
    me = as_user("teacher@demo.example").get("/api/me/profile").json()
    assert me["availability"] == [{"weekday": 1, "start": "06:30", "end": "14:30"}]
    bad = office.put(
        f"/api/staff/{t.id}/availability",
        json={"windows": [{"weekday": 1, "start": "15:00", "end": "14:30"}]},
    )
    assert bad.status_code == 422


def test_training_types_editable_by_director_only(as_user):
    types = as_user("office@demo.example").get("/api/training/types").json()
    assert any(t["name"] == "Pediatric CPR" for t in types)
    body = {
        "name": "Allergy awareness",
        "renewal_months": 12,
        "required_job_titles": ["cook", "floater"],
    }
    assert as_user("office@demo.example").post("/api/training/types", json=body).status_code == 403
    d = as_user("director@demo.example")
    assert d.post("/api/training/types", json=body).status_code == 201
    assert d.post("/api/training/types", json=body).status_code == 409
    assert (
        d.post(
            "/api/training/types", json={**body, "name": "X", "required_job_titles": ["wizard"]}
        ).status_code
        == 422
    )
