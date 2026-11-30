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
from .services import followups, forecast, notifications, training
from .services.providers import get_provider
from .services.settings_service import get_setting

logging.basicConfig(level=logging.INFO)


def main(interval: int = 60) -> None:
    provider = get_provider(get_config())
    last_forecast = 0.0
    while True:
        with SessionLocal() as db:
            followups.run_followups(db)
            training.run_training_alerts(db)
            minutes = float(get_setting(db, "forecast_alert_minutes"))
            if time.monotonic() - last_forecast >= minutes * 60:
                forecast.run_alerts(db, utcnow())
                last_forecast = time.monotonic()
            sent = notifications.process_queue(db, provider)
            if sent:
                logging.info("sent %s messages", sent)
        time.sleep(interval)


if __name__ == "__main__":
    main()
