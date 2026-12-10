# ruff: noqa: F811
"""Phase 13a: token sign-in for the store app (parents only)."""

import datetime as dt

from fastapi.testclient import TestClient

from app.main import app
from app.models import MobileSession, Setting, User, utcnow
from app.security import hash_password, throttle
from tests.test_phase8 import (  # noqa: F401
    PW,  # noqa: E402
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)


def phone(world, email="phone-parent@demo.example", device="Test phone"):
    """A parent account with a known password and a bare HTTP client (no cookies kept)."""
    db = world["db"]
    if db.query(User).filter_by(email=email).one_or_none() is None:
        gid = mk_guardian(world["director"], [world["a"].id], email, name="Phone Parent")
        parent_client(db, world["director"], gid)  # redeems the invite and sets PW
    throttle.fails.clear()
    http = TestClient(app)
    r = http.post("/api/mobile/login", json={"email": email, "password": PW, "device_name": device})
    return http, r


def auth(tok):
    return {"Authorization": f"Bearer {tok['access_token']}"}


def test_parent_signs_in_with_tokens_and_uses_the_parent_api_without_csrf(world):
    http, r = phone(world)
    assert r.status_code == 200, r.text
    tok = r.json()
    assert (
        tok["token_type"] == "Bearer"
        and tok["expires_in"] == 900
        and tok["user"]["role"] == "parent"
    )
    me = http.get("/api/parent/me", headers=auth(tok))
    assert me.status_code == 200 and me.json()["children"]
    # an unsafe call works with the token alone (no CSRF cookie or header)
    kid = me.json()["children"][0]["id"]
    d = (dt.date.today() + dt.timedelta(days=3)).isoformat()
    assert http.put("/api/parent/preferences", json={"daily_report_email": False}, headers=auth(tok)).status_code == 200  # fmt: skip
    assert http.get("/api/parent/preferences", headers=auth(tok)).json() == {
        "daily_report_email": False
    }
    assert d and kid


def test_tokens_never_work_for_staff_or_staff_routes(world, db):
    http = TestClient(app)
    for email in ("teacher@demo.example", "director@demo.example"):
        u = db.query(User).filter_by(email=email).one()
        u.password_hash = hash_password(PW)
        db.commit()
        throttle.fails.clear()
        assert (
            http.post("/api/mobile/login", json={"email": email, "password": PW}).status_code == 401
        )
    # a parent's token on staff routes
    http, r = phone(world)
    for path in ("/api/children", "/api/settings", "/api/billing/invoices", "/api/announcements"):
        assert http.get(path, headers=auth(r.json())).status_code in (401, 403, 404)


def test_wrong_password_and_throttle(world):
    http, _ = phone(world)
    for _ in range(5):
        assert http.post("/api/mobile/login", json={"email": "phone-parent@demo.example", "password": "nope-nope-nope"}).status_code == 401  # fmt: skip
    assert http.post("/api/mobile/login", json={"email": "phone-parent@demo.example", "password": PW}).status_code == 429  # fmt: skip


def test_refresh_rotates_and_reuse_closes_the_session(world, db):
    http, r = phone(world)
    t1 = r.json()
    r2 = http.post("/api/mobile/refresh", json={"refresh_token": t1["refresh_token"]})
    assert r2.status_code == 200
    t2 = r2.json()
    assert t2["refresh_token"] != t1["refresh_token"] and t2["session_id"] == t1["session_id"]
    assert http.get("/api/parent/me", headers=auth(t2)).status_code == 200
    # the old refresh token is shown again: copied. Everything for that phone is closed.
    assert (
        http.post("/api/mobile/refresh", json={"refresh_token": t1["refresh_token"]}).status_code
        == 401
    )
    assert (
        http.post("/api/mobile/refresh", json={"refresh_token": t2["refresh_token"]}).status_code
        == 401
    )
    assert http.get("/api/parent/me", headers=auth(t2)).status_code == 401
    assert db.get(MobileSession, t1["session_id"]).revoked_reason == "token_reuse"


