# ruff: noqa: F811
"""Phase 13c: app links files, account deletion requests."""

import pytest
from fastapi.testclient import TestClient

from app import config as cfgmod
from app.main import app
from app.models import DeletionRequest, DeviceToken, Guardian, MobileSession, PushSubscription, User
from app.security import throttle
from tests.test_phase8 import (  # noqa: F401
    PW,
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)


@pytest.fixture()
def links(monkeypatch):
    def set_(**kw):
        real = cfgmod.get_config()
        patched = real.model_copy(update=kw)
        monkeypatch.setattr("app.routers.wellknown.get_config", lambda: patched)

    return set_


def test_app_link_files_are_hidden_until_configured():
    http = TestClient(app)
    assert http.get("/.well-known/apple-app-site-association").status_code == 404
    assert http.get("/.well-known/assetlinks.json").status_code == 404


def test_app_link_files_when_configured(links):
    links(
        ios_app_id="ABCDE12345.org.example.rayan",
        android_package="org.example.rayan",
        android_cert_sha256="aa:bb, CC:DD",
    )
    http = TestClient(app)
    a = http.get("/.well-known/apple-app-site-association")
    assert a.status_code == 200 and a.headers["content-type"].startswith("application/json")
    d = a.json()["applinks"]["details"][0]
    assert d["appIDs"] == ["ABCDE12345.org.example.rayan"]
    assert {list(c["?"])[0] for c in d["components"]} == {"invite", "pay", "tab"}
    g = http.get("/.well-known/assetlinks.json").json()[0]
    assert g["target"]["package_name"] == "org.example.rayan" and g["target"][
        "sha256_cert_fingerprints"
    ] == ["AA:BB", "CC:DD"]


def test_android_file_needs_both_package_and_fingerprint(links):
    links(android_package="org.example.rayan")
    assert TestClient(app).get("/.well-known/assetlinks.json").status_code == 404


def test_parent_asks_and_the_director_completes_and_the_login_closes(world):
    db = world["db"]
    gid = mk_guardian(
        world["director"], [world["a"].id], "leaving@demo.example", name="Leaving Parent"
    )
    pc = parent_client(db, world["director"], gid)
    throttle.fails.clear()
    http = TestClient(app)
    tok = http.post(
        "/api/mobile/login",
        json={"email": "leaving@demo.example", "password": PW, "device_name": "p"},
    ).json()
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    http.post("/api/parent/push/device", json={"platform": "ios", "token": "t" * 40}, headers=h)
    uid = db.query(User).filter_by(email="leaving@demo.example").one().id
    db.add(
        PushSubscription(
            user_id=uid, endpoint="https://push.example.test/zzz", p256dh="k" * 20, auth="a" * 10
        )
    )
    db.commit()

    assert pc.get("/api/parent/account-deletion").json() == {"request": None}
    r = pc.post("/api/parent/account-deletion", json={"note": "We are moving away"})
    assert r.status_code == 201 and r.json()["request"]["status"] == "requested"
    assert (
        pc.post("/api/parent/account-deletion", json={}).status_code == 422
    )  # one open request at a time
    # a request can be taken back
    assert pc.post("/api/parent/account-deletion/cancel").json()["request"]["status"] == "cancelled"
    rid = pc.post("/api/parent/account-deletion", json={}).json()["request"]["id"]

    assert world["teacher"].get("/api/desk/deletion-requests").status_code == 403
    assert (
        world["office"]
        .post(f"/api/desk/deletion-requests/{rid}/decide", json={"complete": True})
        .status_code
        == 403
    )
    rows = world["director"].get("/api/desk/deletion-requests").json()
    assert [x["who"] for x in rows] == ["Leaving Parent"]
    assert (
        world["director"]
        .post(f"/api/desk/deletion-requests/{rid}/decide", json={"complete": False})
        .status_code
        == 422
    )
    done = world["director"].post(
        f"/api/desk/deletion-requests/{rid}/decide", json={"complete": True}
    )
    assert done.status_code == 200 and done.json()["status"] == "completed"
    assert (
        world["director"]
        .post(f"/api/desk/deletion-requests/{rid}/decide", json={"complete": True})
        .status_code
        == 422
    )

    # the login is closed everywhere; the child's record and the family contact stay
    assert http.get("/api/parent/me", headers=h).status_code == 401
    assert pc.get("/api/parent/me").status_code == 401
    assert (
        http.post("/api/mobile/refresh", json={"refresh_token": tok["refresh_token"]}).status_code
        == 401
    )
    assert db.query(DeviceToken).filter_by(user_id=uid).count() == 0
    assert db.query(PushSubscription).filter_by(user_id=uid).count() == 0
    assert db.query(MobileSession).filter_by(user_id=uid, revoked=False).count() == 0
    g = db.get(Guardian, gid)
    assert g.user_id is None and g.name == "Leaving Parent" and world["a"].active
    assert db.query(User).get(uid).active is False
    assert db.query(DeletionRequest).filter_by(id=rid).one().handled_by_id is not None


def test_declined_request_keeps_the_account(world):
    db = world["db"]
    gid = mk_guardian(
        world["director"], [world["a"].id], "staying@demo.example", name="Staying Parent"
    )
    pc = parent_client(db, world["director"], gid)
    rid = pc.post("/api/parent/account-deletion", json={}).json()["request"]["id"]
    r = world["director"].post(
        f"/api/desk/deletion-requests/{rid}/decide",
        json={"complete": False, "note": "Balance still open"},
    )
    assert r.json()["status"] == "declined"
    assert pc.get("/api/parent/me").status_code == 200
    assert (
        pc.get("/api/parent/account-deletion").json()["request"]["decision_note"]
        == "Balance still open"
    )
