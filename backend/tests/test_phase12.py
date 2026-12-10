# ruff: noqa: F811
"""Phase 12b: announcements with photos (everyone or one room), consent rules, privacy."""

import io

from PIL import Image

from app.models import AuditEntry, Child, Room
from tests.test_phase8 import (  # noqa: F401
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)


def jpeg(color=(10, 120, 90)) -> bytes:
    img = Image.new("RGB", (400, 300), color)
    exif = Image.Exif()
    exif[0x8825] = {1: "N", 2: (41.0, 40.0, 0.0), 3: "W", 4: (91.0, 30.0, 0.0)}
    out = io.BytesIO()
    img.save(out, "JPEG", exif=exif)
    return out.getvalue()


def post(c, title="Picnic day", body="Bring a hat.", room_id=None, shown="", n=0):
    data = {"title": title, "body": body, "children_shown": shown}
    if room_id is not None:
        data["room_id"] = str(room_id)
    files = [("files", (f"p{i}.jpg", jpeg(), "image/jpeg")) for i in range(n)]
    return c.http.post("/api/announcements", data=data, files=files or None, headers=c._h())


def consent(world, child, on=True):
    r = world["director"].put(f"/api/care/children/{child.id}/photo-consent", json={"photo_consent": on})  # fmt: skip
    assert r.status_code == 200, r.text


def test_text_announcement_reaches_every_family(world):
    r = post(world["teacher"])
    assert r.status_code == 201, r.text
    for who in ("pa",):
        rows = world[who].get("/api/parent/announcements").json()
        assert [x["title"] for x in rows] == ["Picnic day"]
    assert world["teacher"].get("/api/announcements").json()[0]["audience"] == "Everyone"


def test_photos_need_children_shown_and_consent_for_every_one(world):
    t, a, b = world["teacher"], world["a"], world["b"]
    assert post(t, n=1).status_code == 422  # no children chosen
    r = post(t, n=1, shown=f"{a.id},{b.id}")
    assert r.status_code == 422 and "no photo consent" in r.json()["detail"]
    assert "Demo Child A" in r.json()["detail"] and "Demo Child B" in r.json()["detail"]
    consent(world, a)
    r = post(t, n=1, shown=f"{a.id},{b.id}")
    assert r.status_code == 422 and "Demo Child B" in r.json()["detail"] and "Demo Child A" not in r.json()["detail"]  # fmt: skip
    consent(world, b)
    r = post(t, n=2, shown=f"{a.id},{b.id}")
    assert r.status_code == 201 and len(r.json()["photos"]) == 2
    assert (
        world["db"].query(AuditEntry).filter_by(entity="announcement", action="create").count() == 1
    )


def test_photo_limits_and_bad_files(world):
    t, a = world["teacher"], world["a"]
    consent(world, a)
    assert post(t, n=7, shown=str(a.id)).status_code == 422  # setting default is 6
    r = t.http.post("/api/announcements", data={"title": "x", "body": "y", "children_shown": str(a.id)}, files=[("files", ("p.jpg", b"not a photo", "image/jpeg"))], headers=t._h())  # fmt: skip
    assert r.status_code == 422
    assert post(t, title=" ").status_code == 422
    assert post(t, body=" ").status_code == 422
    assert post(t, room_id=9999).status_code == 422
    assert post(t, n=1, shown="9999").status_code == 422


def test_withdrawing_consent_hides_the_photos_from_families(world):
    t, a, pa = world["teacher"], world["a"], world["pa"]
    consent(world, a)
    pid = post(t, n=1, shown=str(a.id)).json()["photos"][0]
    assert pa.get(f"/api/parent/announcements/photos/{pid}").status_code == 200
    assert pa.get("/api/parent/announcements").json()[0]["photos"] == [pid]
    consent(world, a, False)  # the family withdraws
    assert pa.get(f"/api/parent/announcements/photos/{pid}").status_code == 404
    row = pa.get("/api/parent/announcements").json()[0]
    assert row["photos"] == [] and row["title"] == "Picnic day"
    assert t.get("/api/announcements").json()[0]["photos_hidden_consent_withdrawn"] is True


def test_photo_is_clean_and_private(world):
    t, a, pa = world["teacher"], world["a"], world["pa"]
    consent(world, a)
    pid = post(t, n=1, shown=str(a.id)).json()["photos"][0]
    r = t.get(f"/api/announcements/photos/{pid}")
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    assert not Image.open(io.BytesIO(r.content)).getexif()  # location data is gone
    from fastapi.testclient import TestClient

    from app.main import app

    anon = TestClient(app)
    assert anon.get(f"/api/announcements/photos/{pid}").status_code == 401
    assert anon.get(f"/api/parent/announcements/photos/{pid}").status_code == 401
    assert (
        pa.get(f"/api/announcements/photos/{pid}").status_code == 403
    )  # parents use their own route


def test_room_announcement_only_reaches_that_rooms_families(world):
    db, director = world["db"], world["director"]
    toddler = mk_child(db, "Demo Child T", months=24)
    gt = mk_guardian(director, [toddler.id], "parent.t@demo.example", name="Pat T")
    pt = parent_client(db, director, gt)
    infant_room = db.query(Room).order_by(Room.sort_order).first()
    r = post(world["teacher"], title="Infant news", room_id=infant_room.id)
    assert r.status_code == 201, r.text
    assert [x["title"] for x in world["pa"].get("/api/parent/announcements").json()] == [
        "Infant news"
    ]
    assert pt.get("/api/parent/announcements").json() == []
    assert world["teacher"].get("/api/announcements").json()[0]["audience"] == infant_room.name


