from app.models import AuditEntry


def test_rooms_match_license(as_user):
    data = as_user("teacher@demo.example").get("/api/rooms").json()
    assert [r["capacity"] for r in data["rooms"]] == [16, 24, 18]
    assert data["total_capacity"] == 58 and data["capacity_matches_license"] is True
    ratios = {r["name"]: r["ratio"] for r in data["rooms"]}
    assert ratios == {"Infant": "1:4", "Toddler": "1:7", "Preschool": "1:10"}


def test_capacity_mismatch_is_flagged(as_user):
    c = as_user("director@demo.example")
    c.put("/api/rooms/3", json={"capacity": 20})
    data = c.get("/api/rooms").json()
    assert data["total_capacity"] == 60 and data["capacity_matches_license"] is False


def test_room_update_is_audited(as_user, db):
    c = as_user("director@demo.example")
    c.put("/api/rooms/2", json={"mixed_ratio_children": 5})
    entry = db.query(AuditEntry).filter_by(entity="room", action="update").one()
    assert entry.before["mixed_ratio_children"] == 4 and entry.after["mixed_ratio_children"] == 5
    assert entry.user_id is not None


def test_closed_day_duplicate_rejected(as_user):
    c = as_user("office@demo.example")
    assert c.post("/api/closed-days", json={"date": "2026-12-25"}).status_code == 201
    assert c.post("/api/closed-days", json={"date": "2026-12-25"}).status_code == 409


def test_audit_log_hides_secrets(as_user, db):
    c = as_user("admin@demo.example")
    c.post("/api/users", json={"email": "z@demo.example", "name": "Z", "role": "cook",
                               "password": "Another-Long-Pass-1"})  # fmt: skip
    dump = str([(a.before, a.after) for a in db.query(AuditEntry)])
    assert "Another-Long-Pass-1" not in dump and "password" not in dump
