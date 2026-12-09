"""Phase 9 add-ons: room-wide entries and photos in daily updates."""

import io

from PIL import Image

from app.models import AuditEntry, CarePhoto, Setting
from tests.test_phase8 import mk_child, parent_client  # noqa: F401
from tests.test_phase8 import world as _world  # noqa: F401
from tests.test_phase9 import approve_all, world  # noqa: F401


def jpeg_with_gps(size=(3000, 2000)) -> bytes:
    img = Image.new("RGB", size, (200, 120, 60))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"  # make
    exif[0x8825] = {1: "N", 2: (41.0, 40.0, 0.0), 3: "W", 4: (91.0, 30.0, 0.0)}  # GPS block
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def check_in(world, child):  # noqa: F811
    r = world["office"].post("/api/attendance/check-in", json={"child_id": child.id})
    assert r.status_code in (200, 201), r.text


def upload(c, cid, data=None, name="p.jpg", caption=None):
    files = {"file": (name, data if data is not None else jpeg_with_gps(), "image/jpeg")}
    return c.http.post(f"/api/care/children/{cid}/photos", files=files, data={"caption": caption or ""}, headers=c._h())  # fmt: skip


def allow(world, child):  # noqa: F811
    r = world["director"].put(
        f"/api/care/children/{child.id}/photo-consent", json={"photo_consent": True}
    )
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------- bulk


def test_bulk_entry_for_checked_in_children_and_reports_skipped(world):  # noqa: F811
    t, a, b = world["teacher"], world["a"], world["b"]
    check_in(world, a)  # b is not checked in
    r = t.post(
        "/api/care/bulk", json={"child_ids": [a.id, b.id, a.id], "kind": "nap", "minutes": 60}
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["added"] == 1 and body["skipped"][0]["child_id"] == b.id
    assert body["skipped"][0]["reason"] == "not checked in"
    assert len(t.get(f"/api/care/children/{a.id}").json()["entries"]) == 1  # duplicate id ignored
    assert t.get(f"/api/care/children/{b.id}").json()["entries"] == []


def test_bulk_validation_roles_and_sent_days(world):  # noqa: F811
    t, a, cook = world["teacher"], world["a"], world["cook"]
    check_in(world, a)
    assert (
        t.post("/api/care/bulk", json={"child_ids": [], "kind": "nap", "minutes": 5}).status_code
        == 422
    )
    assert t.post("/api/care/bulk", json={"child_ids": [a.id], "kind": "nap"}).status_code == 422
    assert t.post("/api/care/bulk", json={"child_ids": [a.id], "kind": "dance"}).status_code == 422
    assert t.post("/api/care/bulk", json={"child_ids": [9999], "kind": "mood", "detail": "x"}).status_code == 422  # fmt: skip
    assert t.post("/api/care/bulk", json={"child_ids": list(range(1, 60)), "kind": "mood", "detail": "x"}).status_code == 422  # fmt: skip
    assert cook.post("/api/care/bulk", json={"child_ids": [a.id], "kind": "mood", "detail": "x"}).status_code == 403  # fmt: skip
    t.post(f"/api/care/children/{a.id}/entries", json={"kind": "note", "detail": "hi"})
    t.post(f"/api/care/children/{a.id}/publish", json={})
    r = t.post("/api/care/bulk", json={"child_ids": [a.id], "kind": "mood", "detail": "happy"})
    assert r.json()["added"] == 0 and r.json()["skipped"][0]["reason"] == "day already sent"


# ---------------------------------------------------------------- photos


def test_photo_needs_consent_then_strips_location_data(world):  # noqa: F811
    t, a, db = world["teacher"], world["a"], world["db"]
    r = upload(t, a.id)
    assert r.status_code == 422 and "agreed to photos" in r.json()["detail"]
    allow(world, a)
    r = upload(t, a.id, caption="Painting")
    assert r.status_code == 201, r.text
    meta = r.json()
    assert max(meta["width"], meta["height"]) == 1600  # shrunk
    stored = db.get(CarePhoto, meta["id"]).data
    img = Image.open(io.BytesIO(stored))
    assert img.format == "JPEG" and len(img.getexif()) == 0  # no GPS, no camera name
    assert b"SecretCameraMaker" not in stored and b"Exif" not in stored
    shown = t.get(f"/api/care/photos/{meta['id']}")
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"
    assert "no-store" in shown.headers["cache-control"]


def test_photo_rejects_bad_files(world):  # noqa: F811
    t, a = world["teacher"], world["a"]
    allow(world, a)
    assert upload(t, a.id, data=b"not an image").status_code == 422
    assert upload(t, a.id, data=b"").status_code == 422
    assert upload(t, a.id, data=b"<svg xmlns='http://www.w3.org/2000/svg'/>").status_code == 422
    big = b"\xff\xd8\xff" + b"0" * (6 * 1024 * 1024 + 10)
    assert upload(t, a.id, data=big).status_code == 422
    gif = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif, "GIF")
    assert upload(t, a.id, data=gif.getvalue()).status_code == 422  # only JPEG, PNG, WebP