def test_taking_one_down_and_who_may_post(world):
    t, d, pa, cook = world["teacher"], world["director"], world["pa"], world["cook"]
    aid = post(t).json()["id"]
    assert pa.http.post("/api/announcements", data={"title": "x", "body": "y"}, headers=pa._h()).status_code == 403  # fmt: skip
    assert post(cook).status_code == 403
    assert pa.post(f"/api/announcements/{aid}/void").status_code == 403
    other = world["office"]
    assert other.post(f"/api/announcements/{aid}/void").status_code == 200  # the office may
    assert pa.get("/api/parent/announcements").json() == []
    assert d.post("/api/announcements/9999/void").status_code == 404
    t2 = post(t, title="Mine").json()["id"]
    assert world["cook"].post(f"/api/announcements/{t2}/void").status_code == 403


def test_old_announcements_expire_for_families(world):
    import datetime as dt

    from app.models import Announcement

    aid = post(world["teacher"]).json()["id"]
    a = world["db"].get(Announcement, aid)
    a.created_at = a.created_at - dt.timedelta(days=45)
    world["db"].commit()
    assert world["pa"].get("/api/parent/announcements").json() == []
    assert len(world["teacher"].get("/api/announcements").json()) == 1  # staff still see it


def test_family_cannot_see_a_voided_photo(world):
    t, a, pa = world["teacher"], world["a"], world["pa"]
    consent(world, a)
    made = post(t, n=1, shown=str(a.id)).json()
    t.post(f"/api/announcements/{made['id']}/void")
    assert pa.get(f"/api/parent/announcements/photos/{made['photos'][0]}").status_code == 404
    assert world["db"].query(Child).count() >= 2


# ---------------------------------------------------------------- 12c: messages and oversight


def say(c, cid, text, parent=False):
    url = f"/api/parent/children/{cid}/messages" if parent else f"/api/care/messages/{cid}"
    r = c.post(url, json={"body": text})
    assert r.status_code == 201, r.text
    return r


def test_teacher_replies_and_director_supervises_without_marking_read(world):
    import datetime as dt

    from app.models import ParentMessage

    t, d, pa, a, db = world["teacher"], world["director"], world["pa"], world["a"], world["db"]
    say(pa, a.id, "Is he eating well?", parent=True)
    rows = d.get("/api/care/messages/oversight").json()
    assert len(rows) == 1 and rows[0]["child"] == "Demo Child A" and rows[0]["unread_by_staff"] == 1
    assert rows[0]["last_from_parent"] is True and rows[0]["late"] is False
    thread = d.get(f"/api/care/messages/oversight/{a.id}").json()
    assert [m["body"] for m in thread] == ["Is he eating well?"]
    assert (
        d.get("/api/care/messages/oversight").json()[0]["unread_by_staff"] == 1
    )  # supervising does not read it
    assert [x["child_id"] for x in t.get("/api/care/messages/inbox").json()] == [
        a.id
    ]  # teacher still sees it new
    t.get(f"/api/care/messages/{a.id}")  # the teacher opens it
    assert t.get("/api/care/messages/inbox").json() == []
    say(t, a.id, "Yes, a full lunch.")
    row = d.get("/api/care/messages/oversight").json()[0]
    assert row["last_from_parent"] is False and row["waiting_hours"] is None
    # an old unanswered family message is late
    say(pa, a.id, "Thank you. And his nap?", parent=True)
    m = db.query(ParentMessage).order_by(ParentMessage.id.desc()).first()
    m.created_at = m.created_at - dt.timedelta(hours=30)
    db.commit()
    row = d.get("/api/care/messages/oversight").json()[0]
    assert row["late"] is True and 29 < row["waiting_hours"] < 31
    assert db.query(AuditEntry).filter_by(entity="message_thread", action="view").count() == 1
    dump = " ".join(str(x.after) + str(x.before) for x in db.query(AuditEntry))
    assert (
        "full lunch" not in dump and "eating well" not in dump
    )  # words never go to the audit trail


def test_only_director_and_admin_can_supervise_messages(world, as_user):
    a = world["a"]
    say(world["pa"], a.id, "Hello", parent=True)
    for who in (world["teacher"], world["cook"], world["office"], world["pa"]):
        assert who.get("/api/care/messages/oversight").status_code == 403
        assert who.get(f"/api/care/messages/oversight/{a.id}").status_code == 403
    assert as_user("admin@demo.example").get("/api/care/messages/oversight").status_code == 200
    assert world["director"].get("/api/care/messages/oversight/9999").status_code == 404


def test_a_family_never_sees_another_familys_messages(world):
    a, b = world["a"], world["b"]
    say(world["pa"], a.id, "Private to family A", parent=True)
    r = world["pa"].get(f"/api/parent/children/{b.id}/messages")
    assert r.status_code == 404
    assert world["pa"].post(f"/api/parent/children/{b.id}/messages", json={"body": "hi"}).status_code == 404  # fmt: skip
