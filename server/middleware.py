"""Request correlation, structured access logging and domain error handling."""

from __future__ import annotations

import time
from typing import Callable, Dict

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from core.errors import FrameworkError
from core.observability import (
    bound_context,
    correlation_context,
    counter,
    get_logger,
    new_correlation_id,
    timing,
)

logger = get_logger("http")


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: Callable):
        request_id = request.headers.get("x-request-id") or new_correlation_id()
        with correlation_context(request_id=request_id, method=request.method, path=request.url.path):
            started = time.perf_counter()
            try:
                response = await call_next(request)
            except Exception as exc:  # noqa: BLE001 - structured 500 response
                duration_ms = (time.perf_counter() - started) * 1000
                counter("http.errors")
                timing("http.request", duration_ms)
                logger.error(
                    "http.exception",
                    status_code=500,
                    duration_ms=round(duration_ms, 2),
                    exception=f"{type(exc).__name__}: {exc}",
                )
                return JSONResponse(
                    status_code=500,
                    content={"error": "INTERNAL_ERROR", "message": "服务内部错误", "request_id": request_id},
                )
            duration_ms = (time.perf_counter() - started) * 1000
            counter(f"http.{request.method.lower()}.{response.status_code}")
            timing("http.request", duration_ms)
            response.headers["X-Request-ID"] = request_id
            logger.info(
                "http.access",
                status_code=response.status_code,
                duration_ms=round(duration_ms, 2),
                request_id=request_id,
                **{k: v for k, v in bound_context().items() if k not in ("request_id", "method", "path")},
            )
            return response


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(FrameworkError)
    async def framework_error_handler(_request: Request, exc: FrameworkError) -> JSONResponse:
        payload: Dict[str, object] = {**exc.to_dict(), "request_id": bound_context().get("request_id")}
        logger.warning("framework.error", code=exc.code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=payload)
