import datetime as dt
from typing import Any

from sqlalchemy.orm import Session

from ..models import AuditEntry, User


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if "password" not in k and "totp" not in k}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    return value


def log(
    db: Session,
    user: User | None,
    action: str,
    entity: str,
    entity_id: Any,
    before: Any = None,
    after: Any = None,
) -> None:
    db.add(
        AuditEntry(
            user_id=user.id if user else None,
            action=action,
            entity=entity,
            entity_id=str(entity_id),
            before=_clean(before),
            after=_clean(after),
        )
    )
