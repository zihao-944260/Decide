from __future__ import annotations

import logging
from typing import Protocol

from .constants import ErrorCode
from .errors import BizError

logger = logging.getLogger(__name__)


class OpenIdProvider(Protocol):
    def resolve(self, request) -> str: ...


class HeaderOpenIdProvider:
    def __init__(self, header_name: str):
        self.header_name = header_name

    def resolve(self, request) -> str:
        value = request.headers.get(self.header_name, "")
        return value if isinstance(value, str) else ""


class NoOpenIdProvider:
    def resolve(self, request) -> str:
        return ""


def require_open_id(provider: OpenIdProvider, request) -> str:
    open_id = provider.resolve(request)
    if not open_id:
        raise BizError(ErrorCode.UNAUTHORIZED, "登录状态已失效，请重新进入小程序")
    return open_id


def assert_author(plan_open_id: str, open_id: str) -> None:
    if plan_open_id != open_id:
        raise BizError(ErrorCode.FORBIDDEN, "只有发起人可以操作该计划")


def assert_comment_deleter(comment_open_id: str, plan_open_id: str, open_id: str) -> None:
    if comment_open_id != open_id and plan_open_id != open_id:
        raise BizError(ErrorCode.FORBIDDEN, "没有权限删除这条评论")


def assert_writable(status: int, *, muted_is_enough: bool) -> None:
    if status == 2:
        raise BizError(ErrorCode.FORBIDDEN, "账号已被封禁，无法操作")
    if muted_is_enough and status == 1:
        raise BizError(ErrorCode.FORBIDDEN, "账号已被禁言，暂时无法发布")
