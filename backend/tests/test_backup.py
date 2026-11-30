"""Backups: create, verify, tamper detection, encrypted restore into a fresh database, retention."""

import datetime as dt
import json
import sqlite3

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import backup
from app.db import Base
from app.models import Child, Lead, User
from app.seed import seed
from app.seed_demo import seed_demo_center


@pytest.fixture()
def live(tmp_path):
    url = f"sqlite:///{tmp_path / 'live.db'}"
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        seed(db)
        seed_demo_center(db, dt.date(2026, 12, 7))
        db.add(Lead(parent_name="Demo Parent", email="p@demo.example", source="website"))
        db.commit()
    engine.dispose()
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "abc.pdf").write_bytes(b"%PDF-1.4 fake certificate")
    return url, uploads, tmp_path


def counts(url):
    engine = create_engine(url)
    with sessionmaker(bind=engine)() as db:
        out = (db.query(User).count(), db.query(Child).count(), db.query(Lead).count())
    engine.dispose()
    return out


def test_backup_then_restore_into_a_new_place_gives_the_same_data(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "backups", url, uploads, passphrase="")
    assert backup.verify(folder, "")["database"] == "sqlite"
    target = f"sqlite:///{tmp / 'restored' / 'new.db'}"
    result = backup.restore(folder, target, tmp / "restored-uploads", passphrase="")
    assert result["rows"] > 100 and result["migration"] == backup.migration_version(url)
    assert counts(target) == counts(url)
    assert (tmp / "restored-uploads" / "abc.pdf").read_bytes() == b"%PDF-1.4 fake certificate"


def test_changes_after_the_backup_are_not_in_the_restore(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="")
    engine = create_engine(url)
    with sessionmaker(bind=engine)() as db:
        db.add(Lead(parent_name="Added later", email="later@demo.example", source="website"))
        db.commit()
    engine.dispose()
    target = f"sqlite:///{tmp / 'r.db'}"
    backup.restore(folder, target, tmp / "ru", passphrase="")
    assert counts(target)[2] == counts(url)[2] - 1


def test_encrypted_backup_needs_the_passphrase_and_restores(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="a long passphrase for tests")
    assert not (folder / "database.sqlite").exists()  # only the encrypted copy is on disk
    assert b"Demo Parent" not in (folder / "database.sqlite.enc").read_bytes()
    with pytest.raises(backup.BackupError, match="encrypted"):
        backup.verify(folder, "")
    with pytest.raises(backup.BackupError, match="wrong passphrase"):
        backup.verify(folder, "not the passphrase")
    target = f"sqlite:///{tmp / 'enc.db'}"
    backup.restore(folder, target, tmp / "eu", passphrase="a long passphrase for tests")
    assert counts(target) == counts(url)


def test_a_changed_or_missing_file_is_caught(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="")
    (folder / "uploads.tar.gz").write_bytes(b"tampered")
    with pytest.raises(backup.BackupError, match="checksum"):
        backup.verify(folder, "")
    (folder / "uploads.tar.gz").unlink()
    with pytest.raises(backup.BackupError, match="missing"):
        backup.verify(folder, "")
    (folder / "manifest.json").unlink()
    with pytest.raises(backup.BackupError, match="not a complete backup"):
        backup.verify(folder, "")


def test_restore_refuses_the_live_database_without_the_overwrite_flag(live, monkeypatch):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="")
    monkeypatch.setattr(backup.get_config(), "database_url", url)
    with pytest.raises(backup.BackupError, match="live database"):
        backup.restore(folder, url, uploads, passphrase="")


def test_a_row_count_mismatch_is_reported(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="")
    m = json.loads((folder / "manifest.json").read_text())
    m["rows"]["users"] += 5  # pretend the backup recorded more users than the copy holds
    (folder / "manifest.json").write_text(json.dumps(m))
    with pytest.raises(backup.BackupError, match="does not match"):
        backup.restore(folder, f"sqlite:///{tmp / 'x.db'}", tmp / "xu", passphrase="")


def test_a_corrupt_database_copy_fails_verification(live):
    url, uploads, tmp = live
    folder = backup.create(tmp / "b", url, uploads, passphrase="")
    db_file = folder / "database.sqlite"
    con = sqlite3.connect(db_file)
    con.close()
    raw = bytearray(db_file.read_bytes())
    raw[4096:4196] = b"\x00" * 100
    db_file.write_bytes(bytes(raw))
    m = json.loads((folder / "manifest.json").read_text())
    m["files"]["database.sqlite"] = backup._sha(
        db_file
    )  # checksum made to match, content is damaged
    (folder / "manifest.json").write_text(json.dumps(m))
    with pytest.raises((backup.BackupError, sqlite3.DatabaseError)):
        backup.verify(folder, "")


def test_prune_keeps_recent_and_the_first_of_each_month_and_never_the_last_copy(tmp_path):
    now = dt.datetime(2026, 12, 7, 3, 0, tzinfo=dt.UTC)
    days = [now - dt.timedelta(days=d) for d in (0, 1, 5, 29, 31, 45, 70, 400)]
    for when in days:
        (tmp_path / f"{backup.PREFIX}{when:%Y%m%d-%H%M%S}").mkdir()
    removed = backup.prune(tmp_path, keep_days=30, keep_months=3, now=now)
    kept = {p.name for p in tmp_path.iterdir()}
    assert all(f"{backup.PREFIX}{d:%Y%m%d-%H%M%S}" in kept for d in days[:4])  # last 30 days
    assert (
        len(removed) >= 1 and f"{backup.PREFIX}{days[-1]:%Y%m%d-%H%M%S}" in removed
    )  # 400 days old
    only = tmp_path / "only"
    only.mkdir()
    (only / f"{backup.PREFIX}20200101-000000").mkdir()
    with pytest.raises(backup.BackupError, match="every backup"):
        backup.prune(only, keep_days=1, keep_months=0, now=now)


def test_command_line_create_and_verify(live, capsys, monkeypatch):
    url, uploads, tmp = live
    monkeypatch.setattr(backup.get_config(), "database_url", url)
    monkeypatch.setattr(backup.get_config(), "upload_dir", str(uploads))
    monkeypatch.delenv("BACKUP_PASSPHRASE", raising=False)
    assert backup.main(["create", str(tmp / "cli")]) == 0
    folder = next((tmp / "cli").iterdir())
    assert backup.main(["verify", str(folder)]) == 0
    assert "ok:" in capsys.readouterr().out
    (folder / "uploads.tar.gz").write_bytes(b"x")
    assert backup.main(["verify", str(folder)]) == 1
