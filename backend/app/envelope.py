from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

from .timeutil import now_ms

T = TypeVar("T")


class ApiResult(BaseModel, Generic[T]):
    code: int
    message: str
    data: T | None
    serverTime: int = Field(default_factory=now_ms)

    @classmethod
    def success(cls, data: T) -> "ApiResult[T]":
        return cls(code=0, message="ok", data=data, serverTime=now_ms())

    @classmethod
    def failure(cls, code: int, message: str, data: Any = None) -> "ApiResult[Any]":
        return cls(code=code, message=str(message), data=data, serverTime=now_ms())

    def model_dump(self, **kwargs: Any) -> dict[str, Any]:
        # Keep the wire field name serverTime, not server_time.
        return super().model_dump(**kwargs)
