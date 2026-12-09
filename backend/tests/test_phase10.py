"""Phase 10: enrollment agreements and built-in e-signature."""

import datetime as dt

import pytest  # noqa: F401

from app.models import (
    AuditEntry,
    ChildBilling,
    Contract,
    ContractTemplate,
    Message,
    TemplateVersion,
)
from app.services import contracts as cs
from tests.conftest import PASSWORD as STAFF_PW
from tests.test_phase8 import PW, mk_guardian, parent_client
from tests.test_phase8 import world as _world  # noqa: F401

START = (dt.date.today() + dt.timedelta(days=7)).isoformat()


@pytest.fixture()
def world(_world):  # noqa: F811
    db = _world["db"]
    for c in (_world["a"], _world["b"]):
        db.add(ChildBilling(child_id=c.id, effective_from=dt.date(2025, 1, 1), payer="cca", state_weekly_cents=20000, parent_weekly_cents=5000))  # fmt: skip
    db.commit()
    return _world


def approve_template(world) -> int:
    d = world["director"]
    tid = d.get("/api/contracts/templates").json()[0]["id"]
    assert d.post(f"/api/contracts/templates/{tid}/approve").status_code == 200
    return tid


def make(world, child=None, guardians=None, **kw):
    tid = kw.pop("template_id", None) or approve_template(world)
    body = {"child_id": (child or world["a"]).id, "template_id": tid, "guardian_ids": [world["ga"]] if guardians is None else guardians, "start_date": START} | kw  # fmt: skip
    return world["director"].post("/api/contracts", json=body)


def sign_body(**kw):
    return {"typed_name": "Pat A", "agree": True, "consent_electronic": True, "password": PW} | kw


def url(world, cid, tail="", child=None):
    return f"/api/parent/children/{(child or world['a']).id}/contracts/{cid}{tail}"


# ---------------------------------------------------------------- templates


def test_sample_template_exists_unapproved_and_cannot_be_used(world):
    d = world["director"]
    t = d.get("/api/contracts/templates").json()
    assert len(t) == 1 and t[0]["approved"] is False and "SAMPLE" in t[0]["body"]
    r = make(world, template_id=t[0]["id"])
    assert r.status_code == 422 and "not been approved" in r.json()["detail"]


def test_template_rules(world):
    d, office = world["director"], world["office"]
    t = d.get("/api/contracts/templates").json()[0]
    body = {"name": t["name"], "language": "en", "body": t["body"], "active": True}
    assert office.post(f"/api/contracts/templates/{t['id']}/approve").status_code == 403
    assert d.post(f"/api/contracts/templates/{t['id']}/approve").json()["approved"] is True
    bad = d.put(f"/api/contracts/templates/{t['id']}", json=body | {"body": body["body"] + " {{secret_field}}"})  # fmt: skip
    assert bad.status_code == 422 and "secret_field" in bad.json()["detail"]
    changed = d.put(f"/api/contracts/templates/{t['id']}", json=body | {"body": body["body"] + "\n8. New term."})  # fmt: skip
    assert changed.json()["approved"] is False  # new wording needs approval again
    assert d.post("/api/contracts/templates", json=body).status_code == 422  # name taken
    assert d.post("/api/contracts/templates", json=body | {"name": "Short", "body": "tiny"}).status_code == 422  # fmt: skip
    assert world["teacher"].get("/api/contracts/templates").status_code == 403


# ---------------------------------------------------------------- lifecycle


