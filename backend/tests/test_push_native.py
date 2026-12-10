# ruff: noqa: F811
"""Phase 13b: notifications to phones running the store app. Only practice providers; nothing real is sent."""

import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import app
from app.models import DeviceToken, PushMessage, Setting
from app.security import throttle
from app.services import push
from tests.test_phase8 import (  # noqa: F401
    PW,
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)
from tests.test_push import noon  # noqa: E402

TOK = "fcm-token-" + "x" * 60


def setting(db, k, v):
    db.get(Setting, k).value = v
    db.commit()


@pytest.fixture()
def nw(world):
    db = world["db"]
    setting(db, "push_enabled", True)
    setting(db, "test_mode", False)
    push.FakeNativeProvider.sent.clear()
    return world


def run(db, native=None):
    return push.run_pending(db, None, noon() + dt.timedelta(hours=1), native or push.FakeNativeProvider())  # fmt: skip


def test_register_and_send_generic_text_to_the_phone(nw):
    db = nw["db"]
    r = nw["pa"].post("/api/parent/push/device", json={"platform": "ios", "token": TOK})
    assert r.status_code == 201 and r.json()["devices"] == 1
    uid = db.query(DeviceToken).one().user_id
    push.notify_user(db, uid, "message", noon(), "m1")
    db.commit()
    assert run(db)["sent"] == 1
    sent = push.FakeNativeProvider.sent
    assert sent[0]["platform"] == "ios" and sent[0]["payload"]["body"] == "You have a new message."
    assert set(sent[0]["payload"]) == {"title", "body", "tab", "kind"}  # no names, text or amounts


def test_nothing_is_sent_in_test_mode_or_when_the_parent_turned_the_kind_off(nw):
    db = nw["db"]
    pa = nw["pa"]
    pa.post("/api/parent/push/device", json={"platform": "android", "token": TOK})
    uid = db.query(DeviceToken).one().user_id
    pa.put("/api/parent/push/preferences", json={"prefs": {"announcement": False}})
    assert push.notify_user(db, uid, "announcement", noon(), "a1") is None
    setting(db, "test_mode", True)
    m = push.notify_user(db, uid, "update", noon(), "u1")
    db.commit()
    assert m is not None and m.status == "held"
    assert run(db)["sent"] == 0 and push.FakeNativeProvider.sent == []


def test_dead_tokens_are_forgotten(nw):
    db = nw["db"]
    nw["pa"].post("/api/parent/push/device", json={"platform": "android", "token": TOK})
    uid = db.query(DeviceToken).one().user_id

    class Gone:
        def send(self, dev, payload):
            return "gone"

    push.notify_user(db, uid, "update", noon(), "g1")
    db.commit()
    out = run(db, Gone())
    assert out["failed"] == 1 and db.query(DeviceToken).count() == 0


def test_registration_rules(nw):
    pa = nw["pa"]
    assert (
        pa.post("/api/parent/push/device", json={"platform": "windows", "token": TOK}).status_code
        == 422
    )
    assert (
        pa.post("/api/parent/push/device", json={"platform": "ios", "token": "short"}).status_code
        == 422
    )
    assert pa.post("/api/parent/push/device", json={"platform": "ios", "token": "has space " + "x" * 30}).status_code == 422  # fmt: skip
    for i in range(8):
        assert (
            pa.post(
                "/api/parent/push/device", json={"platform": "ios", "token": f"{i}" + TOK}
            ).status_code
            == 201
        )
    assert nw["db"].query(DeviceToken).count() == push.MAX_NATIVE
    assert pa.post("/api/parent/push/device/remove", json={"token": "7" + TOK}).json()["devices"] == push.MAX_NATIVE - 1  # fmt: skip
    # staff cannot use parent routes
    assert nw["teacher"].post("/api/parent/push/device", json={"platform": "ios", "token": TOK}).status_code == 403  # fmt: skip


def test_a_token_belongs_to_one_family_and_signing_out_the_phone_removes_it(nw):
    db = nw["db"]
    gid = mk_guardian(nw["director"], [nw["a"].id], "phone2@demo.example", name="Phone Two")
    parent_client(db, nw["director"], gid)
    throttle.fails.clear()
    http = TestClient(app)
    tok = http.post("/api/mobile/login", json={"email": "phone2@demo.example", "password": PW, "device_name": "p"}).json()  # fmt: skip
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    assert http.post("/api/parent/push/device", json={"platform": "ios", "token": TOK}, headers=h).status_code == 201  # fmt: skip
    assert db.query(DeviceToken).one().mobile_session_id == tok["session_id"]
    st = http.get("/api/parent/push", headers=h).json()
    assert st["devices"] == 1 and st["native_available"] is True
    # the same phone token registered by another account moves to that account
    nw["pa"].post("/api/parent/push/device", json={"platform": "ios", "token": TOK})
    assert db.query(DeviceToken).count() == 1
    assert db.query(DeviceToken).one().mobile_session_id is None
    # register again, then sign out: the token is forgotten
    http.post("/api/parent/push/device", json={"platform": "ios", "token": TOK}, headers=h)
    assert db.query(DeviceToken).count() == 1
    http.post("/api/mobile/logout", json={"refresh_token": tok["refresh_token"]})
    assert db.query(DeviceToken).count() == 0


