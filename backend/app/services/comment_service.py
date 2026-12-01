from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..auth import assert_comment_deleter, assert_writable
from ..constants import COMMENT_MAX, COMMENT_PAGE_SIZE, COMMENT_SCENE, CommentStatus, ErrorCode, PlanStatus
from ..db.errors import is_transaction_conflict
from ..db.models import Comment, Plan
from ..errors import BizError
from ..mapper import comment_to_item, fallback_author, user_to_info
from ..paging import build_page, read_page_args
from ..repos import CommentRepository, CounterRepository, ParticipationRepository, PlanRepository, UserRepository, comment_seq_key
from ..schemas import CommentCreatePayload, CommentListPayload, CommentRemovePayload
from ..timeutil import now_ms
from .context import ServiceContext

SEQ_ATTEMPTS = 2
TX_ATTEMPTS = 2


def _acquire_seq(session: Session, plan_id: str) -> int:
    for attempt in range(SEQ_ATTEMPTS):
        try:
            return CounterRepository(session).next_seq(comment_seq_key(plan_id))
        except (IntegrityError, OperationalError, DBAPIError) as exc:
            session.rollback()
            if not is_transaction_conflict(exc):
                raise
    return CommentRepository(session).max_seq(plan_id) + 1


def create(session: Session, payload: CommentCreatePayload, ctx: ServiceContext) -> dict:
    now = now_ms()
    plans = PlanRepository(session)
    plan = plans.get(payload.planId)
    if plan is None or plan.status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "计划不存在或已删除")
    if plan.status != PlanStatus.ONGOING or (plan.deadline > 0 and plan.deadline <= now):
        raise BizError(ErrorCode.PLAN_CLOSED, "该计划已截止，无法评论")
    user = UserRepository(session).get(ctx.open_id)
    # Intentionally loose: missing user document does not block comments.
    if user is not None:
        assert_writable(user.status, muted_is_enough=True)
    ctx.content_safety.check_text(ctx.open_id, payload.content, COMMENT_SCENE, ctx.started_at)

    seq = _acquire_seq(session, payload.planId)
    comment = Comment(
        id=uuid.uuid4().hex,
        plan_id=payload.planId,
        open_id=ctx.open_id,
        content=payload.content,
        seq=seq,
        status=CommentStatus.NORMAL,
        created_at=now,
    )
    comments = CommentRepository(session)
    comments.insert(comment)
    session.commit()
    # Count update is deliberately outside the insert transaction, as in TS.
    plans.increment_comment_count(comment.plan_id, 1)
    session.commit()
    ParticipationRepository.safe_upsert(ctx.session_factory, ctx.open_id, comment.plan_id, "comment", now)
    author = user_to_info(user) if user is not None else fallback_author(ctx.open_id)
    return {"comment": comment_to_item(comment, author)}


def list_comments(session: Session, payload: CommentListPayload, ctx: ServiceContext) -> dict:
    plan = PlanRepository(session).get(payload.planId)
    if plan is None or plan.status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "计划不存在或已删除")
    args = read_page_args(
        payload.model_dump(), default_size=COMMENT_PAGE_SIZE, maximum=COMMENT_PAGE_SIZE
    )
    rows = CommentRepository(session).list_by_plan(payload.planId, args.cursor, args.limit)
    author_ids = list(dict.fromkeys(row.open_id for row in rows if row.open_id))
    authors = UserRepository(session).map_by_open_ids(author_ids)
    page = build_page(rows, args, lambda row: (row.seq, row.id))
    return {
        "list": [
            comment_to_item(
                row,
                user_to_info(authors[row.open_id]) if row.open_id in authors else fallback_author(row.open_id),
            )
            for row in page["list"]
        ],
        "nextCursor": page["nextCursor"],
        "hasMore": page["hasMore"],
    }


def remove(session: Session, payload: CommentRemovePayload, ctx: ServiceContext) -> dict:
    result = "already"
    for attempt in range(TX_ATTEMPTS):
        try:
            with session.begin():
                comment = session.scalar(
                    select(Comment).where(Comment.id == payload.commentId).with_for_update()
                )
                if comment is None:
                    raise BizError(ErrorCode.NOT_FOUND, "评论不存在或已删除")
                if comment.status == CommentStatus.REMOVED:
                    raise BizError(ErrorCode.DUPLICATED, "该评论已删除")
                if comment.open_id != ctx.open_id:
                    plan = session.get(Plan, comment.plan_id)
                    assert_comment_deleter(comment.open_id, plan.open_id if plan else "", ctx.open_id)
                comment.status = CommentStatus.REMOVED
                comment_plan_id = comment.plan_id
            result = "ok"
            break
        except BizError:
            raise
        except (IntegrityError, OperationalError, DBAPIError) as exc:
            session.rollback()
            if not is_transaction_conflict(exc):
                raise
    if result != "ok":
        raise BizError(ErrorCode.DUPLICATED, "该评论已删除")

    # Conditional on the successful status flip, but outside that transaction.
    PlanRepository(session).increment_comment_count(comment_plan_id, -1)
    session.commit()
    return {"ok": True}