def test_full_signing_lifecycle(world):
    d, office, pa, db = world["director"], world["office"], world["pa"], world["db"]
    for v in db.query(TemplateVersion):
        v.approved_at = dt.datetime.now(dt.UTC)
    db.commit()
    c = make(world).json()
    cid = c["id"]
    assert "Demo Child A" in c["body"] and "$250.00" in c["body"] and "Pat A" in c["body"]
    assert "{{" not in c["body"]
    assert (
        pa.get(f"/api/parent/children/{world['a'].id}/contracts").json() == []
    )  # draft is private
    assert pa.get(url(world, cid)).status_code == 404
    sent = d.post(f"/api/contracts/{cid}/send")
    assert sent.status_code == 200 and sent.json()["email_queued"] is True
    assert d.put(f"/api/contracts/{cid}", json={"title": "x"}).status_code == 422  # frozen
    assert any(m.related_type == "contract" for m in db.query(Message))
    for m in db.query(Message):
        assert "$250" not in (m.body or "")  # the email never carries the terms
    assert [x["my_status"] for x in pa.get(f"/api/parent/children/{world['a'].id}/contracts").json()] == ["pending"]  # fmt: skip
    detail = pa.get(url(world, cid)).json()
    assert detail["body"] == c["body"] and "electronic records" in detail["disclosure"]
    assert pa.post(url(world, cid, "/sign"), json=sign_body(password="wrong")).status_code == 403
    assert pa.post(url(world, cid, "/sign"), json=sign_body(consent_electronic=False)).status_code == 422  # fmt: skip
    assert pa.post(url(world, cid, "/sign"), json=sign_body(agree=False)).status_code == 422
    assert pa.post(url(world, cid, "/sign"), json=sign_body(typed_name="Pa")).status_code == 422
    assert pa.post(url(world, cid, "/sign"), json=sign_body() | {"extra": 1}).status_code == 422
    assert d.post(f"/api/contracts/{cid}/countersign", json={"typed_name": "Dir Ector", "password": STAFF_PW}).status_code == 422  # family first  # fmt: skip
    ok = pa.post(url(world, cid, "/sign"), json=sign_body())
    assert ok.status_code == 200 and ok.json()["status"] == "signed"
    assert pa.post(url(world, cid, "/sign"), json=sign_body()).status_code == 422  # only once
    signer = db.get(Contract, cid).signers[0]
    assert (
        signer.typed_name == "Pat A"
        and signer.ip_address
        and signer.consent_hash == cs.CONSENT_HASH
    )
    assert office.post(f"/api/contracts/{cid}/countersign", json={"typed_name": "Office Person", "password": STAFF_PW}).status_code == 403  # fmt: skip
    assert d.post(f"/api/contracts/{cid}/countersign", json={"typed_name": "Dir Ector", "password": "nope"}).status_code == 403  # fmt: skip
    done = d.post(
        f"/api/contracts/{cid}/countersign", json={"typed_name": "Dir Ector", "password": STAFF_PW}
    )
    assert done.status_code == 200 and done.json()["status"] == "executed"
    assert d.get(f"/api/contracts/{cid}/verify").json()["matches"] is True
    for r in (pa.get(url(world, cid, "/pdf")), d.get(f"/api/contracts/{cid}/pdf")):
        assert r.status_code == 200 and r.content.startswith(b"%PDF") and "no-store" in r.headers["cache-control"]  # fmt: skip
    dump = " ".join(str(a.after) + str(a.before) for a in db.query(AuditEntry))
    assert (
        "Pat A" not in dump and "Dir Ector" not in dump
    )  # names and terms stay out of the audit values
    assert d.post(f"/api/contracts/{cid}/void", json={"reason": "family moved away"}).status_code == 200  # fmt: skip
    assert pa.get(url(world, cid)).json()["status"] == "void"


def test_two_parents_must_both_sign(world):
    db, d, pa = world["db"], world["director"], world["pa"]
    g2 = mk_guardian(d, [world["a"].id], "second.parent@demo.example", name="Sam A")
    pa2 = parent_client(db, d, g2)
    cid = make(world, guardians=[world["ga"], g2]).json()["id"]
    d.post(f"/api/contracts/{cid}/send")
    assert pa.post(url(world, cid, "/sign"), json=sign_body()).json()["status"] == "sent"
    assert d.post(f"/api/contracts/{cid}/countersign", json={"typed_name": "Dir Ector", "password": STAFF_PW}).status_code == 422  # fmt: skip
    assert pa2.post(url(world, cid, "/sign"), json=sign_body(typed_name="Sam A")).json()["status"] == "signed"  # fmt: skip


def test_creation_guards(world):
    d = world["director"]
    tid = approve_template(world)
    assert make(world, guardians=[]).status_code == 422
    assert make(world, guardians=[world["gb"]]).status_code == 422  # not this child's parent
    assert make(world, start_date=None).status_code == 422  # start date used by the wording
    g = mk_guardian(d, [world["a"].id], "noportal@demo.example", name="No Portal")
    assert "portal login" in make(world, guardians=[g]).json()["detail"]
    world["db"].query(ChildBilling).delete()
    world["db"].commit()
    assert "tuition" in make(world).json()["detail"]
    world["db"].add(ChildBilling(child_id=world["a"].id, effective_from=dt.date(2025, 1, 1), payer="private", parent_weekly_cents=30000))  # fmt: skip
    world["db"].commit()
    assert make(world, template_id=tid).status_code == 201
    assert "already has an agreement" in make(world).json()["detail"]
    assert make(world, child=type("X", (), {"id": 9999})()).status_code == 404
    assert world["pa"].post("/api/contracts", json={}).status_code in (401, 403)


def test_text_is_frozen_and_tampering_is_caught(world):
    d, pa, db = world["director"], world["pa"], world["db"]
    cid = make(world).json()["id"]
    assert d.put(f"/api/contracts/{cid}", json={"body": "A shorter edited agreement text for the draft."}).status_code == 200  # fmt: skip
    d.post(f"/api/contracts/{cid}/send")
    assert d.post(f"/api/contracts/{cid}/send").status_code == 422  # not twice
    db.get(Contract, cid).body += " Tuition is now $1."  # someone edits the database directly
    db.commit()
    assert d.get(f"/api/contracts/{cid}/verify").json()["matches"] is False
    r = pa.post(url(world, cid, "/sign"), json=sign_body())
    assert r.status_code == 422 and "no longer matches" in r.json()["detail"]


