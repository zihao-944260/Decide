from __future__ import annotations

from dataclasses import dataclass

from ..content_safety import ContentSafety


@dataclass(frozen=True)
class ServiceContext:
    open_id: str
    started_at: int
    content_safety: ContentSafety
    session_factory: object
