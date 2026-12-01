from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import APIRouter, Body, Depends, Request
from sqlalchemy.orm import Session

from .auth import require_open_id
from .constants import SERVER_ERROR_MESSAGE, UNAUTHORIZED_MESSAGE, ErrorCode
from .db.session import session_dependency
from .envelope import ApiResult
from .errors import BizError
from .schemas import (
    CommentCreatePayload,
    CommentListPayload,
    CommentRemovePayload,
    MyListPayload,
    PagePayload,
    PlanCreatePayload,
    PlanIdPayload,
    PlanUpdatePayload,
    UserLoginPayload,
    UserStatsPayload,
    UserUpdateProfilePayload,
    VoteSubmitPayload,
    parse_payload,
)
from .services import comment_service, plan_service, user_service, vote_service
from .timeutil import now_ms

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")


@dataclass(frozen=True)
class ActionSpec:
    kind: str
    model: type
    run: Callable


ACTIONS: dict[tuple[str, str], ActionSpec] = {
    ("user", "login"): ActionSpec("write", UserLoginPayload, user_service.login),
    ("user", "updateProfile"): ActionSpec("write", UserUpdateProfilePayload, user_service.update_profile),
    ("user", "stats"): ActionSpec("read", UserStatsPayload, user_service.stats),
    ("plan", "create"): ActionSpec("write", PlanCreatePayload, plan_service.create),
    ("plan", "update"): ActionSpec("write", PlanUpdatePayload, plan_service.update),
    ("plan", "remove"): ActionSpec("write", PlanIdPayload, plan_service.remove),
    ("plan", "detail"): ActionSpec("read", PlanIdPayload, plan_service.detail),
    ("plan", "list"): ActionSpec("read", PagePayload, plan_service.list_public),
    ("plan", "myList"): ActionSpec("read", MyListPayload, plan_service.my_list),
    ("vote", "submit"): ActionSpec("write", VoteSubmitPayload, vote_service.submit),
    ("comment", "create"): ActionSpec("write", CommentCreatePayload, comment_service.create),
    ("comment", "list"): ActionSpec("read", CommentListPayload, comment_service.list_comments),
    ("comment", "remove"): ActionSpec("write", CommentRemovePayload, comment_service.remove),
}


@router.post("/{fn}/{action}")
def dispatch(
    fn: str,
    action: str,
    request: Request,
    payload: Any = Body(default=None),
    session: Session = Depends(session_dependency),
):
    started_at = now_ms()
    open_id = ""
    try:
        spec = ACTIONS.get((fn, action))
        if spec is None:
            raise BizError(ErrorCode.NOT_FOUND, f"不支持的操作：{fn}.{action}")
        open_id = require_open_id(request.app.state.open_id_provider, request)
        if spec.kind == "write":
            request.app.state.rate_limiter.assert_allowed(open_id, f"{fn}.{action}", started_at)
        raw = payload if isinstance(payload, dict) else {}
        parsed = parse_payload(spec.model, raw)
        ctx = request.app.state.service_context(open_id=open_id, started_at=started_at)
        data = spec.run(session, parsed, ctx)
        return ApiResult.success(data)
    except BizError as exc:
        return ApiResult.failure(exc.code, exc.message, exc.data)
    except Exception:
        logger.exception("backend action failed: fn=%s action=%s", fn, action)
        return ApiResult.failure(ErrorCode.SERVER_ERROR, SERVER_ERROR_MESSAGE, None)
