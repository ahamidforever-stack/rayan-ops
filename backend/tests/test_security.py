"""Security review checks that must keep passing: access, headers, sessions, start-up guard."""

import datetime as dt

import pytest

from app.config import Config
from app.main import app
from tests.conftest import PASSWORD

# Routes that are open on purpose. Anything new must be added here deliberately.
PUBLIC = {
    ("GET", "/healthz"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/calendar/{token}.ics"),  # long random token per person
    ("POST", "/api/webhooks/tour-booking"),  # shared-secret header
    ("POST", "/api/webhooks/sms-inbound"),  # shared-secret header; always honors STOP
    ("GET", "/u/{token}"),  # unsubscribe link (signed token)
    ("GET", "/api/kiosk/staff"),  # tablet device token
    ("POST", "/api/kiosk/punch"),
    ("POST", "/api/mobile/login"),
    ("POST", "/api/mobile/refresh"),
    ("POST", "/api/mobile/logout"),  # own secret
    ("POST", "/api/auth/set-password"),  # parent portal invitation link
    ("POST", "/api/webhooks/stripe"),  # Stripe signature; 404 unless the stripe provider is on
}
OPEN_PREFIXES: tuple[str, ...] = ()


def _all_routes():
    for path, ops in app.openapi()["paths"].items():
        for method in ops:
            if method.upper() in ("GET", "POST", "PUT", "PATCH", "DELETE"):
                yield method.upper(), path


def test_every_route_needs_a_login_unless_it_is_on_the_public_list(db):
    import re

    from fastapi.testclient import TestClient

    http = TestClient(app)
    routes = sorted(_all_routes())
    assert len(routes) > 100, "route discovery found too few routes"
    for method, path in routes:
        if (method, path) in PUBLIC or path.startswith(OPEN_PREFIXES):
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        resp = http.request(method, url, json={})
        assert resp.status_code in (401, 403), f"{method} {path} answered {resp.status_code} without a login"  # fmt: skip


def test_public_list_has_no_unknown_entries():
    existing = set(_all_routes())
    assert PUBLIC <= existing, f"stale public entries: {PUBLIC - existing}"


def test_security_headers_on_every_response(db):
    from fastapi.testclient import TestClient

    r = TestClient(app).get("/healthz")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]
    api = TestClient(app).get("/api/auth/me")
    assert api.headers["cache-control"] == "no-store"


def test_password_change_signs_out_other_devices(db, as_user):
    laptop = as_user("teacher@demo.example")
    phone = as_user("teacher@demo.example")
    assert phone.get("/api/auth/me").status_code == 200
    new = "A-much-longer-new-password-2026"
    r = laptop.post("/api/auth/password", json={"current_password": PASSWORD, "new_password": new})
    assert r.status_code == 200
    assert laptop.get("/api/auth/me").status_code == 200  # this device stays signed in
    assert phone.get("/api/auth/me").status_code == 401  # the other one is signed out


def test_session_from_before_a_reset_is_refused(db, as_user):
    from app.models import User, utcnow

    c = as_user("teacher@demo.example")
    assert c.get("/api/auth/me").status_code == 200
    u = db.query(User).filter_by(email="teacher@demo.example").one()
    u.sessions_valid_after = utcnow() + dt.timedelta(seconds=5)
    db.commit()
    assert c.get("/api/auth/me").status_code == 401


def test_production_refuses_weak_settings():
    weak = Config(env="production", secret_key="short", seed_password="ChangeMe!2026", database_url="sqlite://")  # fmt: skip
    assert len(weak.production_problems()) >= 3
    ok = Config(env="production", secret_key="x" * 40, seed_password="Another-Strong-One-1", database_url="postgresql+psycopg://u:p@h/d", email_provider="postmark")  # fmt: skip
    assert ok.production_problems() == []


@pytest.mark.parametrize("path", ["/docs", "/openapi.json"])
def test_api_docs_are_available_outside_production(db, path):
    from fastapi.testclient import TestClient

    assert TestClient(app).get(path).status_code == 200


# What a teacher, cook or substitute may open. Everything else must refuse them.
STAFF_ALLOWED = {
    "/api/auth/me", "/api/auth/status", "/api/auth/logout", "/api/auth/password", "/api/rooms", "/api/closed-days",
    "/api/me/profile", "/api/me/schedule.ics", "/api/me/colleagues", "/api/swaps", "/api/me/time", "/api/tasks/me",
}  # fmt: skip


