from typing import Any

from .constants import ErrorCode


class BizError(Exception):
    """A business error that must be returned inside the ApiResult envelope."""

    def __init__(self, code: ErrorCode | int, message: str, data: Any = None):
        super().__init__(message)
        self.code = int(code)
        self.message = str(message)
        self.data = data

    def to_failure(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "data": self.data}
