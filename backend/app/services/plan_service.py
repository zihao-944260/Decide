from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from ..auth import assert_author, assert_writable
from ..constants import (
    ErrorCode,
    FORUM_SCENE,
    LISTABLE_PLAN_STATUSES,
    PlanStatus,
    SERVER_ERROR_MESSAGE,
    TIME_BUDGET_MS,
)
from ..db.models import Plan
from ..errors import BizError
from ..mapper import fallback_author, plan_options, plan_to_detail, plan_to_summary, user_to_info
from ..paging import PageArgs, build_page, read_page_args
from ..plan_payload import assert_option_quota, assert_plan_actionable, assert_plan_editable, normalize_plan_write
from ..repos import ParticipationRepository, PlanRepository, UserRepository, VoteRepository
from ..schemas import (
    MyListPayload,
    PagePayload,
    PlanCreatePayload,
    PlanIdPayload,
    PlanUpdatePayload,
)
from ..timeutil import now_ms
from .context import ServiceContext

REVIEW_MIN_LEFT_MS = 600


def _get_live_plan(session: Session, plan_id: str) -> Plan:
    plan = PlanRepository(session).get(plan_id)
    if plan is None or plan.status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "该计划不存在或已被删除")
    return plan


def _require_writable_user(session: Session, open_id: str) -> None:
    user = UserRepository(session).get(open_id)
    if user is None:
        raise BizError(ErrorCode.UNAUTHORIZED, "登录状态已失效，请重新进入小程序")
    assert_writable(user.status, muted_is_enough=True)


def _text_for_review(payload: dict[str, Any]) -> str:
    parts = [payload["title"]]
    for block in payload["blocks"]:
        if block["type"] in {"text", "quote"}:
            parts.append(block["text"])
        elif block["type"] == "image" and block.get("caption"):
            parts.append(block["caption"])
    parts.extend(option["name"] for option in payload["options"])
    return "\n".join(item for item in parts if item.strip())


def _collect_images(payload: dict[str, Any]) -> list[str]:
    result: list[str] = []

    def push(value: str) -> None:
        if value and value not in result:
            result.append(value)

    for file_id in payload["images"]:
        push(file_id)
    for block in payload["blocks"]:
        if block["type"] == "image":
            push(block["fileID"])
    for option in payload["options"]:
        push(option["image"])
    return result


def _review_images(ctx: ServiceContext, payload: dict[str, Any]) -> None:
    file_ids = _collect_images(payload)
    if not file_ids:
        return
    if TIME_BUDGET_MS - (now_ms() - ctx.started_at) < REVIEW_MIN_LEFT_MS:
        return
    ctx.content_safety.submit_images(ctx.open_id, file_ids, ctx.started_at)


def _author_map(session: Session, plans: list[Plan]) -> dict[str, Any]:
    ids = list(dict.fromkeys(plan.open_id for plan in plans if plan.open_id))
    return UserRepository(session).map_by_open_ids(ids)


def _author_of(authors: dict, open_id: str) -> dict:
    user = authors.get(open_id)
    return user_to_info(user) if user is not None else fallback_author(open_id)


def _assemble_summary_page(session: Session, fetched: list[Plan], args: PageArgs, viewer_open_id: str) -> dict:
    page = build_page(fetched, args, lambda plan: (plan.created_at, plan.id))
    rows: list[Plan] = page["list"]
    authors = _author_map(session, rows)
    votes = VoteRepository(session).map_by_plan_ids(viewer_open_id, [row.id for row in rows])
    counts = PlanRepository(session).option_counts([row.id for row in rows])
    now = now_ms()
    return {
        "list": [
            plan_to_summary(
                row,
                _author_of(authors, row.open_id),
                now,
                votes[row.id].option_id or "" if votes.get(row.id) else "",
                counts.get(row.id, {}),
            )
            for row in rows
        ],
        "nextCursor": page["nextCursor"],
        "hasMore": page["hasMore"],
    }


def create(session: Session, payload: PlanCreatePayload, ctx: ServiceContext) -> dict:
    now = now_ms()
    _require_writable_user(session, ctx.open_id)
    ctx.content_safety.check_text(ctx.open_id, _text_for_review(payload.model_dump()), FORUM_SCENE, ctx.started_at)
    plans = PlanRepository(session)
    plan = Plan(
        id=uuid.uuid4().hex,
        open_id=ctx.open_id,
        title=payload.title,
        summary=payload.summary,
        blocks=payload.blocks,
        images=payload.images,
        deadline=payload.deadline,
        options_enabled=payload.optionsEnabled,
        options=payload.options,
        option_count=payload.optionCount,
        vote_agree=0,
        vote_disagree=0,
        comment_count=0,
        status=PlanStatus.ONGOING,
        created_at=now,
        updated_at=now,
    )
    plans.create(plan)
    plans.ensure_option_rows(plan.id, payload.options)
    session.commit()
    _review_images(ctx, payload.model_dump())
    return {"planId": plan.id}


