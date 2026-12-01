from __future__ import annotations

import logging

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..db.models import Participation

logger = logging.getLogger(__name__)


def participation_id(open_id: str, plan_id: str) -> str:
    return f"{open_id}#{plan_id}"


class ParticipationRepository:
    def __init__(self, session: Session):
        self.session = session

    def _upsert_once(self, open_id: str, plan_id: str, kind: str, now: int) -> None:
        identifier = participation_id(open_id, plan_id)
        existing = self.session.scalar(
            select(Participation).where(Participation.id == identifier).with_for_update()
        )
        if existing is None:
            self.session.add(Participation(id=identifier, open_id=open_id, plan_id=plan_id, last_action_at=now, types=[kind]))
        else:
            previous = list(existing.types or [])
            existing.last_action_at = now
            existing.types = previous if kind in previous else [*previous, kind]
        self.session.commit()

    def upsert(self, open_id: str, plan_id: str, kind: str, now: int) -> None:
        for attempt in range(2):
            try:
                self._upsert_once(open_id, plan_id, kind, now)
                return
            except IntegrityError:
                self.session.rollback()
                if attempt == 1:
                    raise
            except Exception:
                self.session.rollback()
                raise
        # A concurrent insert can win after the lock point; update by the unique
        # business key on the final attempt without overwriting participation types.
        existing = self.session.scalar(
            select(Participation).where(Participation.open_id == open_id, Participation.plan_id == plan_id).with_for_update()
        )
        if existing is not None:
            previous = list(existing.types or [])
            existing.last_action_at = now
            existing.types = previous if kind in previous else [*previous, kind]
            self.session.commit()

    @staticmethod
    def safe_upsert(session_factory, open_id: str, plan_id: str, kind: str, now: int) -> None:
        """Best-effort write isolated from the already-committed main operation."""
        try:
            with session_factory() as session:
                ParticipationRepository(session).upsert(open_id, plan_id, kind, now)
        except Exception as exc:
            logger.warning("participations redundant write failed: plan=%s kind=%s error=%s", plan_id, kind, exc)

    def list_by_user(self, open_id: str, cursor, limit: int) -> list[Participation]:
        query = select(Participation).where(Participation.open_id == open_id)
        if cursor is not None:
            query = query.where(
                or_(
                    Participation.last_action_at < cursor.sort,
                    and_(Participation.last_action_at == cursor.sort, Participation.id < cursor.id),
                )
            )
        return list(
            self.session.scalars(
                query.order_by(Participation.last_action_at.desc(), Participation.id.desc()).limit(limit)
            ).all()
        )

    def count_by_user(self, open_id: str) -> int:
        return int(
            self.session.scalar(
                select(func.count()).select_from(Participation).where(Participation.open_id == open_id)
            )
            or 0
        )
