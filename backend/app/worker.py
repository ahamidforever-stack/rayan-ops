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
from .services import followups, notifications, training
from .services.providers import get_provider

logging.basicConfig(level=logging.INFO)


def main(interval: int = 60) -> None:
    provider = get_provider(get_config())
    while True:
        with SessionLocal() as db:
            followups.run_followups(db)
            training.run_training_alerts(db)
            sent = notifications.process_queue(db, provider)
            if sent:
                logging.info("sent %s messages", sent)
        time.sleep(interval)


if __name__ == "__main__":
    main()
