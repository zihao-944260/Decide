import base64
import binascii
from dataclasses import dataclass

from .constants import ErrorCode
from .errors import BizError
from .validate import _js_number


@dataclass(frozen=True)
class Cursor:
    sort: float | int
    id: str


def encode_cursor(sort_value: float | int, document_id: str) -> str:
    raw = f"v1:{sort_value}:{document_id}".encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def decode_cursor(raw: object) -> Cursor | None:
    if not isinstance(raw, str) or raw == "":
        return None
    try:
        decoded = base64.b64decode(raw.encode("ascii"), validate=True).decode("utf-8")
    except (ValueError, UnicodeError, binascii.Error) as exc:
        raise BizError(ErrorCode.INVALID_PARAM, "分页游标无效") from exc
    parts = decoded.split(":")
    if len(parts) != 3 or parts[0] != "v1":
        raise BizError(ErrorCode.INVALID_PARAM, "分页游标无效")
    try:
        sort_value = _js_number(parts[1], "分页游标无效", allow_empty_string=True)
    except BizError as exc:
        raise BizError(ErrorCode.INVALID_PARAM, "分页游标无效") from exc
    return Cursor(sort=sort_value, id=parts[2])
