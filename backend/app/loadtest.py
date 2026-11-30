"""Load test: 25 staff, 100 leads, the demo center's children, several people using the app at once.

Run:  python -m app.loadtest [--users 8] [--seconds 20] [--check]
Builds a throw-away database from FAKE data, starts the API, signs in as the director, times the
busiest screens under concurrent use, and times one schedule solve. --check exits 1 if a budget
is missed. Never touches your real database (it makes its own SQLite file unless --database-url).
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import httpx
import pyotp

PASSWORD = "Load-Test-Password-2026"
READS = [
    "/api/dashboard", "/api/forecast", "/api/leads", "/api/leads/board", "/api/children", "/api/staff",
    "/api/reports/run/leads", "/api/reports/run/forecast", "/api/timeclock/hours", "/api/schedules",
]  # fmt: skip
SOURCES = ["website", "phone", "google_business_profile", "referral", "walk_in", "care_com", "daycare_com", "winnie", "facebook", "other"]  # fmt: skip
STATUSES = ["new", "tour_scheduled", "toured", "interested", "pending_paperwork", "waiting_for_cca", "waitlist", "not_enrolled", "new", "toured"]  # fmt: skip
PROGRAMS = ["infant", "transition", "toddler", "preschool"]


def build_database(url: str, today: dt.date) -> tuple[str, str]:
    os.environ["DATABASE_URL"] = url
    from sqlalchemy.orm import sessionmaker

    from .db import Base, make_engine
    from .models import Lead, StaffProfile, User
    from .security import hash_password
    from .seed import seed
    from .seed_demo import seed_demo_center

    engine = make_engine(url)
    Base.metadata.create_all(engine)
    secret = pyotp.random_base32()
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        seed(db)
        seed_demo_center(db, today)
        # grow the team to 25 active staff (fake names, no real people)
        titles = ["assistant_teacher"] * 9 + ["floater"] * 2 + ["substitute"] * 2
        have = db.query(User).filter(User.active.is_(True)).count()
        for i in range(max(0, 25 - have)):
            title = titles[i % len(titles)]
            u = User(email=f"loadstaff{i}@demo.example", name=f"Load Staff {i}", role="substitute" if title == "substitute" else "teacher", password_hash=hash_password(PASSWORD))  # fmt: skip
            db.add(u)
            db.flush()
            db.add(StaffProfile(user_id=u.id, job_title=title, employment_type="full_time", start_date=dt.date(2025, 9, 1), hourly_rate_cents=1700))  # fmt: skip
        rnd = random.Random(7)
        for i in range(100):
            db.add(Lead(
                parent_name=f"Load Parent {i}", email=f"loadparent{i}@demo.example", phone=f"319555{i:04d}",
                child_name=f"Load Child {i}", source=rnd.choice(SOURCES), status=rnd.choice(STATUSES),
                program=rnd.choice(PROGRAMS), start_date_wanted=today + dt.timedelta(days=rnd.randint(7, 90)),
                schedule_days=["mon", "tue", "wed", "thu", "fri"],
            ))  # fmt: skip
        director = db.query(User).filter_by(role="director").first()
        assert director is not None
        director.password_hash = hash_password(PASSWORD)
        director.totp_secret, director.totp_enabled = secret, True
        db.commit()
        return director.email, secret


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, int(p * len(s)))]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.loadtest")
    ap.add_argument("--users", type=int, default=8)
    ap.add_argument("--seconds", type=int, default=20)
    ap.add_argument("--database-url", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--read-p95-budget", type=float, default=2.0, help="seconds")
    ap.add_argument("--solve-budget", type=float, default=60.0, help="seconds")
    a = ap.parse_args(argv)

    tmp = Path(tempfile.mkdtemp(prefix="rayan-load-"))
    url = a.database_url or f"sqlite:///{tmp / 'load.db'}"
    today = dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    email, secret = build_database(url, today)
    port = 8765
    env = {**os.environ, "DATABASE_URL": url, "ENV": "test", "EMAIL_PROVIDER": "memory", "SECRET_KEY": "load-test-only-" + "x" * 20, "UPLOAD_DIR": str(tmp / "up")}  # fmt: skip
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port), "--log-level", "warning"], env=env, cwd=Path(__file__).resolve().parent.parent)  # fmt: skip
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(60):
            try:
                if httpx.get(base + "/healthz", timeout=1).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.5)

        def client() -> httpx.Client:
            c = httpx.Client(base_url=base, timeout=120)
            r = c.post(
                "/api/auth/login",
                json={"email": email, "password": PASSWORD, "totp_code": pyotp.TOTP(secret).now()},
            )
            r.raise_for_status()
            c.headers["x-csrf-token"] = c.cookies.get("csrf_token") or ""
            return c

        # the director builds next week's schedule while everyone else keeps working
        main_client = client()
        sched = main_client.post(
            "/api/schedules", json={"week_start": str(monday + dt.timedelta(days=7))}
        ).json()
        solve_box: dict = {}

        def solve_it() -> None:
            t0 = time.perf_counter()
            solve_box["response"] = main_client.post(f"/api/schedules/{sched['id']}/solve")
            solve_box["seconds"] = time.perf_counter() - t0

        timings: dict[str, list[float]] = {p: [] for p in READS}
        errors: list[str] = []
        stop = time.time() + a.seconds

        def user_loop(seed: int) -> None:
            c, rnd = client(), random.Random(seed)
            while time.time() < stop:
                path = rnd.choice(READS)
                t = time.perf_counter()
                r = c.get(path)
                dt_s = time.perf_counter() - t
                if r.status_code != 200:
                    errors.append(f"{path} -> {r.status_code}")
                else:
                    timings[path].append(dt_s)
                time.sleep(rnd.uniform(0.05, 0.3))

        threads = [threading.Thread(target=user_loop, args=(i,)) for i in range(a.users)]
        threads.append(threading.Thread(target=solve_it))
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        print(
            f"\nData: 25 staff, 100 leads, demo children. {a.users} people at once for {a.seconds}s, plus one schedule solve running at the same time.\n"
        )
        print(f"{'screen':34}{'calls':>7}{'median':>9}{'p95':>8}{'max':>8}")
        worst = 0.0
        total = 0
        for path, vals in timings.items():
            if not vals:
                continue
            total += len(vals)
            p95 = pct(vals, 0.95)
            worst = max(worst, p95)
            print(
                f"{path:34}{len(vals):>7}{statistics.median(vals):>8.2f}s{p95:>7.2f}s{max(vals):>7.2f}s"
            )
        solved = solve_box["response"]
        solved.raise_for_status()
        solve_s = solve_box["seconds"]
        print(
            f"\nSchedule solve (25 staff, while the others worked): {solve_s:.1f}s, status {solved.json().get('solver_status', '?')}"
        )
        print(f"Requests: {total}, errors: {len(errors)}")
        for e in sorted(set(errors))[:5]:
            print("  error:", e)
        failed = bool(errors) or worst > a.read_p95_budget or solve_s > a.solve_budget
        if a.check and failed:
            print(f"\nBUDGET MISSED (read p95 {worst:.2f}s > {a.read_p95_budget}s, or solve {solve_s:.1f}s > {a.solve_budget}s, or errors)")  # fmt: skip
            return 1
        print("\nWithin budget." if not failed else "\nOver budget (not checked).")
        return 0
    finally:
        server.terminate()
        server.wait(10)


if __name__ == "__main__":
    raise SystemExit(main())
