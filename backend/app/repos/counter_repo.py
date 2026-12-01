from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from ..db.models import Counter
from ..timeutil import now_ms

logger = logging.getLogger(__name__)
RECONCILE_CURSOR_KEY = "reconcile:cursor"


def comment_seq_key(plan_id: str) -> str:
    return f"comment:{plan_id}"


class CounterRepository:
    def __init__(self, session: Session):
        self.session = session

    @property
    def dialect(self) -> str:
        return self.session.get_bind().dialect.name

    def next_seq(self, key: str) -> int:
        timestamp = now_ms()
        if self.dialect == "mysql":
            statement = mysql_insert(Counter).values(id=key, value=1, marker="", updated_at=timestamp)
            statement = statement.on_duplicate_key_update(value=Counter.value + 1, updated_at=timestamp)
        elif self.dialect == "sqlite":
            statement = sqlite_insert(Counter).values(id=key, value=1, marker="", updated_at=timestamp)
            statement = statement.on_conflict_do_update(
                index_elements=[Counter.id], set_={"value": Counter.value + 1, "updated_at": timestamp}
            )
        else:  # pragma: no cover - only MySQL/SQLite are supported
            raise RuntimeError(f"unsupported database dialect: {self.dialect}")
        self.session.execute(statement)
        value = self.session.scalar(select(Counter.value).where(Counter.id == key))
        self.session.commit()
        return int(value or 0)

    def get_marker(self, key: str = RECONCILE_CURSOR_KEY) -> str:
        row = self.session.get(Counter, key)
        return (row.marker or "") if row is not None else ""

    def set_marker(self, marker: str, key: str = RECONCILE_CURSOR_KEY) -> None:
        timestamp = now_ms()
        if self.dialect == "mysql":
            statement = mysql_insert(Counter).values(id=key, value=0, marker=marker, updated_at=timestamp)
            statement = statement.on_duplicate_key_update(marker=marker, updated_at=timestamp)
            self.session.execute(statement)
        elif self.dialect == "sqlite":
            statement = sqlite_insert(Counter).values(id=key, value=0, marker=marker, updated_at=timestamp)
            statement = statement.on_conflict_do_update(
                index_elements=[Counter.id], set_={"marker": marker, "updated_at": timestamp}
            )
            self.session.execute(statement)
        else:  # pragma: no cover
            row = self.session.get(Counter, key)
            if row is None:
                self.session.add(Counter(id=key, value=0, marker=marker, updated_at=timestamp))
            else:
                row.marker = marker
                row.updated_at = timestamp
        self.session.commit()

    def advance_marker(self, marker: str) -> None:
        try:
            self.set_marker(marker)
        except Exception as exc:
            self.session.rollback()
            logger.warning("reconcile cursor write failed; next run may repeat a batch: %s", exc)
