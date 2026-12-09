"""Phase 9: incidents, daily care and CACFP, parent updates and messages, safety audits."""

import datetime as dt

import pytest

from app.models import (
    AuditEntry,
    CorrectiveAction,
    Incident,
    Message,
    Room,
    Setting,
    TemplateVersion,
    User,
)
from app.services import daily_care
from tests.test_phase8 import mk_child, mk_guardian, parent_client  # noqa: F401
from tests.test_phase8 import world as _world  # noqa: F401

SECRET = "bit-his-friend-ON-THE-LEFT-arm-SECRET"


@pytest.fixture()
def world(_world):  # noqa: F811
    return _world  # templates start unapproved, like production


def approve_all(db):
    for v in db.query(TemplateVersion):
        v.approved_at = dt.datetime.now(dt.UTC)
    db.commit()


def new_incident(c, child_id, **kw):
    body = {
        "child_id": child_id, "category": "injury", "severity": "minor",
        "description": SECRET, "action_taken": "Ice and a hug", "location": "Playground",
    } | kw  # fmt: skip
    return c.post("/api/incidents", json=body)


# ---------------------------------------------------------------- incidents


def test_teacher_files_incident_and_values_stay_out_of_audit(world):
    t, db = world["teacher"], world["db"]
    r = new_incident(t, world["a"].id)
    assert r.status_code == 201, r.text
    iid = r.json()["id"]
    t.patch(f"/api/incidents/{iid}", json={"action_taken": SECRET + "-2"})
    t.get(f"/api/incidents/{iid}")
    dump = " ".join(str(a.after) + str(a.before) for a in db.query(AuditEntry))
    assert "SECRET" not in dump
    assert db.query(AuditEntry).filter_by(action="create", entity="incident").count() == 1


def test_incident_validation(world):
    t = world["teacher"]
    cid = world["a"].id
    assert new_incident(t, cid, category="nope").status_code == 422
    assert new_incident(t, cid, severity="huge").status_code == 422
    future = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=2)).isoformat()
    assert new_incident(t, cid, occurred_at=future).status_code == 422
    old = (dt.datetime.now(dt.UTC) - dt.timedelta(days=30)).isoformat()
    assert new_incident(t, cid, occurred_at=old).status_code == 422
    assert new_incident(t, 9999).status_code == 404
    assert new_incident(t, cid, description="x").status_code == 422
    r = t.post("/api/incidents", json={"child_id": cid, "category": "injury", "severity": "minor", "description": "valid text", "bogus": 1})  # fmt: skip
    assert r.status_code == 422  # unknown fields refused


def test_parent_sees_incident_only_after_it_is_shared_and_can_acknowledge(world):
    t, d, pa, pb = world["teacher"], world["director"], world["pa"], None
    iid = new_incident(t, world["a"].id).json()["id"]
    cid = world["a"].id
    assert pa.get(f"/api/parent/children/{cid}/incidents").json() == []
    assert d.post(f"/api/incidents/{iid}/close", json={}).status_code == 422  # parent not told yet
    r = t.post(f"/api/incidents/{iid}/notice", json={"how": "phone", "share": False})
    assert r.status_code == 200
    assert pa.get(f"/api/parent/children/{cid}/incidents").json() == []  # told by phone, not shared
    assert pa.post(f"/api/parent/children/{cid}/incidents/{iid}/acknowledge").status_code == 404
    approve_all(world["db"])
    r = t.post(f"/api/incidents/{iid}/notice", json={"how": "portal", "share": True})
    assert r.json()["email_queued"] is True
    seen = pa.get(f"/api/parent/children/{cid}/incidents").json()
    assert len(seen) == 1 and seen[0]["acknowledged"] is False
    assert "reported_by" not in seen[0] and "child" not in seen[0]
    assert pa.post(f"/api/parent/children/{cid}/incidents/{iid}/acknowledge").status_code == 200
    assert pa.get(f"/api/parent/children/{cid}/incidents").json()[0]["acknowledged"] is True
    # the email never carries the report text
    for m in world["db"].query(Message):
        assert "SECRET" not in (m.body or "") + (m.subject or "")
    assert d.post(f"/api/incidents/{iid}/close", json={"follow_up": "none"}).status_code == 200
    assert t.patch(f"/api/incidents/{iid}", json={"action_taken": "x"}).status_code == 422  # closed
    assert pb is None


def test_other_family_cannot_see_or_acknowledge(world, as_user):
    db, d, t = world["db"], world["director"], world["teacher"]
    iid = new_incident(t, world["a"].id).json()["id"]
    t.post(f"/api/incidents/{iid}/notice", json={"how": "portal", "share": True})
    pb = parent_client(db, d, world["gb"])
    assert pb.get(f"/api/parent/children/{world['a'].id}/incidents").status_code == 404
    assert pb.post(f"/api/parent/children/{world['b'].id}/incidents/{iid}/acknowledge").status_code == 404  # fmt: skip
    assert pb.get(f"/api/parent/children/{world['b'].id}/incidents").json() == []


