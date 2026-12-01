from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from ..constants import VOTE_TYPES, VoteType
from ..db.models import Vote


def vote_doc_id(plan_id: str, open_id: str) -> str:
    return f"{plan_id}#{open_id}"


class VoteRepository:
    def __init__(self, session: Session):
        self.session = session

    def get_by_id(self, vote_id: str) -> Vote | None:
        return self.session.get(Vote, vote_id)

    def my_vote(self, plan_id: str, open_id: str) -> Vote | None:
        return self.get_by_id(vote_doc_id(plan_id, open_id))

    def map_by_plan_ids(self, open_id: str, plan_ids: list[str]) -> dict[str, Vote]:
        if not plan_ids or not open_id:
            return {}
        ids = [vote_doc_id(plan_id, open_id) for plan_id in plan_ids]
        rows = self.session.scalars(select(Vote).where(Vote.id.in_(ids))).all()
        return {row.plan_id: row for row in rows}

    def count_all_types(self, plan_id: str) -> dict[str, int]:
        row = self.session.execute(
            select(
                func.count().label("total"),
                func.sum(case((Vote.type == VoteType.AGREE, 1), else_=0)).label("agree"),
                func.sum(case((Vote.type == VoteType.DISAGREE, 1), else_=0)).label("disagree"),
            ).where(Vote.plan_id == plan_id, Vote.type.in_(VOTE_TYPES))
        ).one()
        return {"agree": int(row.agree or 0), "disagree": int(row.disagree or 0), "total": int(row.total or 0)}

    def count_by_type(self, plan_id: str, vote_type: int) -> int:
        return int(
            self.session.scalar(
                select(func.count()).select_from(Vote).where(Vote.plan_id == plan_id, Vote.type == vote_type)
            )
            or 0
        )