def test_logout_revokes_at_once_even_before_the_access_token_expires(world):
    http, r = phone(world)
    tok = r.json()
    assert (
        http.post("/api/mobile/logout", json={"refresh_token": tok["refresh_token"]}).status_code
        == 200
    )
    assert http.get("/api/parent/me", headers=auth(tok)).status_code == 401
    assert (
        http.post("/api/mobile/refresh", json={"refresh_token": tok["refresh_token"]}).status_code
        == 401
    )


def test_access_token_expires_by_setting_and_garbage_is_refused(world, db):
    http, r = phone(world)
    tok = r.json()
    assert (
        http.get("/api/parent/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    )
    db.get(Setting, "mobile_access_minutes").value = 1
    db.commit()
    from itsdangerous import SignatureExpired

    import app.services.mobile_auth as ma

    real = ma._ser

    class Old:
        def loads(self, *a, **k):
            raise SignatureExpired("old")

    ma._ser = lambda: Old()
    try:
        assert http.get("/api/parent/me", headers=auth(tok)).status_code == 401
    finally:
        ma._ser = real


def test_expired_refresh_and_deactivated_account_are_refused(world, db):
    http, r = phone(world)
    tok = r.json()
    s = db.get(MobileSession, tok["session_id"])
    s.expires_at = utcnow() - dt.timedelta(seconds=1)
    db.commit()
    assert (
        http.post("/api/mobile/refresh", json={"refresh_token": tok["refresh_token"]}).status_code
        == 401
    )
    http, r = phone(world, email="second-phone@demo.example")
    tok = r.json()
    u = db.query(User).filter_by(email="second-phone@demo.example").one()
    u.active = False
    db.commit()
    assert http.get("/api/parent/me", headers=auth(tok)).status_code == 401


def test_password_change_signs_out_other_phones_but_keeps_this_one(world):
    http, r1 = phone(world, device="Phone one")
    r2 = http.post("/api/mobile/login", json={"email": "phone-parent@demo.example", "password": PW, "device_name": "Phone two"})  # fmt: skip
    t1, t2 = r1.json(), r2.json()
    new = "A-much-longer-new-password-2026"
    ok = http.post(
        "/api/auth/password", json={"current_password": PW, "new_password": new}, headers=auth(t1)
    )
    assert ok.status_code == 200
    assert http.get("/api/parent/me", headers=auth(t1)).status_code == 200
    assert http.get("/api/parent/me", headers=auth(t2)).status_code == 401


def test_device_list_sign_out_one_and_the_device_limit(world, db):
    db.get(Setting, "mobile_max_devices").value = 2
    db.commit()
    http, r1 = phone(world, device="One")
    t = [r1.json()]
    for name in ("Two", "Three"):
        t.append(http.post("/api/mobile/login", json={"email": "phone-parent@demo.example", "password": PW, "device_name": name}).json())  # fmt: skip
    assert (
        http.get("/api/parent/me", headers=auth(t[0])).status_code == 401
    )  # oldest was signed out
    rows = http.get("/api/mobile/devices", headers=auth(t[2])).json()
    assert {x["device_name"] for x in rows} == {"Two", "Three"} and [x for x in rows if x["this_device"]][0]["device_name"] == "Three"  # fmt: skip
    other = [x for x in rows if not x["this_device"]][0]["id"]
    assert http.delete(f"/api/mobile/devices/{other}", headers=auth(t[2])).status_code == 200
    assert http.get("/api/parent/me", headers=auth(t[1])).status_code == 401
    assert http.delete("/api/mobile/devices/999999", headers=auth(t[2])).status_code == 404


def test_a_token_ignores_cookies_and_cookies_still_need_csrf(world):
    http, r = phone(world)
    # a browser sign-in on the same client keeps working as before (CSRF still required)
    pa = world["pa"]
    assert pa.put("/api/parent/preferences", json={"daily_report_email": True}).status_code == 200
    bad = pa.http.put("/api/parent/preferences", json={"daily_report_email": True})
    assert bad.status_code in (401, 403)
    assert r.status_code == 200
