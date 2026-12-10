# ruff: noqa: F811
"""Phase 12e: absence reports, one-time pickup people, documents, calendar."""

import datetime as dt
import io

import pytest
from PIL import Image

from app.models import AuthorizedPickup, Setting
from app.models import utcnow as _now
from tests.test_phase8 import (  # noqa: F401
    mk_child,
    mk_guardian,
    parent_client,
    world,  # noqa: F401
)

_DB: list = []


@pytest.fixture(autouse=True)
def _remember_db(world):
    _DB[:] = [world["db"]]


def today() -> dt.date:
    from app.services import timeclock as tc

    return tc.local_date(_DB[0], _now())


def next_weekday(n=1) -> dt.date:
    d = today() + dt.timedelta(days=n)
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d


def test_family_reports_and_cancels_absence_and_board_shows_it(world):
    pa, a = world["pa"], world["a"]
    d = next_weekday()
    r = pa.post(
        f"/api/parent/children/{a.id}/absences", json={"day": d.isoformat(), "reason": "Fever"}
    )
    assert r.status_code == 201, r.text
    assert (
        pa.post(f"/api/parent/children/{a.id}/absences", json={"day": d.isoformat()}).status_code
        == 422
    )
    rows = pa.get(f"/api/parent/children/{a.id}/absences").json()
    assert rows[0]["reason"] == "Fever"
    staff = world["teacher"].get(f"/api/desk/absences?day={d.isoformat()}").json()
    assert staff[0]["child"] == a.name
    assert (
        pa.post(f"/api/parent/children/{a.id}/absences/{rows[0]['id']}/cancel").status_code == 200
    )
    assert pa.get(f"/api/parent/children/{a.id}/absences").json() == []


def test_absence_limits(world):
    pa, a = world["pa"], world["a"]
    far = (today() + dt.timedelta(days=90)).isoformat()
    assert pa.post(f"/api/parent/children/{a.id}/absences", json={"day": far}).status_code == 422
    past = (today() - dt.timedelta(days=1)).isoformat()
    assert pa.post(f"/api/parent/children/{a.id}/absences", json={"day": past}).status_code == 422
    # another family's child
    assert pa.post(f"/api/parent/children/{world['b'].id}/absences", json={}).status_code in (
        403,
        404,
    )


def test_one_time_pickup_needs_director_or_admin_and_works_one_day_only(world, db):
    pa, a = world["pa"], world["a"]
    d = next_weekday()
    body = {"name": "Uncle Sam", "phone": "555-0100", "relationship": "uncle", "day": d.isoformat()}
    r = pa.post(f"/api/parent/children/{a.id}/pickup-requests", json=body)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert world["office"].post(f"/api/desk/pickup-requests/{rid}/decide", json={"approve": True}).status_code == 403  # fmt: skip
    assert world["teacher"].get("/api/desk/pickup-requests").status_code == 403
    pending = world["director"].get("/api/desk/pickup-requests").json()
    assert pending[0]["name"] == "Uncle Sam"
    assert world["director"].post(f"/api/desk/pickup-requests/{rid}/decide", json={"approve": False}).status_code == 422  # fmt: skip
    r = world["director"].post(f"/api/desk/pickup-requests/{rid}/decide", json={"approve": True})
    assert r.status_code == 200 and r.json()["status"] == "approved"
    p = db.query(AuthorizedPickup).filter_by(child_id=a.id, name="Uncle Sam").one()
    assert p.valid_on == d
    assert world["director"].post(f"/api/desk/pickup-requests/{rid}/decide", json={"approve": True}).status_code == 422  # fmt: skip


def test_denied_and_cancelled_requests_make_no_pickup_person(world, db):
    pa, a = world["pa"], world["a"]
    d = next_weekday().isoformat()
    body = {"name": "Mr Grey", "phone": "555", "day": d}
    r1 = pa.post(f"/api/parent/children/{a.id}/pickup-requests", json=body).json()["id"]
    r2 = pa.post(f"/api/parent/children/{a.id}/pickup-requests", json=body).json()["id"]
    assert pa.post(f"/api/parent/children/{a.id}/pickup-requests/{r1}/cancel").status_code == 200
    r = world["director"].post(f"/api/desk/pickup-requests/{r2}/decide", json={"approve": False, "note": "Not known to us"})  # fmt: skip
    assert r.status_code == 200 and r.json()["status"] == "denied"
    assert db.query(AuthorizedPickup).filter_by(name="Mr Grey").count() == 0


