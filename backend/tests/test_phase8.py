"""Phase 8: parent portal, attendance board, health records, primary caregivers."""

import datetime as dt
import re

import pytest

from app.main import app
from app.models import (
    Attendance,
    AuditEntry,
    Child,
    ChildSlot,
    Role,
    Setting,
    User,
)
from app.services import families
from app.services.settings_service import get_setting
from tests.conftest import Client

PW = "A-Long-Parent-Password-26"
SECRET = "peanuts-and-shellfish-SECRET"


def mk_child(db, name="Demo Child A", months=6):
    today = dt.date.today()
    y, m = divmod(today.year * 12 + today.month - 1 - months, 12)
    c = Child(name=name, dob=dt.date(y, m + 1, 10), enrolled_from=dt.date(2025, 1, 1))
    for wd in range(5):
        c.slots.append(ChildSlot(weekday=wd, start_time=dt.time(8), end_time=dt.time(16)))
    db.add(c)
    db.commit()
    return c


def mk_guardian(
    director: Client, child_ids, email="parent.a@demo.example", can_pickup=True, name="Pat A"
):
    r = director.post(
        "/api/families/guardians",
        json={
            "name": name, "email": email,
            "links": [{"child_id": cid, "can_pickup": can_pickup} for cid in child_ids],
        },
    )  # fmt: skip
    assert r.status_code == 201, r.text
    return r.json()["id"]


def parent_client(db, director: Client, gid: int) -> Client:
    inv = director.post(f"/api/families/guardians/{gid}/portal-invite")
    assert inv.status_code == 200, inv.text
    token = inv.json()["setup_path"].split("invite=")[1]
    c = Client(db)
    r = c.http.post("/api/auth/set-password", json={"token": token, "new_password": PW})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture()
def world(db, as_user):
    director = as_user("director@demo.example")
    a, b = mk_child(db, "Demo Child A"), mk_child(db, "Demo Child B")
    ga = mk_guardian(director, [a.id], "parent.a@demo.example")
    gb = mk_guardian(director, [b.id], "parent.b@demo.example", name="Pat B")
    return {
        "db": db, "director": director, "a": a, "b": b, "ga": ga, "gb": gb,
        "office": as_user("office@demo.example"), "teacher": as_user("teacher@demo.example"),
        "cook": as_user("cook@demo.example"), "pa": parent_client(db, director, ga),
    }  # fmt: skip


# ---------------------------------------------------------------- portal accounts


def test_parent_signs_in_and_sees_only_own_child(world):
    pa = world["pa"]
    me = pa.get("/api/parent/me").json()
    assert [c["name"] for c in me["children"]] == ["Demo Child A"]
    assert me["children"][0]["today"]["status"] == "not_here_yet"
    # normal sign-in works afterwards
    c2 = Client(world["db"])
    r = c2.http.post("/api/auth/login", json={"email": "parent.a@demo.example", "password": PW})
    assert (
        r.status_code == 200 and "needs_totp_setup" in r.json() and not r.json()["needs_totp_setup"]
    )


def test_invite_link_works_once_and_expires(world, monkeypatch):
    db, director = world["db"], world["director"]
    inv = director.post(f"/api/families/guardians/{world['gb']}/portal-invite").json()
    token = inv["setup_path"].split("invite=")[1]
    c = Client(db)
    assert (
        c.http.post("/api/auth/set-password", json={"token": token, "new_password": PW}).status_code
        == 200
    )
    again = Client(db).http.post(
        "/api/auth/set-password", json={"token": token, "new_password": PW + "x"}
    )
    assert again.status_code == 422 and "already used" in again.json()["detail"]
    token2 = (
        director.post(f"/api/families/guardians/{world['gb']}/portal-invite")
        .json()["setup_path"]
        .split("invite=")[1]
    )
    monkeypatch.setattr(families, "get_setting", lambda db, k: -1)
    late = Client(db).http.post(
        "/api/auth/set-password", json={"token": token2, "new_password": PW}
    )
    assert late.status_code == 422 and "expired" in late.json()["detail"]
    bad = Client(db).http.post(
        "/api/auth/set-password", json={"token": "nonsense", "new_password": PW}
    )
    assert bad.status_code == 422


