from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from ..constants import ErrorCode, PlanStatus
from ..db.errors import is_duplicate_key, is_transaction_conflict
from ..db.models import OptionVote, Plan, Vote
from ..errors import BizError
from ..mapper import plan_options
from ..repos import ParticipationRepository, PlanRepository, VoteRepository, vote_doc_id
from ..schemas import VoteSubmitPayload
from ..timeutil import now_ms
from .context import ServiceContext

TX_ATTEMPTS = 2


def _outcome(plan: Plan, mine: Vote | None, counts: dict[str, int]) -> dict:
    return {
        "votes": {"agree": plan.vote_agree or 0, "disagree": plan.vote_disagree or 0},
        "myVote": mine.type if mine is not None and mine.type in {1, 2} else 0,
        "options": plan_options(plan, counts),
        "myOption": (mine.option_id or "") if mine is not None else "",
    }


def _cast_once(session: Session, payload: VoteSubmitPayload, open_id: str, now: int) -> dict:
    plans = PlanRepository(session)
    votes = VoteRepository(session)
    plan = session.scalar(select(Plan).where(Plan.id == payload.planId).with_for_update())
    if plan is None or plan.status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "计划不存在或已删除")
    if plan.open_id == open_id:
        raise BizError(ErrorCode.FORBIDDEN, "不能给自己发起的计划投票")
    if plan.status != PlanStatus.ONGOING or (plan.deadline > 0 and plan.deadline <= now):
        raise BizError(ErrorCode.PLAN_CLOSED, "该计划已截止，无法投票")
    if payload.optionId and not any(option["id"] == payload.optionId for option in (plan.options or [])):
        raise BizError(ErrorCode.INVALID_PARAM, "投票选项不存在")

    counts = plans.option_counts([plan.id]).get(plan.id, {})
    mine = votes.get_by_id(vote_doc_id(plan.id, open_id))
    if mine is not None:
        raise BizError(ErrorCode.DUPLICATED, "已经投过票，不能修改", _outcome(plan, mine, counts))

    vote = Vote(
        id=vote_doc_id(plan.id, open_id),
        plan_id=plan.id,
        open_id=open_id,
        type=0 if payload.optionId else payload.type,
        option_id=payload.optionId or None,
        created_at=now,
        updated_at=now,
    )
    session.add(vote)
    session.flush()
    if payload.optionId:
        plans.ensure_option_rows(plan.id, [{"id": payload.optionId}])
        session.flush()
        session.execute(
            update(OptionVote)
            .where(OptionVote.plan_id == plan.id, OptionVote.option_id == payload.optionId)
            .values(count=OptionVote.count + 1)
        )
        counts[payload.optionId] = counts.get(payload.optionId, 0) + 1
        return {
            "votes": {"agree": plan.vote_agree or 0, "disagree": plan.vote_disagree or 0},
            "myVote": 0,
            "options": plan_options(plan, counts),
            "myOption": payload.optionId,
        }

    key = "agree" if payload.type == 1 else "disagree"
    plans.increment_vote(plan.id, key, 1)
    return {
        "votes": {
            "agree": (plan.vote_agree or 0) + (1 if key == "agree" else 0),
            "disagree": (plan.vote_disagree or 0) + (1 if key == "disagree" else 0),
        },
        "myVote": payload.type,
        "options": plan_options(plan, counts),
        "myOption": "",
    }


def _authoritative(session: Session, plan_id: str, fallback: dict) -> dict:
    try:
        plan = PlanRepository(session).get(plan_id)
        if plan is None:
            return fallback
        counts = PlanRepository(session).option_counts([plan.id]).get(plan.id, {})
        return {
            "votes": {"agree": plan.vote_agree or 0, "disagree": plan.vote_disagree or 0},
            "myVote": fallback["myVote"],
            "options": plan_options(plan, counts),
            "myOption": fallback["myOption"],
        }
    except Exception:
        session.rollback()
        return fallback


def submit(session: Session, payload: VoteSubmitPayload, ctx: ServiceContext) -> dict:
    now = now_ms()
    outcome: dict | None = None
    for attempt in range(TX_ATTEMPTS):
        try:
            with session.begin():
                outcome = _cast_once(session, payload, ctx.open_id, now)
            break
        except BizError:
            raise
        except (IntegrityError, OperationalError, DBAPIError) as exc:
            session.rollback()
            if not (is_duplicate_key(exc) or is_transaction_conflict(exc)):
                raise
            if attempt == TX_ATTEMPTS - 1:
                break

    if outcome is not None:
        ParticipationRepository.safe_upsert(ctx.session_factory, ctx.open_id, payload.planId, "vote", now)
        return _authoritative(session, payload.planId, outcome)

    # Both attempts lost a race. If a vote now exists, return the same 3003
    # correction payload as the TypeScript implementation; otherwise fail.
    plan = PlanRepository(session).get(payload.planId)
    mine = VoteRepository(session).my_vote(payload.planId, ctx.open_id)
    if mine is None:
        raise BizError(ErrorCode.SERVER_ERROR, "投票未能完成，请稍后重试")
    counts = PlanRepository(session).option_counts([payload.planId]).get(payload.planId, {})
    raise BizError(ErrorCode.DUPLICATED, "投票已记录，请以最新计数为准", _outcome(plan, mine, counts) if plan else {
        "votes": {"agree": 0, "disagree": 0},
        "myVote": mine.type if mine.type in {1, 2} else 0,
        "options": [],
        "myOption": mine.option_id or "",
    })
