"""Plan payload normalization mirroring common/src/planPayload.ts and writeShared.ts."""

from __future__ import annotations

import re
from typing import Any

from .constants import (
    BLOCK_MAX,
    BLOCK_TEXT_MAX,
    DEADLINE_MAX_DAYS,
    ErrorCode,
    IMAGE_MAX,
    OPTION_ID_MAX,
    OPTION_MAX,
    OPTION_NAME_MAX,
    PLAN_ID_MAX,
    PlanStatus,
    SUMMARY_MAX,
    TITLE_MAX,
)
from .errors import BizError
from .validate import (
    as_array,
    as_boolean,
    as_file_id_list,
    as_number,
    as_record,
    as_string,
    as_string_allow_empty,
    in_enum,
)


def read_plan_id(payload: dict[str, Any]) -> str:
    return as_string(payload.get("planId"), "计划标识", PLAN_ID_MAX)


def _js_utf16_length(value: str) -> int:
    # buildSummary's early stop uses JS string.length (UTF-16 code units).
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2


def build_summary(blocks: list[dict[str, Any]]) -> str:
    parts: list[str] = []
    js_whitespace = re.compile(r"[\s\uFEFF]+", flags=re.UNICODE)
    for block in blocks:
        if block["type"] in {"text", "quote"}:
            text = js_whitespace.sub(" ", block["text"].strip())
            if text:
                parts.append(text)
        elif block["type"] == "image" and block.get("caption"):
            caption = block["caption"].strip()
            if caption:
                parts.append(caption)
        if _js_utf16_length(" ".join(parts)) >= SUMMARY_MAX:
            break
    joined = " ".join(parts)
    chars = list(joined)
    if len(chars) <= SUMMARY_MAX:
        return joined
    return "".join(chars[: SUMMARY_MAX - 1]) + "…"


def _validate_block(raw: Any, index: int) -> dict[str, Any]:
    field = f"第 {index + 1} 个内容块"
    record = as_record(raw, field)
    block_type = as_string(record.get("type"), f"{field}类型", 16)
    if block_type == "text":
        result: dict[str, Any] = {
            "id": as_string(record.get("id"), f"{field} id", 64),
            "type": "text",
            "text": as_string(record.get("text"), f"{field}正文", BLOCK_TEXT_MAX),
            "level": in_enum(record.get("level"), f"{field}层级", (1, 2, 3)),
            "align": in_enum(record.get("align"), f"{field}对齐", ("left", "center")),
        }
        if "bold" in record:
            result["bold"] = as_boolean(record["bold"], f"{field}加粗")
        if "color" in record:
            result["color"] = as_string(record["color"], f"{field}颜色", 16)
        return result
    if block_type == "quote":
        return {
            "id": as_string(record.get("id"), f"{field} id", 64),
            "type": "quote",
            "text": as_string(record.get("text"), f"{field}正文", BLOCK_TEXT_MAX),
        }
    if block_type == "image":
        file_id = as_string(record.get("fileID"), f"{field}图片", 512)
        if not re.match(r"^(cloud://|https://)", file_id):
            raise BizError(ErrorCode.INVALID_PARAM, f"{field}只能使用上传过的图片")
        result = {
            "id": as_string(record.get("id"), f"{field} id", 64),
            "type": "image",
            "fileID": file_id,
            "w": as_number(record.get("w"), f"{field}宽度"),
            "h": as_number(record.get("h"), f"{field}高度"),
        }
        if "caption" in record:
            result["caption"] = as_string(record["caption"], f"{field}图注", 60)
        return result
    if block_type == "divider":
        return {"id": as_string(record.get("id"), f"{field} id", 64), "type": "divider"}
    raise BizError(ErrorCode.INVALID_PARAM, f"不支持的{field}类型：{block_type}")


def _validate_options(raw: Any, enabled: bool) -> list[dict[str, Any]]:
    if not enabled:
        return []
    values = as_array([] if raw is None else raw, "选项", OPTION_MAX)
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(values):
        record = as_record(item, f"第 {index + 1} 个选项")
        option_id = as_string(record.get("id"), f"第 {index + 1} 个选项 id", 64)
        if option_id in seen:
            raise BizError(ErrorCode.DUPLICATED, "选项标识重复")
        seen.add(option_id)

        image_raw = record.get("image")
        if image_raw is None:
            image = ""
        elif not isinstance(image_raw, str):
            raise BizError(ErrorCode.INVALID_PARAM, "选项图片格式不正确")
        else:
            image = image_raw.strip()
        if image and not image.startswith("cloud://"):
            raise BizError(ErrorCode.INVALID_PARAM, "选项图片只能使用上传过的图片")

        result.append(
            {
                "id": option_id,
                "name": as_string(record.get("name"), f"第 {index + 1} 个选项名称", OPTION_NAME_MAX),
                "image": image,
                "order": index if "order" not in record else as_number(record["order"], f"第 {index + 1} 个选项顺序"),
                "count": 0,
            }
        )
    return result