def test_set_password_rejects_short_password_and_staff_tokens(world):
    db = world["db"]
    short = Client(db).http.post(
        "/api/auth/set-password", json={"token": "x", "new_password": "short"}
    )
    assert short.status_code == 422
    staff = db.query(User).filter_by(email="teacher@demo.example").one()
    tok = families.make_invite(db, staff)
    r = Client(db).http.post("/api/auth/set-password", json={"token": tok, "new_password": PW})
    assert r.status_code == 422  # a staff member cannot be taken over with a portal link


def test_invite_needs_email_and_unique_email(world):
    d = world["director"]
    g = d.post("/api/families/guardians", json={"name": "No Email"}).json()["id"]
    assert d.post(f"/api/families/guardians/{g}/portal-invite").status_code == 422
    g2 = d.post(
        "/api/families/guardians", json={"name": "Clash", "email": "teacher@demo.example"}
    ).json()["id"]
    assert d.post(f"/api/families/guardians/{g2}/portal-invite").status_code == 422


def test_deactivated_guardian_cannot_sign_in(world):
    r = world["director"].put(f"/api/families/guardians/{world['ga']}", json={"active": False})
    assert r.status_code == 200
    assert world["pa"].get("/api/parent/me").status_code == 401
    r = Client(world["db"]).http.post(
        "/api/auth/login", json={"email": "parent.a@demo.example", "password": PW}
    )
    assert r.status_code == 401


def test_parent_can_change_own_password_and_see_me(world):
    pa = world["pa"]
    assert pa.get("/api/auth/me").json()["role"] == "parent"
    r = pa.post("/api/auth/password", json={"current_password": PW, "new_password": PW + "-new"})
    assert r.status_code == 200


# ---------------------------------------------------------------- isolation


def test_parent_cannot_touch_another_family(world):
    pa, b = world["pa"], world["b"]
    for method, url in [
        ("get", f"/api/parent/children/{b.id}/attendance"),
        ("post", f"/api/parent/children/{b.id}/check-in"),
        ("post", f"/api/parent/children/{b.id}/check-out"),
        ("get", f"/api/parent/children/{b.id}/health"),
        ("get", f"/api/parent/children/{b.id}/pickups"),
        ("get", "/api/parent/children/99999/health"),
    ]:
        assert getattr(pa, method)(url).status_code == 404, url
    assert pa.put(f"/api/parent/children/{b.id}/health", json={"allergies": "x"}).status_code == 404


def test_every_staff_route_refuses_a_parent_session(world):
    """Call every route as a parent. Only parent routes and sign-in may ever succeed."""
    pa = world["pa"]
    skipped = ("/api/parent", "/api/auth/", "/api/mobile/devices")  # parent routes
    checked = 0
    for path, ops in app.openapi()["paths"].items():
        if not path.startswith("/api") or path.startswith(skipped):
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        for method in ops:
            r = pa.http.request(method.upper(), url, headers=pa._h(), json={})
            assert r.status_code >= 400, f"parent got {r.status_code} from {method} {path}"
            checked += 1
    assert checked > 100  # the sweep really ran


# ---------------------------------------------------------------- attendance


