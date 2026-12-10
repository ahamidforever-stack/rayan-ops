"""Worker: every minute, queues follow-ups that are due, then sends due messages.

Still a simple loop (see docs/ASSUMPTIONS.md): follow-ups are state-driven and idempotent,
so a missed or repeated run is harmless. The logic lives in services/, so moving to Celery
later changes only this file.

Run: python -m app.worker
"""

import logging
import time

from .config import get_config
from .db import SessionLocal
from .models import utcnow
from .services import classroom, followups, forecast, notifications, sms, training
from .services.providers import get_provider
from .services.settings_service import get_setting

logging.basicConfig(level=logging.INFO)


LOCK_KEY = 7325001


def single_instance():
    """On PostgreSQL, hold an advisory lock so a second worker never runs at the same time.

    Returns the connection that holds the lock (keep it open), or None on other databases.
    Exits the process when another worker already holds it.
    """
    from .db import engine

    if engine.dialect.name != "postgresql":
        return None
    conn = engine.connect()
    got = conn.exec_driver_sql(f"select pg_try_advisory_lock({LOCK_KEY})").scalar()
    if not got:
        conn.close()
        raise SystemExit("another worker is already running; exiting")
    return conn


def _step(name: str, fn) -> None:
    """Run one job; a failure is logged and never stops the other jobs or the worker."""
    try:
        fn()
    except Exception:
        logging.exception("worker step failed: %s", name)


def main(interval: int = 60) -> None:
    provider = get_provider(get_config())
    lock = single_instance()  # noqa: F841  (kept open for the life of the process)
    last_forecast = 0.0
    while True:
        last_forecast = tick(provider, last_forecast)
        time.sleep(interval)


def tick(provider, last_forecast: float) -> float:
    """One pass. Each job has its own session so one failing job cannot block email sending."""
    from .services import calendar_sync, extras
    from .services import timeclock as tc

    def run(fn):
        def go():
            with SessionLocal() as db:
                fn(db)

        return go

    _step("follow-ups", run(followups.run_followups))
    _step("training alerts", run(training.run_training_alerts))
    _step("classroom tasks", run(lambda db: classroom.run_classroom(db, utcnow())))

    def autopay(db):
        from .config import get_config
        from .services import payments
        from .services.payment_providers import get_payment_provider

        if not get_setting(db, "payments_enabled"):
            return  # nothing to do, and no provider needed, while online payments are off
        payments.run_autopay(db, get_payment_provider(get_config()), utcnow())

    _step("auto-pay", run(autopay))

    def pushes(db):
        from .config import get_config
        from .services import push

        if not (get_setting(db, "push_enabled") or get_setting(db, "staff_push_enabled")):
            return
        cfg = get_config()
        push.run_pending(db, push.get_push_provider(cfg), utcnow(), push.get_native_provider(cfg))

    _step("app notifications", run(pushes))
    with SessionLocal() as db:
        minutes = float(get_setting(db, "forecast_alert_minutes"))
    if time.monotonic() - last_forecast >= minutes * 60:
        last_forecast = time.monotonic()
        _step("staffing alerts", run(lambda db: forecast.run_alerts(db, utcnow())))

        def offers(db):
            now = utcnow()
            extras.auto_waitlist_offers(db, now.astimezone(tc.tz(db)).date(), now)

        _step("waitlist offers", run(offers))

        def cal_sync(db):
            cal = calendar_sync.get_provider(get_config(), db)
            if cal is not None:
                calendar_sync.sync(db, cal, utcnow())

        _step("calendar sync", run(cal_sync))

    def send(db):
        try:
            sms_provider = sms.get_sms_provider(get_config(), db)
        except Exception:  # texting off or not configured: texts stay queued
            sms_provider = None
        sent = notifications.process_queue(db, provider, sms_provider=sms_provider)
        if sent:
            logging.info("sent %s messages", sent)

    _step("send queue", run(send))
    return last_forecast


if __name__ == "__main__":
    main()
