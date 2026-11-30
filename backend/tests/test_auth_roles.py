import pyotp
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.models import User
from tests.conftest import PASSWORD, Client


def test_wrong_password_rejected(db):
    r = TestClient(app).post(
        "/api/auth/login", json={"email": "teacher@demo.example", "password": "x"}
    )
    assert r.status_code == 401


def test_login_locks_after_five_failures(db):
    c = TestClient(app)
    for _ in range(5):
        assert (
            c.post(
                "/api/auth/login", json={"email": "cook@demo.example", "password": "bad"}
            ).status_code
            == 401
        )
    assert (
        c.post(
            "/api/auth/login", json={"email": "cook@demo.example", "password": PASSWORD}
        ).status_code
        == 429
    )


def test_director_without_totp_must_set_up_first(db):
    user = db.query(User).filter_by(email="director@demo.example").one()
    user.totp_enabled, user.totp_secret = False, None
    db.commit()
    c = Client(db)
    r = c.http.post("/api/auth/login", json={"email": user.email, "password": PASSWORD})
    assert r.status_code == 200 and r.json()["needs_totp_setup"] is True
    assert c.get("/api/rooms").status_code == 403  # blocked until two-step is set up
    secret = c.post("/api/auth/totp/setup").json()["secret"]
    assert (
        c.post("/api/auth/totp/confirm", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    )
    assert c.get("/api/rooms").status_code == 200


def test_totp_code_required_when_enabled(db):
    r = TestClient(app).post(
        "/api/auth/login", json={"email": "admin@demo.example", "password": PASSWORD}
    )
    assert r.status_code == 401 and r.json()["detail"] == "totp_required"


def test_teacher_signs_in_without_totp(as_user):
    assert as_user("teacher@demo.example").get("/api/auth/me").json()["role"] == "teacher"


def test_csrf_header_required_for_changes(as_user):
    c = as_user("admin@demo.example")
    r = c.http.put("/api/settings/test_mode", json={"value": True})  # no CSRF header
    assert r.status_code == 403


@pytest.mark.parametrize(
    "email,method,url,body,expected",
    [
        ("teacher@demo.example", "get", "/api/users", None, 403),
        ("teacher@demo.example", "get", "/api/settings", None, 403),
        ("teacher@demo.example", "get", "/api/templates", None, 403),
        ("teacher@demo.example", "get", "/api/rooms", None, 200),
        ("cook@demo.example", "get", "/api/messages", None, 403),
        ("office@demo.example", "get", "/api/users", None, 403),
        ("office@demo.example", "put", "/api/rooms/1", {"capacity": 15}, 403),
        (
            "office@demo.example",
            "post",
            "/api/closed-days",
            {"date": "2026-12-24", "reason": "Holiday"},
            201,
        ),
        ("director@demo.example", "put", "/api/rooms/1", {"capacity": 16}, 200),
        (
            "director@demo.example",
            "put",
            "/api/settings/test_mode",
            {"value": False},
            403,
        ),  # system
        ("director@demo.example", "put", "/api/settings/min_adults_on_site", {"value": 2}, 200),
        ("director@demo.example", "get", "/api/users", None, 403),
        ("admin@demo.example", "put", "/api/settings/test_mode", {"value": True}, 200),
        ("admin@demo.example", "get", "/api/users", None, 200),
    ],
)
def test_role_matrix(as_user, email, method, url, body, expected):
    c = as_user(email)
    r = getattr(c, method)(url, **({"json": body} if body is not None else {}))
    assert r.status_code == expected, r.text


def test_only_admin_creates_users(as_user):
    new = {
        "email": "new@demo.example",
        "name": "New",
        "role": "teacher",
        "password": "Another-Long-Pass-1",
    }
    assert as_user("director@demo.example").post("/api/users", json=new).status_code == 403
    assert as_user("admin@demo.example").post("/api/users", json=new).status_code == 201