def resolve_deadline(value: Any, now: int, keep_value: int | None = None) -> int:
    deadline = as_number(value, "截止时间")
    # 契约收紧（有意偏离云函数 asNumber 的宽容口径）：deadline 语义是 epoch-ms 整数
    # （0=不限），列已统一为 BIGINT。非整数（如 …890.5）一律拒绝 → 1001；整数值
    # （含 0 与 Date.now() 量级，即便以 890.0 这种整数 float 传入）取整接受。
    # 只收紧 deadline 一个字段：w/h、选项顺序等其它数字字段仍走 asNumber 的宽容语义。
    if isinstance(deadline, bool) or deadline != int(deadline):
        raise BizError(ErrorCode.INVALID_PARAM, "截止时间必须是整数（毫秒时间戳）")
    deadline = int(deadline)
    if deadline == 0:
        return 0
    if keep_value is not None and deadline == keep_value:
        return deadline
    if deadline <= now:
        raise BizError(ErrorCode.INVALID_PARAM, "截止时间必须晚于当前时间")
    maximum = now + DEADLINE_MAX_DAYS * 24 * 60 * 60 * 1000
    if deadline > maximum:
        raise BizError(ErrorCode.INVALID_PARAM, "截止时间最多设置到一年后")
    return deadline


def normalize_plan_write(raw: Any, now: int, keep_deadline: int | None = None) -> dict[str, Any]:
    body = as_record(raw, "计划内容")
    title = as_string(body.get("title"), "标题", TITLE_MAX)
    if not title:
        raise BizError(ErrorCode.INVALID_PARAM, "标题不能为空")

    blocks_raw = as_array(body.get("blocks"), "正文内容", BLOCK_MAX)
    if not blocks_raw:
        raise BizError(ErrorCode.INVALID_PARAM, "正文内容不能为空")
    blocks = [_validate_block(item, index) for index, item in enumerate(blocks_raw)]

    images_raw = body.get("images", [])
    images = [] if isinstance(images_raw, list) and not images_raw else as_file_id_list(
        images_raw, "计划配图", IMAGE_MAX, allow_empty=False
    )
    options_enabled = as_boolean(body.get("optionsEnabled"), "选项开关")
    options = _validate_options(body.get("options"), options_enabled)
    deadline = resolve_deadline(body.get("deadline"), now, keep_deadline)

    # writeShared.ts applies this stricter same-environment check to every image.
    for index, file_id in enumerate(images):
        _assert_cloud_file_id(file_id, f"第 {index + 1} 张计划配图")
    for index, block in enumerate(blocks):
        if block["type"] == "image":
            _assert_cloud_file_id(block["fileID"], f"第 {index + 1} 个内容块图片")
    for index, option in enumerate(options):
        if option["image"]:
            _assert_cloud_file_id(option["image"], f"第 {index + 1} 个选项配图")

    return {
        "title": title,
        "blocks": blocks,
        "images": images,
        "deadline": deadline,
        "optionsEnabled": options_enabled,
        "options": options,
        "summary": build_summary(blocks),
        "optionCount": len(options),
    }


def _assert_cloud_file_id(file_id: str, field: str) -> None:
    if not file_id.startswith("cloud://"):
        raise BizError(ErrorCode.INVALID_PARAM, f"{field}请使用本小程序上传的图片")


def assert_option_quota(payload: dict[str, Any]) -> None:
    if payload["optionsEnabled"] and len(payload["options"]) < 2:
        raise BizError(ErrorCode.INVALID_PARAM, "开启选项后至少需要 2 个选项")


def normalize_plan_create(raw: Any, now: int) -> dict[str, Any]:
    result = normalize_plan_write(raw, now)
    assert_option_quota(result)
    return result


def normalize_plan_update(raw: Any, now: int) -> dict[str, Any]:
    # update.ts reads planId before loading/normalizing the rest of the payload.
    body = as_record(raw, "计划内容")
    plan_id = read_plan_id(body)
    # keepDeadline is supplied by the service after it loads the existing plan.
    return {"planId": plan_id, "raw": body}


def assert_plan_editable(status: int, deadline: int, now: int) -> None:
    if status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "该计划不存在或已被删除")
    if status == PlanStatus.ENDED or (status == PlanStatus.ONGOING and deadline > 0 and deadline <= now):
        raise BizError(ErrorCode.PLAN_CLOSED, "计划已截止，不能再编辑")
    if status in {PlanStatus.DRAFT, PlanStatus.ONGOING}:
        return
    raise BizError(ErrorCode.INVALID_PARAM, "计划状态异常，无法编辑")


def assert_plan_actionable(status: int, deadline: int, now: int) -> None:
    if status == PlanStatus.REMOVED:
        raise BizError(ErrorCode.NOT_FOUND, "该计划不存在或已删除")
    if status == PlanStatus.DRAFT:
        raise BizError(ErrorCode.PLAN_CLOSED, "计划尚未发布")
    if status == PlanStatus.ENDED or (deadline > 0 and deadline <= now):
        raise BizError(ErrorCode.PLAN_CLOSED, "该计划已截止")
