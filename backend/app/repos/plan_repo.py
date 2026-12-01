from __future__ import annotations

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from ..constants import LISTABLE_PLAN_STATUSES, PlanStatus
from ..db.models import OptionVote, Plan


class PlanRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, plan_id: str) -> Plan | None:
        return self.session.get(Plan, plan_id)

    def get_rows_by_ids(self, plan_ids: list[str]) -> list[Plan]:
        if not plan_ids:
            return []
        return list(self.session.scalars(select(Plan).where(Plan.id.in_(plan_ids))).all())

    @staticmethod
    def _cursor_filter(cursor, *, field, direction: str):
        if cursor is None:
            return None
        column = getattr(Plan, field)
        if direction == "desc":
            return or_(column < cursor.sort, and_(column == cursor.sort, Plan.id < cursor.id))
        return or_(column > cursor.sort, and_(column == cursor.sort, Plan.id > cursor.id))

    def list_public(self, cursor, limit: int) -> list[Plan]:
        query = select(Plan).where(Plan.status.in_(LISTABLE_PLAN_STATUSES))
        clause = self._cursor_filter(cursor, field="created_at", direction="desc")
        if clause is not None:
            query = query.where(clause)
        return list(self.session.scalars(query.order_by(Plan.created_at.desc(), Plan.id.desc()).limit(limit)).all())

    def list_by_author(self, open_id: str, statuses: tuple[int, ...], cursor, limit: int, deadline_filter=None) -> list[Plan]:
        query = select(Plan).where(Plan.open_id == open_id)
        if deadline_filter and deadline_filter["mode"] == "expired":
            query = query.where(
                or_(
                    Plan.status == PlanStatus.ENDED,
                    and_(Plan.status == PlanStatus.ONGOING, Plan.deadline > 0, Plan.deadline <= deadline_filter["now"]),
                )
            )
        else:
            query = query.where(Plan.status.in_(statuses))
        if deadline_filter and deadline_filter["mode"] == "active":
            query = query.where(or_(Plan.deadline == 0, Plan.deadline > deadline_filter["now"]))
        clause = self._cursor_filter(cursor, field="created_at", direction="desc")
        if clause is not None:
            query = query.where(clause)
        return list(self.session.scalars(query.order_by(Plan.created_at.desc(), Plan.id.desc()).limit(limit)).all())

    def count_by_author(self, open_id: str, mode: str, now: int) -> int:
        query = select(func.count()).select_from(Plan).where(Plan.open_id == open_id)
        if mode == "created":
            query = query.where(Plan.status.in_(LISTABLE_PLAN_STATUSES))
        else:
            query = query.where(Plan.status == PlanStatus.ONGOING, or_(Plan.deadline == 0, Plan.deadline > now))
        return int(self.session.scalar(query) or 0)

    def list_expirable(self, now: int, limit: int) -> list[Plan]:
        query = select(Plan).where(
            Plan.status == PlanStatus.ONGOING,
            Plan.deadline > 0,
            Plan.deadline <= now,
        )
        return list(self.session.scalars(query.order_by(Plan.deadline.asc(), Plan.id.asc()).limit(limit)).all())

    def mark_ended(self, plan_ids: list[str], now: int) -> int:
        if not plan_ids:
            return 0
        result = self.session.execute(
            update(Plan)
            .where(Plan.id.in_(plan_ids), Plan.status == PlanStatus.ONGOING)
            .values(status=PlanStatus.ENDED, updated_at=now)
        )
        return int(result.rowcount or 0)

    def list_for_reconcile(self, after_id: str, limit: int) -> list[Plan]:
        query = select(Plan).where(Plan.status.in_(LISTABLE_PLAN_STATUSES))
        if after_id:
            query = query.where(Plan.id > after_id)
        return list(self.session.scalars(query.order_by(Plan.id.asc()).limit(limit)).all())

    def create(self, plan: Plan) -> None:
        self.session.add(plan)
        self.session.flush()

    def update_content(self, plan_id: str, values: dict) -> None:
        plan = self.get(plan_id)
        if plan is not None:
            for key, value in values.items():
                setattr(plan, key, value)
            self.session.flush()

    def increment_vote(self, plan_id: str, key: str, delta: int) -> None:
        column = Plan.vote_agree if key == "agree" else Plan.vote_disagree
        self.session.execute(update(Plan).where(Plan.id == plan_id).values({column: column + delta}))

    def increment_comment_count(self, plan_id: str, delta: int) -> None:
        self.session.execute(
            update(Plan).where(Plan.id == plan_id).values(comment_count=Plan.comment_count + delta)
        )

    def soft_remove(self, plan_id: str, now: int) -> None:
        self.session.execute(
            update(Plan).where(Plan.id == plan_id).values(status=PlanStatus.REMOVED, updated_at=now)
        )

    def set_counts(self, plan_id: str, agree: int, disagree: int, comment_count: int) -> None:
        self.session.execute(
            update(Plan)
            .where(Plan.id == plan_id)
            .values(vote_agree=agree, vote_disagree=disagree, comment_count=comment_count)
        )

    def option_counts(self, plan_ids: list[str]) -> dict[str, dict[str, int]]:
        if not plan_ids:
            return {}
        rows = self.session.scalars(select(OptionVote).where(OptionVote.plan_id.in_(plan_ids))).all()
        result: dict[str, dict[str, int]] = {}
        for row in rows:
            result.setdefault(row.plan_id, {})[row.option_id] = row.count
        return result

    def ensure_option_rows(self, plan_id: str, options: list[dict]) -> None:
        if not options:
            return
        existing = set(
            self.session.scalars(
                select(OptionVote.option_id).where(
                    OptionVote.plan_id == plan_id,
                    OptionVote.option_id.in_([option["id"] for option in options]),
                )
            ).all()
        )
        for option in options:
            if option["id"] not in existing:
                self.session.add(OptionVote(plan_id=plan_id, option_id=option["id"], count=0))
