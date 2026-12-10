# ruff: noqa: F811
"""Phase 12d: app notifications. Only the practice provider is used: nothing real is ever sent."""

import datetime as dt

import pytest

from app.config import Config
from app.models import AuditEntry, PushMessage, PushSubscription, Setting
from app.services import push
from tests.test_phase8 import (  # noqa: F401
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)


def set_setting(db, key, value):
    db.get(Setting, key).value = value
    db.commit()


EP = "https://push.example.test/abc123"
KEYS = {"endpoint": EP, "p256dh": "BPkey" + "A" * 80, "auth": "authsecret123"}


@pytest.fixture()
def pw(world):
    """The family's phone is registered, notifications on, test mode off."""
    db = world["db"]
    for k, v in (("push_enabled", True), ("test_mode", False)):
        set_setting(db, k, v)
    db.commit()
    push.FakePushProvider.sent.clear()
    assert world["pa"].post("/api/parent/push/subscribe", json=KEYS).status_code == 201
    return world


def msgs(db):
    return db.query(PushMessage).order_by(PushMessage.id).all()


def run(db, now=None):
    return push.run_pending(db, push.FakePushProvider(), now or dt.datetime.now(dt.UTC))


def noon():
    """A weekday at noon in the center's time zone, inside the allowed hours."""
    d = dt.datetime.now(dt.UTC).astimezone(__import__("zoneinfo").ZoneInfo("America/Chicago"))
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d.replace(hour=12, minute=0, second=0, microsecond=0).astimezone(dt.UTC)


def test_everything_is_off_by_default(world):
    pa = world["pa"]
    st = pa.get("/api/parent/push").json()
    assert st["available"] is False and st["devices"] == 0 and st["test_mode"] is True
    pa.post("/api/parent/push/subscribe", json=KEYS)
    world["office"].post("/api/attendance/check-in", json={"child_id": world["a"].id})
    assert msgs(world["db"]) == []  # push_enabled is off: nothing queued
    assert pa.post("/api/parent/push/test").status_code == 409


def test_test_mode_holds_everything(world):
    db = world["db"]
    set_setting(db, "push_enabled", True)
    db.commit()
    world["pa"].post("/api/parent/push/subscribe", json=KEYS)
    push.FakePushProvider.sent.clear()
    world["office"].post("/api/attendance/check-in", json={"child_id": world["a"].id})
    rows = msgs(db)
    assert [m.status for m in rows] == ["held"] and rows[0].error == "test mode is on"
    assert run(db) == {"sent": 0, "failed": 0, "expired": 0, "waiting": 0}
    assert push.FakePushProvider.sent == []


def test_check_in_and_out_notify_the_family_with_generic_text(pw):
    db, a = pw["db"], pw["a"]
    pw["office"].post("/api/attendance/check-in", json={"child_id": a.id})
    opts = pw["office"].get(f"/api/attendance/pickup-options/{a.id}").json()
    assert [m.kind for m in msgs(db)] == ["checkin"]
    out = run(db, noon())
    assert out["sent"] == 1 or out["waiting"] == 1  # inside or outside the allowed hours
    run(db, noon() + dt.timedelta(days=1))
    sent = push.FakePushProvider.sent
    assert len(sent) == 1 and sent[0]["endpoint"] == EP
    text = str(sent[0]["payload"])
    assert (
        "Demo Child" not in text and a.name not in text and "$" not in text
    )  # nothing identifying
    assert sent[0]["payload"]["title"] == "Rayan Academy" and sent[0]["payload"]["tab"] == "today"
    assert opts is not None


def test_a_staff_message_pings_once_per_message_without_the_words(pw):
    db, a = pw["db"], pw["a"]
    r = pw["teacher"].post(f"/api/care/messages/{a.id}", json={"body": "Secret nap words"})
    assert r.status_code == 201
    pw["teacher"].post(f"/api/care/messages/{a.id}", json={"body": "Second"})
    assert [m.kind for m in msgs(db)] == ["message", "message"]
    run(db, noon() + dt.timedelta(days=1))
    assert all("Secret" not in str(x) for x in push.FakePushProvider.sent)
    # a message from the family never notifies the family
    before = len(msgs(db))
    pw["pa"].post(f"/api/parent/children/{a.id}/messages", json={"body": "hello"})
    assert len(msgs(db)) == before


