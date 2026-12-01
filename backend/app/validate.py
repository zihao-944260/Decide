"""Validation helpers mirroring cloudfunctions/common/src/validate.ts.

JavaScript's Number/boolean coercion is intentionally narrower than Python's in
some places and looser in others (for example Number(true) === 1). These helpers
exist so request behavior stays compatible with the TypeScript implementation.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .constants import ErrorCode, PAGE_SIZE, PAGE_SIZE_MAX
from .errors import BizError


def fail(field: str, reason: str) -> None:
    raise BizError(ErrorCode.INVALID_PARAM, f"{field}{reason}")


def required(value: Any, field: str) -> Any:
    if value is None:
        fail(field, "不能为空")
    if isinstance(value, str) and value.strip() == "":
        fail(field, "不能为空")
    if isinstance(value, list) and len(value) == 0:
        fail(field, "不能为空")
    return value


def max_len(value: str, field: str, maximum: int) -> str:
    # Python len() counts Unicode code points, matching JS Array.from(s).length.
    if len(value) > maximum:
        fail(field, f"不能超过 {maximum} 字")
    return value


def in_enum(value: Any, field: str, allowed: tuple[Any, ...]) -> Any:
    for item in allowed:
        # JS === does not consider true equal to 1.
        if isinstance(item, bool) or isinstance(value, bool):
            if type(value) is type(item) and value == item:
                return item
        elif isinstance(item, (int, float)) and isinstance(value, (int, float)):
            if value == item:
                return item
        elif type(value) is type(item) and value == item:
            return item
    fail(field, "取值不在允许范围内")


def is_image_file_id(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("cloud://") and 16 < len(value) < 512


def as_string(value: Any, field: str, maximum: int) -> str:
    raw = required(value, field)
    if not isinstance(raw, str):
        fail(field, "格式必须是文本")
    return max_len(raw.strip(), field, maximum)


def as_optional_string(value: Any, field: str, maximum: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        fail(field, "格式必须是文本")
    return max_len(value.strip(), field, maximum)


def as_string_allow_empty(value: Any, field: str, maximum: int) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        fail(field, "格式必须是文本")
    return max_len(value.strip(), field, maximum)


def _js_number(value: Any, field: str, *, allow_empty_string: bool = False) -> float | int:
    """Approximate ECMAScript Number(value), then enforce finiteness."""
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, (int, float)):
        number = value
    elif isinstance(value, str):
        text = value.strip()
        if text == "":
            if allow_empty_string:
                return 0
            fail(field, "格式必须是数字")
        try:
            # Number("0x10") and Number("0b10") are valid in JS.
            if re.fullmatch(r"[+-]?0[xX][0-9a-fA-F]+", text):
                number = int(text, 16)
            elif re.fullmatch(r"[+-]?0[bB][01]+", text):
                number = int(text, 2)
            elif re.fullmatch(r"[+-]?0[oO][0-7]+", text):
                number = int(text, 8)
            else:
                # Python accepts underscores and "nan"; JS does not.
                if "_" in text or text.lower() in {"nan", "infinity", "+infinity", "-infinity"}:
                    raise ValueError
                number = float(text)
        except (ValueError, OverflowError):
            fail(field, "格式必须是数字")
    elif isinstance(value, list):
        if len(value) == 0:
            fail(field, "格式必须是数字")
        if len(value) == 1:
            return _js_number(value[0], field, allow_empty_string=allow_empty_string)
        fail(field, "格式必须是数字")
    else:
        fail(field, "格式必须是数字")

    try:
        finite = math.isfinite(number)
    except (TypeError, OverflowError):
        finite = False
    if not finite:
        fail(field, "格式必须是数字")
    return number


def as_number(value: Any, field: str) -> float | int:
    return _js_number(required(value, field), field)


def as_boolean(value: Any, field: str) -> bool:
    raw = required(value, field)
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        if raw == 1:
            return True
        if raw == 0:
            return False
    if isinstance(raw, str):
        if raw == "1":
            return True
        if raw == "0":
            return False
    fail(field, "格式必须是布尔值")


def as_record(value: Any, field: str) -> dict[str, Any]:
    raw = required(value, field)
    if not isinstance(raw, dict):
        fail(field, "格式必须是对象")
    return raw


def array_max(value: Any, field: str, maximum: int) -> list[Any]:
    if not isinstance(value, list):
        fail(field, "格式必须是数组")
    if len(value) > maximum:
        fail(field, f"最多 {maximum} 个")
    return value


def as_array(value: Any, field: str, maximum: int) -> list[Any]:
    return array_max(required(value, field), field, maximum)


def as_file_id_list(value: Any, field: str, maximum: int, *, allow_empty: bool) -> list[str]:
    values = as_array(value, field, maximum)
    result: list[str] = []
    for item in values:
        if not isinstance(item, str):
            fail(field, "格式必须是文件 ID 列表")
        if item == "":
            if not allow_empty:
                fail(field, "不能为空图片")
            result.append("")
            continue
        if not is_image_file_id(item):
            fail(field, "只能使用小程序上传的图片")
        result.append(item)
    return result


def as_page_size(value: Any, fallback: int = PAGE_SIZE, maximum: int = PAGE_SIZE_MAX) -> int:
    if value is None or value == "":
        return fallback
    number = as_number(value, "pageSize")
    if number <= 0:
        return fallback
    return min(math.floor(number), maximum)