def test_expiry_decline_void_and_remind(world):
    d, pa, db = world["director"], world["pa"], world["db"]
    cid = make(world).json()["id"]
    d.post(f"/api/contracts/{cid}/send")
    db.get(Contract, cid).expires_at = dt.datetime.now(dt.UTC) - dt.timedelta(days=1)
    db.commit()
    assert pa.get(url(world, cid)).json()["status"] == "expired"
    assert pa.post(url(world, cid, "/sign"), json=sign_body()).status_code == 422
    att = d.get("/api/contracts/attention").json()
    assert [x["id"] for x in att["expired"]] == [cid]
    assert d.post(f"/api/contracts/{cid}/remind").status_code == 200  # restarts the clock
    assert pa.get(url(world, cid)).json()["status"] == "sent"
    assert pa.post(url(world, cid, "/decline"), json={"reason": "x"}).status_code == 422
    assert pa.post(url(world, cid, "/decline"), json={"reason": "We want a different schedule"}).status_code == 200  # fmt: skip
    assert d.get("/api/contracts?status=declined").json()[0]["signers"][0]["decline_reason"]
    assert d.post(f"/api/contracts/{cid}/void", json={"reason": "no"}).status_code == 422
    assert d.post(f"/api/contracts/{cid}/void", json={"reason": "replace it"}).status_code == 200
    assert d.post(f"/api/contracts/{cid}/void", json={"reason": "again"}).status_code == 422
    assert make(world).status_code == 201  # a fresh one can be made after a void


def test_repeated_wrong_passwords_are_throttled(world):
    d, pa = world["director"], world["pa"]
    cid = make(world).json()["id"]
    d.post(f"/api/contracts/{cid}/send")
    codes = [pa.post(url(world, cid, "/sign"), json=sign_body(password="bad")).status_code for _ in range(6)]  # fmt: skip
    assert codes[:5] == [403] * 5 and codes[5] == 429
    assert (
        pa.post(url(world, cid, "/sign"), json=sign_body()).status_code == 429
    )  # even the right one waits


# ---------------------------------------------------------------- isolation and edge cases


def test_other_families_and_non_signers_see_nothing(world):
    db, d = world["db"], world["director"]
    cid = make(world).json()["id"]
    d.post(f"/api/contracts/{cid}/send")
    pb = parent_client(db, d, world["gb"])
    assert pb.get(f"/api/parent/children/{world['a'].id}/contracts").status_code == 404
    assert pb.get(f"/api/parent/children/{world['b'].id}/contracts").json() == []
    assert pb.get(url(world, cid, child=world["b"])).status_code == 404  # right id, wrong child
    assert pb.post(url(world, cid, "/sign", child=world["b"]), json=sign_body()).status_code == 404
    # another guardian of the same child who is not a signer sees nothing either
    g3 = mk_guardian(d, [world["a"].id], "third@demo.example", name="Third Person")
    p3 = parent_client(db, d, g3)
    assert p3.get(f"/api/parent/children/{world['a'].id}/contracts").json() == []
    assert p3.get(url(world, cid)).status_code == 404


def test_staff_roles(world):
    cid = make(world).json()["id"]
    for who in ("teacher", "cook"):
        assert world[who].get("/api/contracts").status_code == 403
        assert world[who].get(f"/api/contracts/{cid}").status_code == 403
        assert world[who].get(f"/api/contracts/{cid}/pdf").status_code == 403
    assert world["office"].get("/api/contracts").status_code == 200  # office may draft and send
    assert world["pa"].get("/api/contracts").status_code in (401, 403)


def test_arabic_pdf_is_refused_politely_but_screen_copy_works(world):
    d = world["director"]
    t = d.get("/api/contracts/templates").json()[0]
    ar = d.post("/api/contracts/templates", json={"name": "Arabic", "language": "ar", "body": "عقد التسجيل للطفل {{child_name}} يبدأ في {{start_date}} ويستمر حسب الاتفاق.", "active": True}).json()  # fmt: skip
    d.post(f"/api/contracts/templates/{ar['id']}/approve")
    cid = make(world, template_id=ar["id"]).json()["id"]
    r = d.get(f"/api/contracts/{cid}/pdf")
    assert r.status_code == 422 and "on-screen" in r.json()["detail"]
    assert t["id"] != ar["id"]


def test_attention_lists_children_without_agreements(world):
    d = world["director"]
    att = d.get("/api/contracts/attention").json()
    names = [c["name"] for c in att["children_without_agreement"]]
    assert "Demo Child A" in names and "Demo Child B" in names
    make(world)
    names = [c["name"] for c in d.get("/api/contracts/attention").json()["children_without_agreement"]]  # fmt: skip
    assert "Demo Child A" not in names and "Demo Child B" in names
    assert db_has_template(world)


def db_has_template(world) -> bool:
    return world["db"].query(ContractTemplate).count() >= 1
