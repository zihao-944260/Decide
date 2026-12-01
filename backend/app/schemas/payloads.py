from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from ..constants import COMMENT_MAX, ErrorCode, NICKNAME_MAX
from ..cursor import Cursor
from ..errors import BizError
from ..plan_payload import normalize_plan_create, normalize_plan_update, read_plan_id
from ..timeutil import now_ms
from ..validate import (
    as_number,
    as_optional_string,
    as_string,
    as_string_allow_empty,
    in_enum,
    is_image_file_id,
)


class PayloadModel(BaseModel):
    model_config = ConfigDict(extra="ignore")


class UserLoginPayload(PayloadModel):
    nickName: str = ""
    avatarUrl: str = ""

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {
            "nickName": as_string_allow_empty(raw.get("nickName"), "昵称", NICKNAME_MAX),
            "avatarUrl": as_string_allow_empty(raw.get("avatarUrl"), "头像", 512),
        }


class UserUpdateProfilePayload(PayloadModel):
    nickName: str
    avatarUrl: str

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {
            "nickName": as_string(raw.get("nickName"), "昵称", NICKNAME_MAX),
            "avatarUrl": as_string(raw.get("avatarUrl"), "头像", 512),
        }


class UserStatsPayload(PayloadModel):
    pass


class PlanCreatePayload(PayloadModel):
    title: str
    blocks: list[dict[str, Any]]
    images: list[str]
    deadline: int
    optionsEnabled: bool
    options: list[dict[str, Any]]
    summary: str
    optionCount: int

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        return normalize_plan_create(value, now_ms())


class PlanUpdatePayload(PayloadModel):
    planId: str
    raw: dict[str, Any]

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        # Full content validation needs the persisted deadline and therefore runs
        # in the service after planId and the existing plan have been read.
        return normalize_plan_update(value, now_ms())


class PlanIdPayload(PayloadModel):
    planId: str

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {"planId": read_plan_id(raw)}


class PagePayload(PayloadModel):
    cursor: Any = None
    pageSize: Any = None


class MyListPayload(PagePayload):
    filter: str

    @field_validator("filter")
    @classmethod
    def validate_filter(cls, value: str) -> str:
        return in_enum(value, "筛选口径", ("created", "joined", "ongoing", "ended"))


class VoteSubmitPayload(PayloadModel):
    planId: str
    type: int | None = None
    optionId: str = ""

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        plan_id = as_string(raw.get("planId"), "计划 ID", 128)
        option_id = as_optional_string(raw.get("optionId"), "投票选项", 64)
        if option_id:
            return {"planId": plan_id, "optionId": option_id, "type": None}
        vote_type = in_enum(raw.get("type"), "投票类型", (1, 2))
        return {"planId": plan_id, "optionId": "", "type": vote_type}


class CommentCreatePayload(PayloadModel):
    planId: str
    content: str

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {
            "planId": as_string(raw.get("planId"), "计划 ID", 128),
            "content": as_string(raw.get("content"), "评论内容", COMMENT_MAX),
        }


class CommentListPayload(PayloadModel):
    planId: str
    cursor: Any = None
    pageSize: Any = None

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {
            "planId": as_string(raw.get("planId"), "计划 ID", 128),
            "cursor": raw.get("cursor"),
            "pageSize": raw.get("pageSize"),
        }


class CommentRemovePayload(PayloadModel):
    commentId: str

    @model_validator(mode="before")
    @classmethod
    def normalize(cls, value: Any) -> dict[str, Any]:
        raw = value if isinstance(value, dict) else {}
        return {"commentId": as_string(raw.get("commentId"), "评论 ID", 128)}


def parse_payload(model: type[PayloadModel], payload: dict[str, Any]) -> PayloadModel:
    try:
        return model.model_validate(payload)
    except BizError:
        raise
    except Exception as exc:
        # Validators above should produce BizError. This is a final guard so
        # Pydantic never leaks a 422 response into the cloud-compatible API.
        raise BizError(ErrorCode.INVALID_PARAM, "请求参数格式不正确") from exc
