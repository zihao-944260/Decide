from __future__ import annotations

import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .auth import HeaderOpenIdProvider, NoOpenIdProvider
from .config import Settings, get_settings
from .constants import SERVER_ERROR_MESSAGE, ErrorCode
from .content_safety import build_content_safety
from .db.session import Database
from .envelope import ApiResult
from .ratelimit import build_rate_limiter
from .router import router as api_router
from .scheduler.manager import SchedulerManager
from .services.context import ServiceContext
from .timeutil import now_ms

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        database = Database(settings)
        if settings.db_auto_create:
            database.create_schema()
        if settings.auth_mode in {"header", "dev_header"}:
            provider = HeaderOpenIdProvider(settings.auth_header_name)
        else:
            provider = NoOpenIdProvider()
        app.state.database = database
        app.state.open_id_provider = provider
        app.state.rate_limiter = build_rate_limiter(settings)
        app.state.content_safety = build_content_safety(settings)
        app.state.service_context = lambda *, open_id, started_at: ServiceContext(
            open_id=open_id,
            started_at=started_at,
            content_safety=app.state.content_safety,
            session_factory=database.session_factory,
        )
        app.state.scheduler = SchedulerManager(database, settings)
        app.state.scheduler.start()
        logger.info("Decide backend started with database=%s auth=%s", _safe_db_label(settings.database_url), settings.auth_mode)
        try:
            yield
        finally:
            app.state.scheduler.shutdown()
            database.dispose()

    app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
    app.include_router(api_router)

    @app.get("/health")
    def health(request: Request):
        return {"ok": True, "service": settings.app_name, "serverTime": now_ms()}

    @app.post("/internal/scheduler/{job}")
    def manual_scheduler(job: str, request: Request):
        expected = settings.scheduler_token
        supplied = request.headers.get("X-Scheduler-Token", "")
        # fail-closed（安全默认）：未配置令牌时一律拒绝，而不是放行。旧实现的
        # `if expected and not compare_digest(...)` 在 expected 为空时短路成 False，
        # 整段鉴权被跳过 = fail-open，任意调用者可触发 expire/reconcile 写库。
        # 选 401（而非 501）：把所有鉴权失败统一成 401，不向调用方泄露
        # 「服务端未配置令牌」这一内部态；运维可据响应体 error 文案区分
        # 「未配置」(scheduler auth not configured) 与「令牌错误」(unauthorized)。
        # 若更希望用 501 显式提示「需运维配置令牌」，仅需把下面状态码改为 501。
        # 注意：自动 APScheduler 走 in-process BackgroundScheduler（SchedulerManager.register），
        # 不经过此 HTTP 入口、无令牌概念，故本收紧不影响自动调度。
        if not expected:
            return JSONResponse(
                status_code=401,
                content={"ok": False, "error": "scheduler auth not configured"},
            )
        if not hmac.compare_digest(expected, supplied):
            return JSONResponse(status_code=401, content={"ok": False, "error": "unauthorized"})
        return request.app.state.scheduler.run_manual(job)

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_request: Request, exc: RequestValidationError):
        logger.warning("request validation failed: %s", [(item.get("loc"), item.get("type")) for item in exc.errors()])
        return JSONResponse(ApiResult.failure(ErrorCode.INVALID_PARAM, "请求参数格式不正确").model_dump())

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return JSONResponse(ApiResult.failure(ErrorCode.NOT_FOUND, "请求的资源不存在").model_dump())
        return JSONResponse(ApiResult.failure(ErrorCode.SERVER_ERROR, SERVER_ERROR_MESSAGE).model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, _exc: Exception):
        logger.exception("unhandled backend exception")
        return JSONResponse(ApiResult.failure(ErrorCode.SERVER_ERROR, SERVER_ERROR_MESSAGE).model_dump())

    return app


def _safe_db_label(url: str) -> str:
    if "://" not in url:
        return url
    scheme, remainder = url.split("://", 1)
    if "@" in remainder:
        remainder = "***@" + remainder.rsplit("@", 1)[1]
    return f"{scheme}://{remainder}"


app = create_app()
