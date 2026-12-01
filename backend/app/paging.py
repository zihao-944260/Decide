from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, TypeVar

from .constants import PAGE_SIZE, PAGE_SIZE_MAX
from .cursor import Cursor, decode_cursor
from .validate import as_page_size

T = TypeVar("T")


@dataclass(frozen=True)
class PageArgs:
    cursor: Cursor | None
    size: int
    limit: int


def read_page_args(
    payload: dict,
    *,
    default_size: int = PAGE_SIZE,
    maximum: int = PAGE_SIZE_MAX,
) -> PageArgs:
    size = as_page_size(payload.get("pageSize"), default_size, maximum)
    return PageArgs(cursor=decode_cursor(payload.get("cursor")), size=size, limit=size + 1)


def build_page(
    fetched: list[T],
    args: PageArgs,
    cursor_of: Callable[[T], tuple[int | float, str]],
) -> dict:
    has_more = len(fetched) > args.size
    rows = fetched[: args.size]
    if rows:
        sort_value, document_id = cursor_of(rows[-1])
        from .cursor import encode_cursor

        next_cursor = encode_cursor(sort_value, document_id)
    else:
        # Matches the executable TypeScript behavior: only an empty page has an
        # empty cursor. A non-empty final page still returns its last anchor.
        next_cursor = ""
    return {"list": rows, "nextCursor": next_cursor, "hasMore": has_more}
