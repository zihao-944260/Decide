from __future__ import annotations

from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError


def error_message(exc: BaseException) -> str:
    return str(getattr(exc, "orig", exc)).lower()


def is_duplicate_key(exc: BaseException) -> bool:
    if isinstance(exc, IntegrityError):
        return True
    message = error_message(exc)
    return "duplicate" in message or "unique" in message


def is_transaction_conflict(exc: BaseException) -> bool:
    if isinstance(exc, (IntegrityError, OperationalError, DBAPIError)):
        message = error_message(exc)
        return any(token in message for token in ("deadlock", "lock wait", "database is locked", "conflict", "serialization"))