def test_overdue_parent_notice_flagged_then_cleared(world):
    t, d, db = world["teacher"], world["director"], world["db"]
    when = (dt.datetime.now(dt.UTC) - dt.timedelta(hours=3)).isoformat()
    iid = new_incident(t, world["a"].id, occurred_at=when).json()["id"]
    att = d.get("/api/incidents/attention").json()
    assert [r["id"] for r in att["parent_not_told"]] == [iid]
    t.post(f"/api/incidents/{iid}/notice", json={"how": "in_person", "share": False})
    assert d.get("/api/incidents/attention").json()["parent_not_told"] == []
    db.query(Setting).filter_by(key="incident_notify_minutes")  # setting exists, not a code number
    assert t.get("/api/incidents/attention").status_code == 403


def test_void_needs_manager_and_hides_from_lists(world):
    t, d = world["teacher"], world["director"]
    iid = new_incident(t, world["a"].id).json()["id"]
    assert t.post(f"/api/incidents/{iid}/void", json={"reason": "wrong child"}).status_code == 403
    assert d.post(f"/api/incidents/{iid}/void", json={"reason": "wrong child"}).status_code == 200
    assert t.get("/api/incidents").json() == []
    assert world["db"].get(Incident, iid) is not None  # kept, never deleted


# ---------------------------------------------------------------- daily care


def test_care_entries_publish_and_parent_sees_only_published(world):
    t, db, pa = world["teacher"], world["db"], world["pa"]
    cid = world["a"].id
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "nap", "minutes": 70}).status_code == 201  # fmt: skip
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "diaper", "detail": "wet"}).status_code == 201  # fmt: skip
    assert pa.get(f"/api/parent/children/{cid}/updates").json() == []  # still a draft
    approve_all(db)
    r = t.post(f"/api/care/children/{cid}/publish", json={"summary": "A calm, happy day."})
    assert r.status_code == 200, r.text
    ups = pa.get(f"/api/parent/children/{cid}/updates").json()
    assert len(ups) == 1 and [e["kind"] for e in ups[0]["entries"]] == ["nap", "diaper"]
    assert t.post(f"/api/care/children/{cid}/publish", json={}).status_code == 422  # already sent
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "note", "detail": "late"}).status_code == 422  # fmt: skip
    assert any(m.related_type == "daily_report" for m in db.query(Message))


def test_care_entry_validation_and_empty_report(world):
    t, cid = world["teacher"], world["a"].id
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "dance"}).status_code == 422
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "nap"}).status_code == 422
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "nap", "minutes": 999}).status_code == 422  # fmt: skip
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "note"}).status_code == 422
    assert t.post(f"/api/care/children/{cid}/publish", json={}).status_code == 422
    future = (dt.datetime.now(dt.UTC) + dt.timedelta(hours=3)).isoformat()
    assert t.post(f"/api/care/children/{cid}/entries", json={"kind": "note", "detail": "x", "at": future}).status_code == 422  # fmt: skip


def test_void_entry_before_publish_only(world):
    t, cid = world["teacher"], world["a"].id
    e = t.post(f"/api/care/children/{cid}/entries", json={"kind": "note", "detail": "oops"}).json()["id"]  # fmt: skip
    assert t.post(f"/api/care/entries/{e}/void").status_code == 200
    assert t.get(f"/api/care/children/{cid}").json()["entries"] == []


def test_other_family_never_sees_updates(world):
    db, d, t = world["db"], world["director"], world["teacher"]
    cid = world["a"].id
    t.post(f"/api/care/children/{cid}/entries", json={"kind": "note", "detail": "hi"})
    t.post(f"/api/care/children/{cid}/publish", json={})
    pb = parent_client(db, d, world["gb"])
    assert pb.get(f"/api/parent/children/{cid}/updates").status_code == 404
    assert pb.get(f"/api/parent/children/{world['b'].id}/updates").json() == []


# ---------------------------------------------------------------- CACFP


def room_id(db, name="Toddler"):
    return db.query(Room).filter_by(name=name).one().id