def test_closing_a_phone_session_forgets_its_token_even_on_password_change(nw):
    db = nw["db"]
    gid = mk_guardian(nw["director"], [nw["a"].id], "phone3@demo.example", name="Phone Three")
    parent_client(db, nw["director"], gid)
    throttle.fails.clear()
    http = TestClient(app)
    t1 = http.post("/api/mobile/login", json={"email": "phone3@demo.example", "password": PW, "device_name": "one"}).json()  # fmt: skip
    t2 = http.post("/api/mobile/login", json={"email": "phone3@demo.example", "password": PW, "device_name": "two"}).json()  # fmt: skip
    for t, suffix in ((t1, "1"), (t2, "2")):
        h = {"Authorization": f"Bearer {t['access_token']}"}
        http.post(
            "/api/parent/push/device",
            json={"platform": "android", "token": suffix + TOK},
            headers=h,
        )
    assert db.query(DeviceToken).count() == 2
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    http.post("/api/auth/password", json={"current_password": PW, "new_password": "Another-long-password-2026"}, headers=h1)  # fmt: skip
    left = db.query(DeviceToken).all()
    assert [d.token[0] for d in left] == ["1"]


def test_config_defaults_and_production_checks():
    assert Config(env="development", database_url="sqlite://").native_push_provider == "fake"
    prod = dict(env="production", secret_key="x" * 40, seed_password="Another-Strong-One-1", database_url="postgresql+psycopg://u:p@h/d", email_provider="postmark")  # fmt: skip
    assert (
        Config(**prod).native_push_provider == "off" and Config(**prod).production_problems() == []
    )
    bad = Config(**prod, native_push_provider="fcm").production_problems()
    assert any("FCM_PROJECT_ID" in p for p in bad)
    assert any("NATIVE_PUSH_PROVIDER" in p for p in Config(**prod, native_push_provider="fake").production_problems())  # fmt: skip


class FakeHttp:
    """Stands in for the network: records calls and answers from a queue."""

    def __init__(self, answers):
        self.answers, self.calls = list(answers), []

    class R:
        def __init__(self, code, body):
            self.status_code, self._b, self.text = code, body, json.dumps(body)

        def json(self):
            return self._b

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

    def post(self, url, **kw):
        self.calls.append((url, kw))
        code, body = self.answers.pop(0)
        return self.R(code, body)


def key_file(tmp_path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()  # fmt: skip
    f = tmp_path / "sa.json"
    f.write_text(
        json.dumps({"client_email": "svc@proj.iam.gserviceaccount.com", "private_key": pem})
    )
    return str(f)


def test_fcm_provider_builds_the_request_and_handles_answers(tmp_path):
    dev = DeviceToken(user_id=1, platform="ios", token=TOK)
    http = FakeHttp([(200, {"access_token": "ya29.abc", "expires_in": 3600}), (200, {"name": "m"}), (404, {"error": {"status": "NOT_FOUND", "details": "UNREGISTERED"}}), (500, {})])  # fmt: skip
    p = push.FcmProvider("proj-1", key_file(tmp_path), http=http)
    payload = push.payload_for("message")
    assert p.send(dev, payload) == "ok"
    token_call, send_call = http.calls
    assert (
        token_call[0] == push.FcmProvider.TOKEN_URL
        and token_call[1]["data"]["assertion"].count(".") == 2
    )
    assert send_call[0] == "https://fcm.googleapis.com/v1/projects/proj-1/messages:send"
    assert send_call[1]["headers"]["Authorization"] == "Bearer ya29.abc"
    msg = send_call[1]["json"]["message"]
    assert msg["token"] == TOK and msg["notification"] == {"title": "Rayan Academy", "body": "You have a new message."}  # fmt: skip
    assert msg["data"] == {"tab": "messages", "kind": "message"}
    assert p.send(dev, payload) == "gone"  # the token was cached, no second sign-in call
    assert len(http.calls) == 3
    assert p.send(dev, payload).startswith("push service said 500")


def test_fcm_provider_survives_a_missing_key_file(tmp_path):
    p = push.FcmProvider("proj-1", str(tmp_path / "missing.json"), http=FakeHttp([]))
    assert p.send(DeviceToken(user_id=1, platform="android", token=TOK), push.payload_for("test")).startswith("could not reach")  # fmt: skip


def test_summary_counts_phones(nw):
    nw["pa"].post("/api/parent/push/device", json={"platform": "ios", "token": TOK})
    assert push.summary(nw["db"])["devices"] == 1
    assert nw["db"].query(PushMessage).count() == 0