# The check-in board is for teachers and substitutes, not the cook.
FLOOR_ONLY = {
    ("GET", "/api/attendance/board"), ("GET", "/api/attendance/pickup-options/{child_id}"),
    ("GET", "/api/staff-app/today"), ("GET", "/api/staff-app/push"), ("POST", "/api/staff-app/push/subscribe"),
    ("POST", "/api/staff-app/push/unsubscribe"), ("PUT", "/api/staff-app/push/preferences"),
    ("POST", "/api/staff-app/push/test"),
    ("POST", "/api/attendance/check-in"), ("POST", "/api/attendance/check-out"),
    ("POST", "/api/attendance/absent"), ("GET", "/api/health/safety/{child_id}"),
    ("GET", "/api/health/children/{child_id}/caregivers"),
    ("GET", "/api/incidents"), ("POST", "/api/incidents"), ("GET", "/api/incidents/{iid}"),
    ("PATCH", "/api/incidents/{iid}"), ("POST", "/api/incidents/{iid}/notice"),
    ("GET", "/api/care/day"), ("GET", "/api/care/children/{cid}"),
    ("POST", "/api/care/children/{cid}/entries"), ("POST", "/api/care/entries/{eid}/void"),
    ("POST", "/api/care/children/{cid}/publish"), ("POST", "/api/care/bulk"),
    ("POST", "/api/care/children/{cid}/photos"), ("GET", "/api/care/photos/{pid}"),
    ("POST", "/api/care/photos/{pid}/void"), ("GET", "/api/care/messages/inbox"), ("GET", "/api/care/messages/waiting"),
    ("GET", "/api/care/messages/{cid}"), ("POST", "/api/care/messages/{cid}"),
    ("GET", "/api/announcements"), ("POST", "/api/announcements"),
    ("GET", "/api/announcements/photos/{pid}"), ("POST", "/api/announcements/{aid}/void"),
    ("GET", "/api/safety/status"), ("POST", "/api/safety/checklists/{cid}/run"),
    ("POST", "/api/safety/actions/{aid}/done"), ("GET", "/api/desk/absences"),
}  # fmt: skip
# The cook may record meals served and nothing else new.
MEALS_ONLY = {("GET", "/api/care/meals"), ("POST", "/api/care/meals")}


@pytest.mark.parametrize("who", ["teacher@demo.example", "cook@demo.example"])
def test_floor_staff_cannot_reach_manager_routes(db, as_user, who):
    import re

    from app.seed_demo import seed_demo_center

    seed_demo_center(db, dt.date(2026, 12, 7))
    from app.models import User
    from app.security import hash_password

    for u in db.query(User):
        u.password_hash = hash_password(PASSWORD)
    db.commit()
    c = as_user(who)
    allowed_prefixes = ("/api/me/", "/api/swaps", "/api/auth/", "/api/kiosk", "/u/", "/calendar/")
    for method, path in sorted(_all_routes()):
        if path in STAFF_ALLOWED or path.startswith(allowed_prefixes) or (method, path) in PUBLIC:
            continue
        if who.startswith("teacher") and (method, path) in FLOOR_ONLY:
            continue
        if (method, path) in MEALS_ONLY:
            continue
        url = re.sub(r"\{[^}]+\}", "1", path)
        resp = c.http.request(method, url, headers=c._h(), json=None if method == "GET" else {})
        assert resp.status_code in (401, 403, 404, 405), f"{who} got {resp.status_code} from {method} {path}"  # fmt: skip


def test_settings_can_be_confirmed_by_the_director_but_not_by_office_or_teachers(as_user):
    d = as_user("director@demo.example")
    rows = d.get("/api/settings").json()
    key = next(
        r["key"] for r in rows if r["needs_director_confirmation"] and r["scope"] != "system"
    )
    value = next(r["value"] for r in rows if r["key"] == key)
    assert d.put(f"/api/settings/{key}", json={"value": value}).status_code == 200
    after = next(r for r in d.get("/api/settings").json() if r["key"] == key)
    assert after["needs_director_confirmation"] is False
    sysrow = next(r for r in rows if r["scope"] == "system")
    assert (
        d.put(f"/api/settings/{sysrow['key']}", json={"value": sysrow["value"]}).status_code == 403
    )
    assert (
        as_user("office@demo.example")
        .put(f"/api/settings/{key}", json={"value": value})
        .status_code
        == 403
    )
    assert as_user("teacher@demo.example").get("/api/settings").status_code == 403