def test_check_in_and_out_by_teacher(world):
    t, a = world["teacher"], world["a"]
    assert (
        t.post(
            "/api/attendance/check-in", json={"child_id": a.id, "dropped_off_by": "Pat A"}
        ).status_code
        == 201
    )
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["status"] == "here" and row["dropped_off_by"] == "Pat A"
    assert (
        t.post("/api/attendance/check-in", json={"child_id": a.id}).status_code == 409
    )  # already in
    out = t.post("/api/attendance/check-out", json={"child_id": a.id})
    assert out.status_code == 422 or out.status_code == 409 or out.status_code == 422
    opts = t.get(f"/api/attendance/pickup-options/{a.id}").json()
    assert [o["name"] for o in opts] == ["Pat A"]
    ok = t.post(
        "/api/attendance/check-out",
        json={"child_id": a.id, "pickup_kind": "guardian", "pickup_id": opts[0]["id"]},
    )
    assert ok.status_code == 200
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["status"] == "left" and row["picked_up_by"] == "Pat A"
    assert (
        t.post(
            "/api/attendance/check-out",
            json={"child_id": a.id, "pickup_kind": "guardian", "pickup_id": opts[0]["id"]},
        ).status_code
        == 409
    )


def test_pickup_must_be_authorized(world):
    t, d, a, b = world["teacher"], world["director"], world["a"], world["b"]
    t.post("/api/attendance/check-in", json={"child_id": a.id})
    # a guardian of another child is not on this child's list
    assert (
        t.post(
            "/api/attendance/check-out",
            json={"child_id": a.id, "pickup_kind": "guardian", "pickup_id": world["gb"]},
        ).status_code
        == 409
    )
    # an authorized pickup of another child is refused
    p = d.post(f"/api/families/children/{b.id}/pickups", json={"name": "Grandma B"}).json()["id"]
    assert (
        t.post(
            "/api/attendance/check-out",
            json={"child_id": a.id, "pickup_kind": "authorized", "pickup_id": p},
        ).status_code
        == 409
    )
    # a parent marked "may not pick up" is refused
    nop = mk_guardian(d, [a.id], "nopickup@demo.example", can_pickup=False, name="No Pickup")
    assert (
        t.post(
            "/api/attendance/check-out",
            json={"child_id": a.id, "pickup_kind": "guardian", "pickup_id": nop},
        ).status_code
        == 409
    )
    # the child's own authorized person is accepted
    p2 = d.post(f"/api/families/children/{a.id}/pickups", json={"name": "Aunt A"}).json()["id"]
    assert (
        t.post(
            "/api/attendance/check-out",
            json={"child_id": a.id, "pickup_kind": "authorized", "pickup_id": p2},
        ).status_code
        == 200
    )


def test_release_to_someone_not_on_the_list_needs_a_manager_and_reason(world):
    t, o, a = world["teacher"], world["office"], world["a"]
    t.post("/api/attendance/check-in", json={"child_id": a.id})
    body = {
        "child_id": a.id,
        "pickup_kind": "override",
        "other_name": "Neighbour N",
        "reason": "Mother phoned, ID checked",
    }
    assert t.post("/api/attendance/check-out", json=body).status_code == 409  # teacher may not
    assert o.post("/api/attendance/check-out", json={**body, "reason": ""}).status_code == 409
    assert o.post("/api/attendance/check-out", json=body).status_code == 200
    row = next(
        r for r in o.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["picked_up_by"] == "Neighbour N" and "not on the list" in row["note"]


def test_absence_and_void(world):
    t, d, a = world["teacher"], world["director"], world["a"]
    assert (
        t.post("/api/attendance/absent", json={"child_id": a.id, "reason": "sick"}).status_code
        == 201
    )
    assert t.post("/api/attendance/absent", json={"child_id": a.id}).status_code == 409
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["status"] == "absent"
    # they came after all: the absence is voided automatically
    assert t.post("/api/attendance/check-in", json={"child_id": a.id}).status_code == 201
    visit = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )["visit_id"]
    assert (
        t.post(
            f"/api/attendance/{visit}/void", json={"reason": "tapped the wrong child"}
        ).status_code
        == 403
    )
    assert (
        d.post(
            f"/api/attendance/{visit}/void", json={"reason": "tapped the wrong child"}
        ).status_code
        == 200
    )
    assert d.post(f"/api/attendance/{visit}/void", json={"reason": "again"}).status_code == 409
    assert d.post(f"/api/attendance/{visit}/void", json={"reason": "x"}).status_code == 422
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["status"] in ("expected", "absent") and row["status"] != "here"
    assert (
        t.post("/api/attendance/check-in", json={"child_id": a.id}).status_code == 201
    )  # can try again


