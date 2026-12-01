from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from ..constants import CommentStatus
from ..db.models import Comment


class CommentRepository:
    def __init__(self, session: Session):
        self.session = session

    def get(self, comment_id: str) -> Comment | None:
        return self.session.get(Comment, comment_id)

    def list_by_plan(self, plan_id: str, cursor, limit: int) -> list[Comment]:
        query = select(Comment).where(Comment.plan_id == plan_id, Comment.status.in_((0, 1)))
        if cursor is not None:
            query = query.where(
                or_(
                    Comment.seq > cursor.sort,
                    and_(Comment.seq == cursor.sort, Comment.id > cursor.id),
                )
            )
        return list(self.session.scalars(query.order_by(Comment.seq.asc(), Comment.id.asc()).limit(limit)).all())

    def insert(self, comment: Comment) -> None:
        self.session.add(comment)
        self.session.flush()

    def soft_remove(self, comment_id: str) -> None:
        comment = self.get(comment_id)
        if comment is not None:
            comment.status = CommentStatus.REMOVED
            self.session.flush()

    def count_normal(self, plan_id: str) -> int:
        return int(
            self.session.scalar(
                select(func.count()).select_from(Comment).where(
                    Comment.plan_id == plan_id, Comment.status == CommentStatus.NORMAL
                )
            )
            or 0
        )

    def max_seq(self, plan_id: str) -> int:
        return int(self.session.scalar(select(func.max(Comment.seq)).where(Comment.plan_id == plan_id)) or 0)
