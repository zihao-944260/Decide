from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import assert_writable
from ..constants import ErrorCode, PROFILE_SCENE, UserStatus
from ..db.models import User
from ..errors import BizError
from ..mapper import user_to_info
from ..repos import ParticipationRepository, PlanRepository, UserRepository
from ..schemas import UserLoginPayload, UserStatsPayload, UserUpdateProfilePayload
from ..timeutil import now_ms
from ..validate import is_image_file_id
from .context import ServiceContext


def _validate_avatar(avatar_url: str, *, allow_empty: bool) -> None:
    if not avatar_url and allow_empty:
        return
    if not is_image_file_id(avatar_url) and not avatar_url.startswith("https://"):
        raise BizError(ErrorCode.INVALID_PARAM, "头像格式不正确" if allow_empty else "头像请使用小程序上传的图片")


def login(session: Session, payload: UserLoginPayload, ctx: ServiceContext) -> dict:
    now = now_ms()
    _validate_avatar(payload.avatarUrl, allow_empty=True)
    if payload.nickName:
        ctx.content_safety.check_text(ctx.open_id, payload.nickName, PROFILE_SCENE, ctx.started_at)

    users = UserRepository(session)
    existing = users.get(ctx.open_id)
    if existing is not None:
        patch: dict = {}
        if payload.nickName and payload.nickName != existing.nick_name:
            patch["nick_name"] = payload.nickName
        if payload.avatarUrl and payload.avatarUrl != existing.avatar_url:
            patch["avatar_url"] = payload.avatarUrl
        if patch:
            patch["updated_at"] = now
            users.update(ctx.open_id, patch)
            session.commit()
            for key, value in patch.items():
                setattr(existing, key, value)
        if existing.status == UserStatus.BANNED:
            raise BizError(ErrorCode.FORBIDDEN, "账号已被封禁，无法使用", {"userInfo": user_to_info(existing)})
        return {"userInfo": user_to_info(existing), "isNew": False}

    user = User(
        id=ctx.open_id,
        open_id=ctx.open_id,
        nick_name=payload.nickName,
        avatar_url=payload.avatarUrl,
        status=UserStatus.NORMAL,
        stats={"created": 0, "joined": 0, "ongoing": 0},
        created_at=now,
        updated_at=now,
    )
    try:
        users.create(user)
        session.commit()
    except IntegrityError:
        session.rollback()
        raced = users.get(ctx.open_id)
        if raced is None:
            raise
        return {"userInfo": user_to_info(raced), "isNew": False}
    return {"userInfo": user_to_info(user), "isNew": True}


def update_profile(session: Session, payload: UserUpdateProfilePayload, ctx: ServiceContext) -> dict:
    _validate_avatar(payload.avatarUrl, allow_empty=False)
    ctx.content_safety.check_text(ctx.open_id, payload.nickName, PROFILE_SCENE, ctx.started_at)
    users = UserRepository(session)
    existing = users.get(ctx.open_id)
    if existing is None:
        raise BizError(ErrorCode.UNAUTHORIZED, "登录状态已失效，请重新进入小程序")
    assert_writable(existing.status, muted_is_enough=False)
    now = now_ms()
    users.update(ctx.open_id, {"nick_name": payload.nickName, "avatar_url": payload.avatarUrl, "updated_at": now})
    session.commit()
    for key, value in {"nick_name": payload.nickName, "avatar_url": payload.avatarUrl, "updated_at": now}.items():
        setattr(existing, key, value)
    return {"userInfo": user_to_info(existing)}


def stats(session: Session, payload: UserStatsPayload, ctx: ServiceContext) -> dict:
    now = now_ms()
    plans = PlanRepository(session)
    participations = ParticipationRepository(session)
    result = {
        "created": plans.count_by_author(ctx.open_id, "created", now),
        "joined": participations.count_by_user(ctx.open_id),
        "ongoing": plans.count_by_author(ctx.open_id, "ongoing", now),
    }
    try:
        UserRepository(session).update(ctx.open_id, {"stats": result})
        session.commit()
    except Exception:
        session.rollback()
    return result
