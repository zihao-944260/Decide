from __future__ import annotations

from typing import Any

from .constants import PlanStatus


def empty_stats() -> dict[str, int]:
    return {"created": 0, "joined": 0, "ongoing": 0}


def fallback_author(open_id: str) -> dict[str, Any]:
    return {
        "openId": open_id,
        "nickName": "点子商量局用户",
        "avatarUrl": "",
        "status": 0,
        "stats": empty_stats(),
        "createdAt": 0,
        "updatedAt": 0,
    }


def user_to_info(user) -> dict[str, Any]:
    stats = user.stats or {}
    return {
        "openId": user.open_id,
        "nickName": user.nick_name or "",
        "avatarUrl": user.avatar_url or "",
        "status": user.status or 0,
        "stats": {
            "created": stats.get("created", 0) or 0,
            "joined": stats.get("joined", 0) or 0,
            "ongoing": stats.get("ongoing", 0) or 0,
        },
        "createdAt": user.created_at or 0,
        "updatedAt": user.updated_at or 0,
    }


def effective_status(status: int, deadline: int, now: int) -> int:
    if status == PlanStatus.ONGOING and deadline > 0 and deadline <= now:
        return PlanStatus.ENDED
    return status


def plan_options(plan, counts: dict[str, int] | None = None) -> list[dict[str, Any]]:
    if not plan.options_enabled:
        return []
    counts = counts or {}
    return [{**option, "count": counts.get(option["id"], 0)} for option in (plan.options or [])]


def plan_to_summary(plan, author: dict[str, Any], now: int, my_option: str, counts: dict[str, int]) -> dict[str, Any]:
    images = plan.images or []
    return {
        "planId": plan.id,
        "title": plan.title or "",
        "summary": plan.summary or "",
        "cover": images[0] if images else "",
        "deadline": plan.deadline or 0,
        "optionsEnabled": plan.options_enabled is True,
        "optionCount": plan.option_count or 0,
        "options": plan_options(plan, counts),
        "votes": {"agree": plan.vote_agree or 0, "disagree": plan.vote_disagree or 0},
        "myOption": my_option,
        "commentCount": plan.comment_count or 0,
        "status": effective_status(plan.status, plan.deadline or 0, now),
        "author": author,
        "createdAt": plan.created_at or 0,
    }


def plan_to_detail(plan, author: dict[str, Any], my_vote: int, now: int, my_option: str, counts: dict[str, int]) -> dict[str, Any]:
    detail = plan_to_summary(plan, author, now, my_option, counts)
    detail.update(
        {
            "blocks": plan.blocks or [],
            "images": plan.images or [],
            "myVote": my_vote,
            "updatedAt": plan.updated_at or 0,
        }
    )
    return detail


def comment_to_item(comment, author: dict[str, Any]) -> dict[str, Any]:
    return {
        "commentId": comment.id,
        "planId": comment.plan_id,
        "content": comment.content if comment.status == 0 else "",
        "seq": comment.seq or 0,
        "status": comment.status or 0,
        "author": author,
        "createdAt": comment.created_at or 0,
    }
