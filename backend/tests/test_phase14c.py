# ruff: noqa: F811
"""Phase 14c: teacher phone app, messages waiting for a reply. Fake data only."""

import datetime as dt

from app.models import ParentMessage
from tests.test_phase8 import world  # noqa: F401
from tests.test_phase12 import say


def test_waiting_lists_unanswered_threads_longest_first_without_text(world):
    t, pa, a = world["teacher"], world["pa"], world["a"]
    assert t.get("/api/care/messages/waiting").json() == []
    say(pa, a.id, "Is he eating well?", parent=True)
    r = t.get("/api/care/messages/waiting")
    row = r.json()[0]
    assert row["child"] == "Demo Child A" and row["unread"] == 1 and row["late"] is False
    assert "eating" not in r.text  # no message words in the list
    # opening it marks it read, but it still waits for a reply
    t.get(f"/api/care/messages/{a.id}")
    row = t.get("/api/care/messages/waiting").json()[0]
    assert row["unread"] == 0 and row["child_id"] == a.id
    say(t, a.id, "Yes, a full lunch.")
    assert t.get("/api/care/messages/waiting").json() == []


def test_old_unanswered_message_is_late_and_listed_first(world):
    t, pa, a, db = (world[k] for k in ("teacher", "pa", "a", "db"))
    say(pa, a.id, "Question one", parent=True)
    m = db.query(ParentMessage).order_by(ParentMessage.id.desc()).first()
    m.created_at = m.created_at - dt.timedelta(hours=30)
    db.commit()
    rows = t.get("/api/care/messages/waiting").json()
    assert rows[0]["late"] is True and 29 < rows[0]["waiting_hours"] < 31


def test_waiting_list_is_for_floor_staff_only(world):
    assert world["pa"].get("/api/care/messages/waiting").status_code == 403
    assert world["cook"].get("/api/care/messages/waiting").status_code == 403
