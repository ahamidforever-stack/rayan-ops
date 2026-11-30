"""Backups and restore.  Run:  python -m app.backup create|verify|restore|prune ...

A backup is a folder holding the database copy, the uploaded certificates, and manifest.json
(checksums, row counts, migration version). PostgreSQL uses pg_dump/pg_restore; SQLite uses the
built-in online backup. Set BACKUP_PASSPHRASE to encrypt the files (recommended: they hold
children's and staff records). Keep copies somewhere other than the server (see docs/RUNBOOK.md).
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlparse

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from sqlalchemy import create_engine, text

from . import models  # noqa: F401  (registers every table so row counts cover them all)
from .config import get_config
from .db import Base

PREFIX = "rayan-backup-"


class BackupError(Exception):
    pass


# ---------------------------------------------------------------- helpers
def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _fernet(passphrase: str, salt: bytes) -> Fernet:
    key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def _encrypt(path: Path, passphrase: str) -> Path:
    salt = os.urandom(16)
    out = path.with_name(path.name + ".enc")
    out.write_bytes(salt + _fernet(passphrase, salt).encrypt(path.read_bytes()))
    path.unlink()
    return out


def _decrypt(path: Path, passphrase: str, dest: Path) -> Path:
    raw = path.read_bytes()
    try:
        dest.write_bytes(_fernet(passphrase, raw[:16]).decrypt(raw[16:]))
    except InvalidToken as exc:
        raise BackupError("wrong passphrase, or the backup file is damaged") from exc
    return dest


def _is_sqlite(url: str) -> bool:
    return url.startswith("sqlite")


def _sqlite_path(url: str) -> Path:
    path = url.split("///", 1)[1] if "///" in url else ""
    if not path or path == ":memory:":
        raise BackupError("an in-memory SQLite database cannot be backed up")
    return Path(path)


def _pg_args(url: str) -> tuple[list[str], dict[str, str]]:
    u = urlparse(url.replace("postgresql+psycopg", "postgresql"))
    args = [
        "-h",
        u.hostname or "localhost",
        "-p",
        str(u.port or 5432),
        "-U",
        unquote(u.username or ""),
    ]
    env = {**os.environ, "PGPASSWORD": unquote(u.password or "")}
    return args, env


def _db_name(url: str) -> str:
    return urlparse(url.replace("postgresql+psycopg", "postgresql")).path.lstrip("/")


def row_counts(url: str) -> dict[str, int]:
    engine = create_engine(url)
    counts = {}
    with engine.connect() as conn:
        for table in sorted(Base.metadata.tables):
            try:
                counts[table] = conn.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar_one()
            except Exception:  # table not present in an older database
                conn.rollback()
    engine.dispose()
    if not counts:
        raise BackupError("no application tables were found in the database")
    return counts


def migration_version(url: str) -> str | None:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            return conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar_one_or_none()
    except Exception:
        return None
    finally:
        engine.dispose()


# ---------------------------------------------------------------- create
def create(dest: Path, database_url: str | None = None, upload_dir: Path | None = None, passphrase: str | None = None, now: dt.datetime | None = None) -> Path:  # fmt: skip
    cfg = get_config()
    database_url = database_url or cfg.database_url
    upload_dir = Path(upload_dir or cfg.upload_dir)
    passphrase = passphrase if passphrase is not None else os.environ.get("BACKUP_PASSPHRASE", "")
    now = now or dt.datetime.now(dt.UTC)
    folder = dest / f"{PREFIX}{now:%Y%m%d-%H%M%S}"
    folder.mkdir(parents=True, exist_ok=False)
    files: list[Path] = []

    if _is_sqlite(database_url):
        db_file = folder / "database.sqlite"
        src, out = sqlite3.connect(_sqlite_path(database_url)), sqlite3.connect(db_file)
        with out:
            src.backup(out)
        src.close()
        out.close()
        kind = "sqlite"
    else:
        db_file = folder / "database.dump"
        args, env = _pg_args(database_url)
        r = subprocess.run(["pg_dump", *args, "--format=custom", "--no-owner", "-f", str(db_file), _db_name(database_url)], env=env, capture_output=True, text=True)  # fmt: skip
        if r.returncode:
            shutil.rmtree(folder, ignore_errors=True)
            raise BackupError(f"pg_dump failed: {r.stderr.strip()[:300]}")
        kind = "postgres"
    files.append(db_file)

    up = folder / "uploads.tar.gz"
    with tarfile.open(up, "w:gz") as tar:
        if upload_dir.exists():
            for p in sorted(upload_dir.iterdir()):
                if p.is_file():
                    tar.add(p, arcname=p.name)
    files.append(up)

    manifest: dict = {
        "created_at": now.isoformat(), "database": kind, "migration": migration_version(database_url),
        "rows": row_counts(database_url), "encrypted": bool(passphrase), "files": {},
    }  # fmt: skip
    if passphrase:
        files = [_encrypt(f, passphrase) for f in files]
    manifest["files"] = {f.name: _sha(f) for f in files}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return folder


# ---------------------------------------------------------------- verify
def _load(folder: Path) -> dict:
    mf = folder / "manifest.json"
    if not mf.exists():
        raise BackupError("manifest.json is missing: this is not a complete backup")
    return json.loads(mf.read_text())


def verify(folder: Path, passphrase: str | None = None) -> dict:
    """Checks that every file is present and unchanged, and that the database file opens."""
    passphrase = passphrase if passphrase is not None else os.environ.get("BACKUP_PASSPHRASE", "")
    m = _load(folder)
    for name, digest in m["files"].items():
        f = folder / name
        if not f.exists():
            raise BackupError(f"{name} is missing")
        if _sha(f) != digest:
            raise BackupError(f"{name} has changed since it was made (checksum mismatch)")
    with tempfile.TemporaryDirectory() as tmp:
        db_file = _plain(folder, m, passphrase, tmp)
        if m["database"] == "sqlite":
            con = sqlite3.connect(db_file)
            ok = con.execute("PRAGMA integrity_check").fetchone()[0]
            con.close()
            if ok != "ok":
                raise BackupError(f"database copy is damaged: {ok}")
        else:
            r = subprocess.run(
                ["pg_restore", "--list", str(db_file)], capture_output=True, text=True
            )
            if r.returncode:
                raise BackupError(f"database dump cannot be read: {r.stderr.strip()[:200]}")
    return m


def _plain(folder: Path, m: dict, passphrase: str, tmp: str) -> Path:
    name = "database.sqlite" if m["database"] == "sqlite" else "database.dump"
    if m["encrypted"]:
        if not passphrase:
            raise BackupError("this backup is encrypted: set BACKUP_PASSPHRASE")
        return _decrypt(folder / (name + ".enc"), passphrase, Path(tmp) / name)
    return folder / name


# ---------------------------------------------------------------- restore
def restore(folder: Path, target_url: str, upload_dir: Path, passphrase: str | None = None, overwrite: bool = False) -> dict:  # fmt: skip
    """Restore into target_url and upload_dir, then compare row counts with the manifest."""
    passphrase = passphrase if passphrase is not None else os.environ.get("BACKUP_PASSPHRASE", "")
    m = verify(folder, passphrase)
    if m["database"] == "sqlite" and not _is_sqlite(target_url):
        raise BackupError("this is a SQLite backup; the target must be SQLite")
    if m["database"] == "postgres" and _is_sqlite(target_url):
        raise BackupError("this is a PostgreSQL backup; the target must be PostgreSQL")
    live = get_config().database_url
    if target_url == live and not overwrite:
        raise BackupError("the target is the live database: restore somewhere else first, or pass --yes-overwrite")  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        db_file = _plain(folder, m, passphrase, tmp)
        if m["database"] == "sqlite":
            target = _sqlite_path(target_url)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(db_file, target)
        else:
            args, env = _pg_args(target_url)
            r = subprocess.run(["pg_restore", *args, "--clean", "--if-exists", "--no-owner", "-d", _db_name(target_url), str(db_file)], env=env, capture_output=True, text=True)  # fmt: skip
            if r.returncode and "error" in r.stderr.lower():
                raise BackupError(f"pg_restore failed: {r.stderr.strip()[:300]}")
        up_name = "uploads.tar.gz"
        up = _decrypt(folder / (up_name + ".enc"), passphrase, Path(tmp) / up_name) if m["encrypted"] else folder / up_name  # fmt: skip
        upload_dir.mkdir(parents=True, exist_ok=True)
        with tarfile.open(up) as tar:
            for member in tar.getmembers():
                if member.isfile() and "/" not in member.name and ".." not in member.name:
                    tar.extract(member, upload_dir, filter="data")
    got = row_counts(target_url)
    diff = {t: (n, got.get(t)) for t, n in m["rows"].items() if got.get(t) != n}
    if diff:
        raise BackupError(f"restored data does not match the backup: {diff}")
    return {
        "restored_tables": len(got),
        "rows": sum(got.values()),
        "migration": migration_version(target_url),
    }


# ---------------------------------------------------------------- prune
def list_backups(dest: Path) -> list[tuple[dt.datetime, Path]]:
    out = []
    for p in dest.glob(PREFIX + "*"):
        try:
            out.append(
                (
                    dt.datetime.strptime(p.name[len(PREFIX) :], "%Y%m%d-%H%M%S").replace(
                        tzinfo=dt.UTC
                    ),
                    p,
                )
            )
        except ValueError:
            continue
    return sorted(out)


def prune(
    dest: Path, keep_days: int, keep_months: int, now: dt.datetime | None = None
) -> list[str]:
    """Keep every backup from the last keep_days, plus the first of each of the last keep_months."""
    now = now or dt.datetime.now(dt.UTC)
    found = list_backups(dest)
    first_of_month: dict[tuple[int, int], Path] = {}
    for when, p in found:
        first_of_month.setdefault((when.year, when.month), p)
    removed = []
    for when, p in found:
        age_days = (now - when).days
        months_old = (now.year - when.year) * 12 + now.month - when.month
        if age_days <= keep_days:
            continue
        if first_of_month.get((when.year, when.month)) == p and months_old <= keep_months:
            continue
        shutil.rmtree(p)
        removed.append(p.name)
    if found and len(removed) == len(found):  # never delete the last copy
        raise BackupError("refusing to remove every backup")
    return removed


# ---------------------------------------------------------------- command line
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.backup")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("dest", type=Path)  # noqa: E702
    v = sub.add_parser("verify")
    v.add_argument("folder", type=Path)  # noqa: E702
    r = sub.add_parser("restore")
    r.add_argument("folder", type=Path)  # noqa: E702
    r.add_argument("--target-url", required=True)
    r.add_argument("--upload-dir", type=Path, required=True)  # noqa: E702
    r.add_argument("--yes-overwrite", action="store_true")
    p = sub.add_parser("prune")
    p.add_argument("dest", type=Path)  # noqa: E702
    a = ap.parse_args(argv)
    try:
        if a.cmd == "create":
            folder = create(a.dest)
            m = verify(folder)
            print(
                f"backup written to {folder} ({sum(m['rows'].values())} rows, migration {m['migration']})"
            )
        elif a.cmd == "verify":
            m = verify(a.folder)
            print(
                f"ok: made {m['created_at']}, {sum(m['rows'].values())} rows, migration {m['migration']}"
            )
        elif a.cmd == "restore":
            print(restore(a.folder, a.target_url, a.upload_dir, overwrite=a.yes_overwrite))
        elif a.cmd == "prune":
            from .db import SessionLocal
            from .services.settings_service import get_setting

            with SessionLocal() as db:
                days, months = int(get_setting(db, "backup_keep_days")), int(get_setting(db, "backup_keep_months"))  # fmt: skip
            print("removed:", prune(a.dest, days, months) or "nothing")
    except BackupError as exc:
        print(f"BACKUP PROBLEM: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
