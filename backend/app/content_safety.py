from __future__ import annotations

import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class ContentSafety(Protocol):
    def check_text(self, open_id: str, content: str, scene: int, started_at: int) -> None: ...

    def submit_images(self, open_id: str, file_ids: list[str], started_at: int) -> None: ...


class NoopContentSafety:
    """Default pass-through hook for the 'service first, no WeChat review' phase."""

    def __init__(self, mode: str = "noop"):
        self.mode = mode

    def check_text(self, open_id: str, content: str, scene: int, started_at: int) -> None:
        logger.debug("content safety pass-through: scene=%s chars=%s", scene, len(content))

    def submit_images(self, open_id: str, file_ids: list[str], started_at: int) -> None:
        logger.debug("content safety image pass-through: count=%s", len(file_ids))


def build_content_safety(settings) -> ContentSafety:
    # A future provider can raise BizError(1001, "内容包含违规信息，请修改后再试",
    # {"traceId": "..."}) to preserve the TypeScript violation contract.
    return NoopContentSafety(settings.content_safety_mode)
