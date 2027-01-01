"""FastAPI composition root for the multi-agent replenishment workbench.

All route handlers live in server/api/routes_*.py; this module keeps the
application assembly, static mount and backward-compatible exports.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware

from core.config import get_settings
from core.observability import get_logger
from server.api import routes_auth, routes_harness, routes_system, routes_workbench
from server.api.schemas import (  # noqa: F401 - backward-compatible re-exports
    ChangePasswordRequest,
    ContractRequest,
    InventoryPolicyRequest,
    LoginRequest,
    OrderDecisionRequest,
    PlanRequest,
    ResetChallengeRequest,
    ResetPasswordRequest,
    RunRequest,
    SearchRequest,
    SkuRequest,
    StoreRequest,
)
from server.middleware import RequestContextMiddleware, install_error_handlers

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
CATALOG_PATH = Path(__file__).resolve().parent / "catalog.json"
PROMPT_MD = ROOT / "docs" / "DEVELOPMENT_PROMPT.md"
PROMPT_DOCX = ROOT / "docs" / "门店补货与库存调拨_系统开发提示词.docx"
AUDIT_LOG = ROOT / "logs" / "audit.jsonl"

settings = get_settings()
app = FastAPI(title=settings.project_name, version=settings.version)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
app.add_middleware(RequestContextMiddleware)
install_error_handlers(app)

app.include_router(routes_auth.router)
app.include_router(routes_system.router)
app.include_router(routes_harness.router)
app.include_router(routes_workbench.router)

app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


@app.get("/", response_class=HTMLResponse)
def index() -> FileResponse:
    return FileResponse(str(STATIC / "index.html"))


get_logger("server").info("app.started", version=settings.version, environment=settings.environment)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