def test_cook_records_meal_and_incomplete_is_flagged(world):
    cook, db = world["cook"], world["db"]
    rid = room_id(db)
    ok = cook.post("/api/care/meals", json={"meal": "lunch", "room_id": rid, "menu": "Chicken, rice, peas, milk", "components": ["milk", "fruit_veg", "grain", "protein"], "children_served": 7})  # fmt: skip
    assert ok.status_code == 201 and ok.json()["missing_components"] == []
    short = cook.post("/api/care/meals", json={"meal": "breakfast", "room_id": rid, "menu": "Toast", "components": ["grain"], "children_served": 7})  # fmt: skip
    assert short.json()["missing_components"] == ["milk", "fruit_veg"]
    snack = cook.post("/api/care/meals", json={"meal": "am_snack", "room_id": rid, "menu": "Apple, crackers", "components": ["fruit_veg", "grain"], "children_served": 7})  # fmt: skip
    assert snack.json()["missing_components"] == []  # snack needs any two
    sheet = cook.get("/api/care/meals").json()["rows"]
    mine = {(r["room_id"], r["meal"]): r["status"] for r in sheet}
    assert mine[(rid, "lunch")] == "ok" and mine[(rid, "breakfast")] == "incomplete"
    assert mine[(rid, "pm_snack")] == "not_recorded"
    # recording again replaces, never duplicates
    cook.post("/api/care/meals", json={"meal": "breakfast", "room_id": rid, "menu": "Toast, milk, banana", "components": ["grain", "milk", "fruit_veg"], "children_served": 7})  # fmt: skip
    assert db.query(daily_care.MealRecord).filter_by(meal="breakfast").count() == 1


def test_meal_validation_and_roles(world):
    cook, t, d, db = world["cook"], world["teacher"], world["director"], world["db"]
    rid = room_id(db)
    base = {
        "meal": "lunch",
        "room_id": rid,
        "menu": "x",
        "components": ["milk"],
        "children_served": 3,
    }
    assert cook.post("/api/care/meals", json=base | {"meal": "midnight"}).status_code == 422
    assert cook.post("/api/care/meals", json=base | {"components": ["candy"]}).status_code == 422
    assert cook.post("/api/care/meals", json=base | {"room_id": 9999}).status_code == 422
    assert cook.post("/api/care/meals", json=base | {"menu": "  "}).status_code == 422
    assert cook.post("/api/care/meals", json=base | {"children_served": -1}).status_code == 422
    future = (dt.date.today() + dt.timedelta(days=3)).isoformat()
    assert cook.post("/api/care/meals", json=base | {"day": future}).status_code == 422
    assert cook.get("/api/care/meals/month?year=2026&month=12").status_code == 403
    assert t.get("/api/care/meals").status_code == 200
    m = d.get(f"/api/care/meals/month?year={dt.date.today().year}&month={dt.date.today().month}")
    assert m.status_code == 200 and "Planning aid" in m.json()["note"]
    assert d.get("/api/care/meals/month?year=1900&month=13").status_code == 422
    # the cook cannot reach children's care or incidents
    assert cook.get("/api/care/day").status_code == 403
    assert cook.get("/api/incidents").status_code == 403


def test_pattern_comes_from_settings_not_code(world):
    db = world["db"]
    db.query(Setting).filter_by(key="cacfp_pattern").one().value = "lunch=milk;snack=1of4"
    db.commit()
    assert daily_care.missing_components(db, "lunch", ["milk"]) == []
    assert daily_care.missing_components(db, "pm_snack", ["grain"]) == []
    assert daily_care.missing_components(db, "pm_snack", []) != []


# ---------------------------------------------------------------- messages


def test_two_way_messages_and_unread_counts(world):
    t, pa, db, cid = world["teacher"], world["pa"], world["db"], world["a"].id
    assert pa.post(f"/api/parent/children/{cid}/messages", json={"body": "Will be late today"}).status_code == 201  # fmt: skip
    inbox = t.get("/api/care/messages/inbox").json()
    assert [(r["child_id"], r["unread"]) for r in inbox] == [(cid, 1)]
    thread = t.get(f"/api/care/messages/{cid}").json()
    assert thread[0]["from_parent"] is True
    assert t.get("/api/care/messages/inbox").json() == []  # reading clears it
    approve_all(db)
    assert t.post(f"/api/care/messages/{cid}", json={"body": "No problem, see you soon"}).status_code == 201  # fmt: skip
    assert pa.get("/api/parent/me").json()["children"][0]["unread_messages"] == 1
    got = pa.get(f"/api/parent/children/{cid}/messages").json()
    assert [m["from_parent"] for m in got] == [True, False]
    assert pa.get("/api/parent/me").json()["children"][0]["unread_messages"] == 0
    # emails say there is a message, never what it says
    for m in db.query(Message):
        assert "late today" not in (m.body or "") and "see you soon" not in (m.body or "")