def update(session: Session, payload: PlanUpdatePayload, ctx: ServiceContext) -> dict:
    plan = _get_live_plan(session, payload.planId)
    _require_writable_user(session, ctx.open_id)
    assert_author(plan.open_id, ctx.open_id)
    now = now_ms()
    assert_plan_editable(plan.status, plan.deadline, now)
    normalized = normalize_plan_write(payload.raw, now, plan.deadline)
    assert_option_quota(normalized)
    ctx.content_safety.check_text(ctx.open_id, _text_for_review(normalized), FORUM_SCENE, ctx.started_at)
    plans = PlanRepository(session)
    plans.update_content(
        plan.id,
        {
            "title": normalized["title"],
            "summary": normalized["summary"],
            "blocks": normalized["blocks"],
            "images": normalized["images"],
            "deadline": normalized["deadline"],
            "options_enabled": normalized["optionsEnabled"],
            "options": normalized["options"],
            "option_count": normalized["optionCount"],
            "updated_at": now,
        },
    )
    plans.ensure_option_rows(plan.id, normalized["options"])
    session.commit()
    _review_images(ctx, normalized)
    return {"ok": True}


def remove(session: Session, payload: PlanIdPayload, ctx: ServiceContext) -> dict:
    plan = _get_live_plan(session, payload.planId)
    assert_author(plan.open_id, ctx.open_id)
    PlanRepository(session).soft_remove(plan.id, now_ms())
    session.commit()
    return {"ok": True}


def detail(session: Session, payload: PlanIdPayload, ctx: ServiceContext) -> dict:
    plan = _get_live_plan(session, payload.planId)
    if plan.status == PlanStatus.DRAFT and plan.open_id != ctx.open_id:
        raise BizError(ErrorCode.NOT_FOUND, "该计划不存在或已被删除")
    author = UserRepository(session).get(plan.open_id)
    mine = VoteRepository(session).my_vote(plan.id, ctx.open_id)
    my_vote = mine.type if mine is not None and mine.type in {1, 2} else 0
    my_option = (mine.option_id or "") if mine is not None else ""
    counts = PlanRepository(session).option_counts([plan.id]).get(plan.id, {})
    return plan_to_detail(
        plan,
        user_to_info(author) if author is not None else fallback_author(plan.open_id),
        my_vote,
        now_ms(),
        my_option,
        counts,
    )


def list_public(session: Session, payload: PagePayload, ctx: ServiceContext) -> dict:
    args = read_page_args(payload.model_dump())
    rows = PlanRepository(session).list_public(args.cursor, args.limit)
    return _assemble_summary_page(session, rows, args, ctx.open_id)


def my_list(session: Session, payload: MyListPayload, ctx: ServiceContext) -> dict:
    args = read_page_args(payload.model_dump())
    if payload.filter == "joined":
        participation_rows = ParticipationRepository(session).list_by_user(ctx.open_id, args.cursor, args.limit)
        page = build_page(participation_rows, args, lambda row: (row.last_action_at, row.id))
        plan_ids = list(dict.fromkeys(row.plan_id for row in page["list"] if row.plan_id))
        fetched = PlanRepository(session).get_rows_by_ids(plan_ids)
        by_id = {plan.id: plan for plan in fetched}
        ordered = [by_id[plan_id] for plan_id in plan_ids if plan_id in by_id and by_id[plan_id].status in LISTABLE_PLAN_STATUSES]
        authors = _author_map(session, ordered)
        votes = VoteRepository(session).map_by_plan_ids(ctx.open_id, [plan.id for plan in ordered])
        counts = PlanRepository(session).option_counts([plan.id for plan in ordered])
        now = now_ms()
        return {
            "list": [
                plan_to_summary(
                    plan,
                    _author_of(authors, plan.open_id),
                    now,
                    votes[plan.id].option_id or "" if votes.get(plan.id) else "",
                    counts.get(plan.id, {}),
                )
                for plan in ordered
            ],
            "nextCursor": page["nextCursor"],
            "hasMore": page["hasMore"],
        }

    now = now_ms()
    deadline_filter = None
    if payload.filter == "ongoing":
        deadline_filter = {"mode": "active", "now": now}
    elif payload.filter == "ended":
        deadline_filter = {"mode": "expired", "now": now}
    statuses = (PlanStatus.ONGOING,) if payload.filter == "ongoing" else (PlanStatus.ENDED,) if payload.filter == "ended" else LISTABLE_PLAN_STATUSES
    rows = PlanRepository(session).list_by_author(ctx.open_id, statuses, args.cursor, args.limit, deadline_filter)
    return _assemble_summary_page(session, rows, args, ctx.open_id)
