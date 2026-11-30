"""Phase 0 worker: sends due messages every minute.

Celery arrives in Phase 1 when scheduled follow-ups multiply; the queue logic lives in
services/notifications.py so the switch changes only this file.

Run: python -m app.worker
"""

import logging
import time

from .config import get_config
from .db import SessionLocal
from .services import notifications
from .services.providers import get_provider

logging.basicConfig(level=logging.INFO)


def main(interval: int = 60) -> None:
    provider = get_provider(get_config())
    while True:
        with SessionLocal() as db:
            sent = notifications.process_queue(db, provider)
            if sent:
                logging.info("sent %s messages", sent)
        time.sleep(interval)


if __name__ == "__main__":
    main()