def test_photo_daily_limit_comes_from_settings(world):  # noqa: F811
    t, a, db = world["teacher"], world["a"], world["db"]
    allow(world, a)
    db.query(Setting).filter_by(key="photo_max_per_child_day").one().value = 2
    db.commit()
    small = jpeg_with_gps((200, 200))
    assert upload(t, a.id, small).status_code == 201
    assert upload(t, a.id, small).status_code == 201
    assert upload(t, a.id, small).status_code == 422


def test_parent_sees_photos_only_after_the_day_is_sent_and_only_their_own(world):  # noqa: F811
    t, pa, db, d = world["teacher"], world["pa"], world["db"], world["director"]
    a, b = world["a"], world["b"]
    allow(world, a)
    pid = upload(t, a.id, jpeg_with_gps((400, 300))).json()["id"]
    assert pa.get(f"/api/parent/children/{a.id}/photos/{pid}").status_code == 404  # draft day
    assert pa.get(f"/api/parent/children/{a.id}/updates").json() == []
    approve_all(db)
    assert (
        t.post(f"/api/care/children/{a.id}/publish", json={}).status_code == 200
    )  # photo alone is enough
    ups = pa.get(f"/api/parent/children/{a.id}/updates").json()
    assert [p["id"] for p in ups[0]["photos"]] == [pid]
    ok = pa.get(f"/api/parent/children/{a.id}/photos/{pid}")
    assert ok.status_code == 200 and ok.content[:2] == b"\xff\xd8"
    pb = parent_client(db, d, world["gb"])
    assert pb.get(f"/api/parent/children/{a.id}/photos/{pid}").status_code == 404
    assert pb.get(f"/api/parent/children/{b.id}/photos/{pid}").status_code == 404  # wrong child
    assert Client_anon(db).get(f"/api/parent/children/{a.id}/photos/{pid}").status_code in (401, 403)  # fmt: skip
    # after the day is sent the teacher cannot add or remove, the director can
    assert upload(t, a.id, jpeg_with_gps((100, 100))).status_code == 422
    assert t.post(f"/api/care/photos/{pid}/void").status_code == 403
    assert d.post(f"/api/care/photos/{pid}/void").status_code == 200
    assert pa.get(f"/api/parent/children/{a.id}/photos/{pid}").status_code == 404
    assert pa.get(f"/api/parent/children/{a.id}/updates").json()[0]["photos"] == []


def Client_anon(db):  # noqa: N802
    from tests.conftest import Client

    return Client(db).http


def test_consent_can_be_set_by_manager_or_own_parent_only(world):  # noqa: F811
    t, pa, d, db = world["teacher"], world["pa"], world["director"], world["db"]
    a, b = world["a"], world["b"]
    assert t.put(f"/api/care/children/{a.id}/photo-consent", json={"photo_consent": True}).status_code == 403  # fmt: skip
    r = pa.put(f"/api/parent/children/{a.id}/photo-consent", json={"photo_consent": True})
    assert r.status_code == 200 and pa.get("/api/parent/me").json()["children"][0]["photo_consent"] is True  # fmt: skip
    assert pa.put(f"/api/parent/children/{b.id}/photo-consent", json={"photo_consent": True}).status_code == 404  # fmt: skip
    assert upload(t, a.id, jpeg_with_gps((100, 100))).status_code == 201
    pa.put(f"/api/parent/children/{a.id}/photo-consent", json={"photo_consent": False})  # withdrawn
    assert upload(t, a.id, jpeg_with_gps((100, 100))).status_code == 422
    assert db.query(AuditEntry).filter_by(entity="photo_consent").count() == 2
    assert d.put(f"/api/care/children/{b.id}/photo-consent", json={"photo_consent": True}).status_code == 200  # fmt: skip


def test_parents_cannot_use_staff_photo_routes(world):  # noqa: F811
    pa, a = world["pa"], world["a"]
    assert pa.get("/api/care/photos/1").status_code in (401, 403)
    assert pa.post("/api/care/bulk", json={"child_ids": [a.id], "kind": "nap", "minutes": 5}).status_code in (401, 403)  # fmt: skip
    r = pa.http.post(f"/api/care/children/{a.id}/photos", files={"file": ("p.jpg", b"x", "image/jpeg")}, headers=pa._h())  # fmt: skip
    assert r.status_code in (401, 403)