def test_pickup_request_needs_phone_and_respects_window(world):
    pa, a = world["pa"], world["a"]
    d = next_weekday().isoformat()
    assert pa.post(f"/api/parent/children/{a.id}/pickup-requests", json={"name": "Al", "phone": "", "day": d}).status_code == 422  # fmt: skip
    far = (today() + dt.timedelta(days=60)).isoformat()
    assert pa.post(f"/api/parent/children/{a.id}/pickup-requests", json={"name": "Alan", "phone": "5", "day": far}).status_code == 422  # fmt: skip


def png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (50, 50), (200, 10, 10)).save(out, "PNG")
    return out.getvalue()


def upload(c, cid, raw, kind="immunization", name="rec.pdf"):
    return c.http.post(f"/api/parent/children/{cid}/documents", data={"kind": kind}, files={"file": (name, raw, "application/octet-stream")}, headers=c._h())  # fmt: skip


def test_documents_upload_and_review(world):
    pa, a = world["pa"], world["a"]
    assert upload(pa, a.id, b"not a real file").status_code == 422
    assert upload(pa, a.id, b"%PDF-1.4 hello", kind="bogus").status_code == 422
    r = upload(pa, a.id, b"%PDF-1.4 hello")
    assert r.status_code == 201 and r.json()["status"] == "received"
    r2 = upload(pa, a.id, png(), kind="physical", name="p.png")
    assert r2.status_code == 201
    assert world["teacher"].get("/api/desk/documents").status_code == 403
    rows = world["office"].get("/api/desk/documents").json()
    assert len(rows) == 2
    f = world["office"].get(f"/api/desk/documents/{r.json()['id']}/file")
    assert f.status_code == 200 and f.headers["content-type"] == "application/pdf" and "attachment" in f.headers["content-disposition"]  # fmt: skip
    bad = world["office"].post(
        f"/api/desk/documents/{r2.json()['id']}/review", json={"accept": False}
    )
    assert bad.status_code == 422
    ok = world["office"].post(f"/api/desk/documents/{r.json()['id']}/review", json={"accept": True})
    assert ok.json()["status"] == "accepted"
    mine = pa.get(f"/api/parent/children/{a.id}/documents").json()
    assert {m["status"] for m in mine} == {"accepted", "received"}
    assert "data" not in mine[0]


def test_document_size_limit_is_a_setting(world, db):
    db.get(Setting, "family_document_max_mb").value = 1
    db.commit()
    big = b"%PDF" + b"0" * (1024 * 1024 + 10)
    assert upload(world["pa"], world["a"].id, big).status_code == 422


def test_other_family_cannot_see_documents(world):
    pa = world["pa"]
    assert pa.get(f"/api/parent/children/{world['b'].id}/documents").status_code in (403, 404)


def test_calendar_shows_closures_events_and_own_items_only(world):
    d = next_weekday(3)
    e = world["office"].post("/api/desk/events", json={"title": "Picture day", "day": d.isoformat(), "start": "09:00", "end": "11:00"})  # fmt: skip
    assert e.status_code == 201
    assert world["office"].post("/api/desk/events", json={"title": "Bad", "day": d.isoformat(), "start": "11:00", "end": "09:00"}).status_code == 422  # fmt: skip
    assert world["teacher"].post("/api/desk/events", json={"title": "No", "day": d.isoformat()}).status_code == 403  # fmt: skip
    world["pa"].post(f"/api/parent/children/{world['a'].id}/absences", json={"day": next_weekday(2).isoformat()})  # fmt: skip
    cal = world["pa"].get("/api/parent/calendar").json()
    assert cal["events"][0]["title"] == "Picture day" and cal["events"][0]["start"] == "09:00"
    assert len(cal["my_absences"]) == 1
    world["office"].post(f"/api/desk/events/{e.json()['id']}/void")
    assert world["pa"].get("/api/parent/calendar").json()["events"] == []


def test_daily_report_email_switch(world):
    pa = world["pa"]
    assert pa.get("/api/parent/preferences").json() == {"daily_report_email": True}
    assert pa.put("/api/parent/preferences", json={"daily_report_email": False}).json() == {"daily_report_email": False}  # fmt: skip
    assert pa.get("/api/parent/preferences").json()["daily_report_email"] is False
    assert (
        pa.put("/api/parent/preferences", json={"daily_report_email": "x", "extra": 1}).status_code
        == 422
    )