def test_cannot_mark_absent_after_arrival_and_unknown_child(world):
    t, a = world["teacher"], world["a"]
    t.post("/api/attendance/check-in", json={"child_id": a.id})
    assert t.post("/api/attendance/absent", json={"child_id": a.id}).status_code == 409
    assert t.post("/api/attendance/check-in", json={"child_id": 99999}).status_code == 404


def test_board_roles(world):
    assert world["cook"].get("/api/attendance/board").status_code == 403
    assert (
        world["cook"].post("/api/attendance/check-in", json={"child_id": world["a"].id}).status_code
        == 403
    )
    for who in ("teacher", "office", "director"):
        assert world[who].get("/api/attendance/board").status_code == 200


def test_not_enrolled_child_cannot_check_in(world):
    db, t = world["db"], world["teacher"]
    c = mk_child(db, "Demo Future")
    c.enrolled_from = dt.date.today() + dt.timedelta(days=30)
    db.commit()
    assert t.post("/api/attendance/check-in", json={"child_id": c.id}).status_code == 409


def test_child_left_checked_in_from_an_earlier_day_is_flagged(world):
    db, t, a = world["db"], world["teacher"], world["a"]
    old = dt.date.today() - dt.timedelta(days=2)
    db.add(
        Attendance(
            child_id=a.id,
            day=old,
            status="present",
            checked_in_at=dt.datetime.now(dt.UTC) - dt.timedelta(days=2),
        )
    )
    db.commit()
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["left_over_from"] == old.isoformat()


def test_two_visits_in_one_day(world):
    t, a = world["teacher"], world["a"]
    pid = t.get(f"/api/attendance/pickup-options/{a.id}").json()[0]["id"]
    t.post("/api/attendance/check-in", json={"child_id": a.id})
    t.post(
        "/api/attendance/check-out",
        json={"child_id": a.id, "pickup_kind": "guardian", "pickup_id": pid},
    )
    assert (
        t.post("/api/attendance/check-in", json={"child_id": a.id}).status_code == 201
    )  # back from an appointment
    assert world["db"].query(Attendance).filter_by(child_id=a.id).count() == 2


def test_parent_check_in_and_out(world):
    pa, t, a = world["pa"], world["teacher"], world["a"]
    assert pa.post(f"/api/parent/children/{a.id}/check-in").status_code == 201
    assert pa.get("/api/parent/me").json()["children"][0]["today"]["status"] == "here"
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["status"] == "here" and row["dropped_off_by"] == "Pat A"
    assert pa.post(f"/api/parent/children/{a.id}/check-in").status_code == 409
    assert pa.post(f"/api/parent/children/{a.id}/check-out").status_code == 200
    me = pa.get("/api/parent/me").json()["children"][0]["today"]
    assert me["status"] == "picked_up" and me["picked_up_by"] == "Pat A"
    hist = pa.get(f"/api/parent/children/{a.id}/attendance").json()
    assert len(hist) == 1 and hist[0]["status"] == "present"


def test_parent_without_pickup_right_cannot_check_out_and_setting_can_turn_it_off(world):
    db, d = world["db"], world["director"]
    c = mk_child(db, "Demo Child C")
    g = mk_guardian(d, [c.id], "nopick@demo.example", can_pickup=False, name="No Pick")
    p = parent_client(db, d, g)
    assert p.post(f"/api/parent/children/{c.id}/check-in").status_code == 201
    assert p.post(f"/api/parent/children/{c.id}/check-out").status_code == 409
    db.merge(Setting(key="parent_checkin_enabled", value=False, scope="operations"))
    db.commit()
    assert get_setting(db, "parent_checkin_enabled") is False
    assert world["pa"].post(f"/api/parent/children/{world['a'].id}/check-in").status_code == 403