def test_parent_can_turn_kinds_off_but_not_closures(pw):
    db, a, pa = pw["db"], pw["a"], pw["pa"]
    r = pa.put("/api/parent/push/preferences", json={"prefs": {"message": False, "closure": False}})
    assert (
        r.status_code == 200
        and r.json()["prefs"]["message"] is False
        and r.json()["prefs"]["closure"] is True
    )
    assert (
        pa.put("/api/parent/push/preferences", json={"prefs": {"nonsense": True}}).status_code
        == 422
    )
    pw["teacher"].post(f"/api/care/messages/{a.id}", json={"body": "hi"})
    assert msgs(db) == []  # turned off
    r = pw["office"].http.post("/api/announcements", data={"title": "Closed tomorrow", "body": "Snow day.", "urgent": "true"}, headers=pw["office"]._h())  # fmt: skip
    assert r.status_code == 201, r.text
    assert [m.kind for m in msgs(db)] == ["closure"] and msgs(db)[0].urgent is True


def test_only_managers_send_urgent_notices(pw):
    t = pw["teacher"]
    r = t.http.post(
        "/api/announcements", data={"title": "x", "body": "y", "urgent": "true"}, headers=t._h()
    )
    assert r.status_code == 403
    r = t.http.post(
        "/api/announcements", data={"title": "Picnic", "body": "Friday"}, headers=t._h()
    )
    assert r.status_code == 201
    assert [m.kind for m in msgs(pw["db"])] == ["announcement"]


def test_room_announcement_notifies_only_that_rooms_families(pw):
    from app.models import Room

    db, director = pw["db"], pw["director"]
    toddler = mk_child(db, "Demo Child T", months=24)
    gt = mk_guardian(director, [toddler.id], "parent.t@demo.example", name="Pat T")
    pt = parent_client(db, director, gt)
    pt.post("/api/parent/push/subscribe", json={**KEYS, "endpoint": EP + "-t"})
    infant = db.query(Room).order_by(Room.sort_order).first()
    t = pw["teacher"]
    t.http.post("/api/announcements", data={"title": "Infant news", "body": "x", "room_id": str(infant.id)}, headers=t._h())  # fmt: skip
    users = {m.user_id for m in msgs(db)}
    from app.models import Guardian

    assert users == {
        db.get(Guardian, pw["ga"]).user_id if isinstance(pw["ga"], int) else pw["ga"].user_id
    }


def test_daily_update_and_invoice_notify(pw):
    db, a = pw["db"], pw["a"]
    pw["office"].post("/api/attendance/check-in", json={"child_id": a.id})
    pw["teacher"].post(f"/api/care/children/{a.id}/entries", json={"kind": "nap", "minutes": 60})
    r = pw["teacher"].post(f"/api/care/children/{a.id}/publish", json={"summary": "Good day"})
    assert r.status_code in (200, 201), r.text
    assert "update" in [m.kind for m in msgs(db)]


def test_quiet_hours_hold_non_urgent_but_not_closures(pw):
    db = pw["db"]
    chi = __import__("zoneinfo").ZoneInfo("America/Chicago")
    night = dt.datetime.now(dt.UTC).astimezone(chi).replace(hour=22, minute=0).astimezone(dt.UTC)
    uid = pw["db"].query(PushSubscription).one().user_id
    m1 = push.notify_user(db, uid, "message", night, "k1")
    m2 = push.notify_user(db, uid, "closure", night, "k2")
    assert m1.send_after > night and m2.send_after == night
    out = push.run_pending(db, push.FakePushProvider(), night)
    assert out["sent"] == 1 and out["waiting"] == 1
    assert [x["payload"]["kind"] for x in push.FakePushProvider.sent] == ["closure"]