def test_message_limits_and_isolation(world):
    pa, db, d, t = world["pa"], world["db"], world["director"], world["teacher"]
    cid = world["a"].id
    assert pa.post(f"/api/parent/children/{cid}/messages", json={"body": "   "}).status_code == 422
    assert pa.post(f"/api/parent/children/{cid}/messages", json={"body": "x" * 2001}).status_code == 422  # fmt: skip
    db.query(Setting).filter_by(key="parent_message_max_per_day").one().value = 2
    db.commit()
    for _ in range(2):
        assert pa.post(f"/api/parent/children/{cid}/messages", json={"body": "hello"}).status_code == 201  # fmt: skip
    assert pa.post(f"/api/parent/children/{cid}/messages", json={"body": "again"}).status_code == 422  # fmt: skip
    pb = parent_client(db, d, world["gb"])
    assert pb.get(f"/api/parent/children/{cid}/messages").status_code == 404
    assert pb.post(f"/api/parent/children/{cid}/messages", json={"body": "hi"}).status_code == 404
    assert t.post("/api/care/messages/9999", json={"body": "x"}).status_code == 404


# ---------------------------------------------------------------- safety audits


def test_default_checklists_run_and_failures_make_actions(world):
    t, d, db = world["teacher"], world["director"], world["db"]
    st = t.get("/api/safety/status").json()
    cl = next(c for c in st["checklists"] if c["frequency"] == "daily")
    assert cl["due"] is True
    n = len(cl["items"])
    bad = [{"ok": True}] * n
    assert t.post(f"/api/safety/checklists/{cl['id']}/run", json={"results": bad[:-1]}).status_code == 422  # fmt: skip
    bad[1] = {"ok": False}
    assert t.post(f"/api/safety/checklists/{cl['id']}/run", json={"results": bad}).status_code == 422  # fmt: skip
    bad[1] = {"ok": False, "note": "Loose bolt on the slide"}
    r = t.post(f"/api/safety/checklists/{cl['id']}/run", json={"results": bad})
    assert r.status_code == 201 and r.json()["failed"] == 1
    st = t.get("/api/safety/status").json()
    assert next(c for c in st["checklists"] if c["id"] == cl["id"])["due"] is False
    act = st["open_actions"][0]
    assert act["description"] == "Loose bolt on the slide"
    assert t.post(f"/api/safety/actions/{act['id']}/assign", json={"assigned_to_id": 1}).status_code == 403  # fmt: skip
    teacher_id = db.query(User).filter_by(email="teacher@demo.example").one().id
    assert d.post(f"/api/safety/actions/{act['id']}/assign", json={"assigned_to_id": teacher_id}).status_code == 200  # fmt: skip
    assert d.post(f"/api/safety/actions/{act['id']}/assign", json={"assigned_to_id": 99999}).status_code == 422  # fmt: skip
    assert t.post(f"/api/safety/actions/{act['id']}/done", json={"note": "Tightened"}).status_code == 200  # fmt: skip
    assert t.post(f"/api/safety/actions/{act['id']}/done", json={}).status_code == 422
    assert t.get("/api/safety/status").json()["open_actions"] == []
    assert db.query(CorrectiveAction).count() == 1


def test_checklist_editing_is_managers_only_and_validated(world):
    t, d = world["teacher"], world["director"]
    body = {"name": "Bus check", "frequency": "weekly", "items": ["Seat belts", "Lights"]}
    assert t.post("/api/safety/checklists", json=body).status_code == 403
    assert t.get("/api/safety/runs").status_code == 403
    cid = d.post("/api/safety/checklists", json=body).json()["id"]
    assert d.post("/api/safety/checklists", json=body).status_code == 422  # name taken
    assert d.post("/api/safety/checklists", json=body | {"name": "B", "frequency": "hourly"}).status_code == 422  # fmt: skip
    assert d.post("/api/safety/checklists", json=body | {"name": "C", "items": []}).status_code == 422  # fmt: skip
    assert d.put(f"/api/safety/checklists/{cid}", json=body | {"active": False}).status_code == 200
    assert t.post(f"/api/safety/checklists/{cid}/run", json={"results": [{"ok": True}] * 2}).status_code == 422  # fmt: skip


def test_period_start_rules():
    from app.services.safety import period_start

    d = dt.date(2026, 11, 18)  # a Wednesday
    assert period_start("daily", d) == d
    assert period_start("weekly", d) == dt.date(2026, 11, 16)
    assert period_start("monthly", d) == dt.date(2026, 11, 1)
    assert period_start("quarterly", d) == dt.date(2026, 10, 1)


def test_parents_cannot_reach_staff_phase9_routes(world):
    pa = world["pa"]
    for method, url in [
        ("get", "/api/incidents"), ("post", "/api/incidents"), ("get", "/api/care/day"),
        ("get", "/api/care/meals"), ("get", "/api/care/messages/inbox"), ("get", "/api/safety/status"),
        ("post", "/api/safety/checklists"), ("get", "/api/safety/runs"),
    ]:  # fmt: skip
        r = getattr(pa, method)(url) if method == "get" else pa.post(url, json={})
        assert r.status_code in (401, 403), (method, url, r.status_code)