def test_unlinking_a_guardian_removes_access(world):
    d, pa, a = world["director"], world["pa"], world["a"]
    assert d.delete(f"/api/families/guardians/{world['ga']}/children/{a.id}").status_code == 200
    assert pa.get("/api/parent/me").json()["children"] == []
    assert pa.get(f"/api/parent/children/{a.id}/health").status_code == 404


# ---------------------------------------------------------------- health records


def test_health_privacy_by_role(world):
    d, t, o, cook, a = (
        world["director"],
        world["teacher"],
        world["office"],
        world["cook"],
        world["a"],
    )
    r = d.put(
        f"/api/health/children/{a.id}",
        json={"allergies": SECRET, "medications": "inhaler", "conditions": "asthma",
              "physician_name": "Dr Demo", "physical_date": dt.date.today().isoformat(),
              "immunizations": [{"name": "MMR", "date": "2026-01-02"}], "immunizations_complete": True},
    )  # fmt: skip
    assert r.status_code == 200
    assert o.get(f"/api/health/children/{a.id}").json()["allergies"] == SECRET
    assert (
        t.get(f"/api/health/children/{a.id}").status_code == 403
    )  # teachers get the safety view only
    assert cook.get(f"/api/health/children/{a.id}").status_code == 403
    assert cook.get(f"/api/health/safety/{a.id}").status_code == 403
    s = t.get(f"/api/health/safety/{a.id}").json()
    assert s == {"allergies": SECRET, "dietary": None, "has_medication": True}
    row = next(
        r for r in t.get("/api/attendance/board").json()["children"] if r["child_id"] == a.id
    )
    assert row["safety_alert"] == ["allergy", "medication"]  # flags only, never the text
    assert SECRET not in str(row)


def test_health_values_never_reach_the_audit_log(world):
    db, d, a, pa = world["db"], world["director"], world["a"], world["pa"]
    d.put(f"/api/health/children/{a.id}", json={"allergies": SECRET, "conditions": SECRET + "2"})
    d.get(f"/api/health/children/{a.id}")
    pa.put(f"/api/parent/children/{a.id}/health", json={"dietary": SECRET + "3"})
    entries = db.query(AuditEntry).filter(AuditEntry.entity == "child_health").all()
    assert len(entries) == 3
    for e in entries:
        assert SECRET not in str(e.before) + str(e.after)
    upd = [e for e in entries if e.action == "update"][0]
    assert sorted(upd.after["fields"]) == ["allergies", "conditions"]
    assert any(e.action == "view" for e in entries)


def test_parent_edit_is_flagged_for_review_and_cannot_set_immunization_status(world):
    d, pa, a = world["director"], world["pa"], world["a"]
    r = pa.put(f"/api/parent/children/{a.id}/health", json={"allergies": "eggs"})
    assert r.status_code == 200 and r.json()["needs_review"] is True
    assert (
        pa.put(
            f"/api/parent/children/{a.id}/health", json={"immunizations_complete": True}
        ).status_code
        == 422
    )
    assert (
        pa.put(f"/api/parent/children/{a.id}/health", json={"immunizations": []}).status_code == 422
    )
    assert any(
        "parent_update_to_review" in x["issues"]
        for x in d.get("/api/health/review").json()
        if x["child_id"] == a.id
    )
    d.put(f"/api/health/children/{a.id}", json={"allergies": "eggs"})
    assert pa.get(f"/api/parent/children/{a.id}/health").json()["needs_review"] is False