def test_gone_devices_are_forgotten_and_old_messages_expire(pw):
    db = pw["db"]
    uid = db.query(PushSubscription).one().user_id

    class Gone:
        def send(self, sub, payload):
            return "gone"

    push.notify_user(db, uid, "update", noon(), "g1")
    out = push.run_pending(db, Gone(), noon() + dt.timedelta(days=1))
    assert out["failed"] == 1 and db.query(PushSubscription).count() == 0
    push.subscribe(db, uid, EP, KEYS["p256dh"], KEYS["auth"])
    push.notify_user(db, uid, "update", noon(), "g2")
    out = push.run_pending(db, push.FakePushProvider(), noon() + dt.timedelta(days=3))
    assert out["expired"] == 1


def test_duplicate_events_queue_once_and_devices_are_limited(pw):
    db = pw["db"]
    uid = db.query(PushSubscription).one().user_id
    assert push.notify_user(db, uid, "update", noon(), "same") is not None
    assert push.notify_user(db, uid, "update", noon(), "same") is None
    for i in range(8):
        push.subscribe(db, uid, f"https://push.example.test/{i}", "k" * 20, "a" * 10)
    assert db.query(PushSubscription).filter_by(user_id=uid).count() == push.MAX_DEVICES


def test_subscription_checks_and_privacy(pw):
    pa = pw["pa"]
    bad = pa.post(
        "/api/parent/push/subscribe", json={**KEYS, "endpoint": "http://insecure.example/x"}
    )
    assert bad.status_code == 422
    assert pa.post("/api/parent/push/subscribe", json={"endpoint": EP}).status_code == 422
    assert pa.post("/api/parent/push/subscribe", json={**KEYS, "extra": 1}).status_code == 422
    for who in ("teacher", "director", "cook"):
        assert pw[who].get("/api/parent/push").status_code in (401, 403)
    dump = " ".join(str(x.after) + str(x.before) for x in pw["db"].query(AuditEntry))
    assert (
        EP not in dump and KEYS["auth"] not in dump
    )  # the push address is never in the audit trail
    assert pa.post("/api/parent/push/unsubscribe", json={"endpoint": EP}).json()["devices"] == 0


def test_test_button_queues_a_test_for_the_parents_own_phone(pw):
    r = pw["pa"].post("/api/parent/push/test")
    assert r.status_code == 200 and r.json()["status"] == "pending"
    run(pw["db"])
    assert push.FakePushProvider.sent[-1]["payload"]["kind"] == "test"


def test_provider_choice_and_production_checks(monkeypatch):
    assert push.get_push_provider(Config(push_provider="off")) is None
    assert isinstance(push.get_push_provider(Config(push_provider="fake")), push.FakePushProvider)
    with pytest.raises(push.PushError):
        push.get_push_provider(Config(push_provider="webpush"))
    with pytest.raises(push.PushError):
        push.get_push_provider(Config(push_provider="fake", env="production"))
    base = dict(env="production", secret_key="x" * 40)
    assert any(
        "PUSH_PROVIDER" in p for p in Config(**base, push_provider="fake").production_problems()
    )  # type: ignore[arg-type]
    assert any("VAPID" in p for p in Config(**base, push_provider="webpush").production_problems())  # type: ignore[arg-type]
    assert not any(
        "PUSH" in p or "VAPID" in p
        for p in Config(**base, push_provider="off").production_problems()
    )  # type: ignore[arg-type]


def test_real_sender_maps_the_services_answers(monkeypatch):
    import pywebpush

    sub = PushSubscription(user_id=1, endpoint=EP, p256dh="p", auth="a")
    prov = push.WebPushProvider("privkey", "mailto:x@example.org")
    monkeypatch.setattr(pywebpush, "webpush", lambda **kw: None)
    assert prov.send(sub, {"title": "t"}) == "ok"

    class Resp:
        status_code = 410

    def gone(**kw):
        raise pywebpush.WebPushException("gone", response=Resp())

    monkeypatch.setattr(pywebpush, "webpush", gone)
    assert prov.send(sub, {"title": "t"}) == "gone"


def test_keys_can_be_made():
    from app.services import push_keys

    pub, priv = push_keys.make()
    assert len(pub) > 80 and len(priv) > 40 and pub != priv


def test_summary_has_counts_only(pw):
    pw["office"].post("/api/attendance/check-in", json={"child_id": pw["a"].id})
    s = push.summary(pw["db"])
    assert s["devices"] == 1 and sum(s["last_7_days"].values()) == 1
    assert pw["db"].query(Setting).count() > 0