def test_health_review_list_flags_missing_overdue_incomplete(world):
    d, a, b = world["director"], world["a"], world["b"]
    issues = {x["child_id"]: x["issues"] for x in d.get("/api/health/review").json()}
    assert issues[a.id] == ["no_record"]
    old = (dt.date.today() - dt.timedelta(days=400)).isoformat()
    d.put(
        f"/api/health/children/{a.id}", json={"physical_date": old, "immunizations_complete": False}
    )
    d.put(
        f"/api/health/children/{b.id}",
        json={"physical_date": dt.date.today().isoformat(), "immunizations_complete": True},
    )
    issues = {x["child_id"]: x["issues"] for x in d.get("/api/health/review").json()}
    assert issues[a.id] == ["physical_overdue", "immunizations_incomplete"]
    assert b.id not in issues
    # the list never carries health values
    assert "allergies" not in str(d.get("/api/health/review").json())


def test_health_input_validation(world):
    d, a = world["director"], world["a"]
    p = f"/api/health/children/{a.id}"
    assert (
        d.put(
            p, json={"physical_date": (dt.date.today() + dt.timedelta(days=30)).isoformat()}
        ).status_code
        == 422
    )
    assert d.put(p, json={"allergies": "x" * 501}).status_code == 422
    assert d.put(p, json={"immunizations": [{"name": ""}]}).status_code == 422
    assert (
        d.put(p, json={"immunizations": [{"name": "MMR", "date": "not a date"}]}).status_code == 422
    )
    assert d.put("/api/health/children/99999", json={}).status_code == 404


# ---------------------------------------------------------------- primary caregivers


def test_primary_caregiver_rules(world):
    db, d, t, a = world["db"], world["director"], world["teacher"], world["a"]
    teacher = db.query(User).filter_by(email="teacher@demo.example").one()
    assert [g["child_id"] for g in d.get("/api/health/caregivers/gaps").json()] == [
        a.id,
        world["b"].id,
    ]
    r = d.post(f"/api/health/children/{a.id}/caregivers", json={"user_id": teacher.id})
    assert r.status_code == 201 and r.json()["kind"] == "primary"
    assert [g["child_id"] for g in d.get("/api/health/caregivers/gaps").json()] == [world["b"].id]
    assert (
        d.post(f"/api/health/children/{a.id}/caregivers", json={"user_id": teacher.id}).status_code
        == 422
    )  # already
    cook = db.query(User).filter_by(email="cook@demo.example").one()
    assert (
        d.post(f"/api/health/children/{a.id}/caregivers", json={"user_id": cook.id}).status_code
        == 422
    )
    assert t.get(f"/api/health/children/{a.id}/caregivers").status_code == 200
    assert (
        t.post(f"/api/health/children/{a.id}/caregivers", json={"user_id": teacher.id}).status_code
        == 403
    )


def test_new_primary_replaces_old_and_end_works(world):
    db, d, a = world["db"], world["director"], world["a"]
    t1 = db.query(User).filter_by(email="teacher@demo.example").one()
    t2 = User(
        email="t2@demo.example", name="Demo Teacher Two", role=Role.TEACHER, password_hash="x"
    )
    db.add(t2)
    db.commit()
    first = d.post(
        f"/api/health/children/{a.id}/caregivers",
        json={"user_id": t1.id, "start_date": "2026-01-01"},
    ).json()
    d.post(f"/api/health/children/{a.id}/caregivers", json={"user_id": t2.id})
    rows = d.get(f"/api/health/children/{a.id}/caregivers").json()
    assert [r["name"] for r in rows] == ["Demo Teacher Two"]
    ended = d.post(f"/api/health/caregivers/{rows[0]['id']}/end", json={"end_date": "2025-12-31"})
    assert ended.status_code == 422  # before it started
    assert d.post(f"/api/health/caregivers/{rows[0]['id']}/end", json={}).status_code == 200
    assert first["id"]


def test_toddler_is_not_listed_as_needing_a_primary_caregiver(world):
    db, d = world["db"], world["director"]
    toddler = mk_child(db, "Demo Toddler", months=24)
    assert toddler.id not in [g["child_id"] for g in d.get("/api/health/caregivers/gaps").json()]
