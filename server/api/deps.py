"""Shared API dependencies."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import Header, HTTPException

from core.config import get_settings, Settings
from server import auth


def get_config() -> Settings:
    return get_settings()


def require_bearer_if_present(authorization: Optional[str]) -> None:
    """Validate a token when supplied, while keeping legacy unauthenticated calls working."""
    token = auth.bearer_token(authorization)
    if token is not None and auth.verify(token) is None:
        raise HTTPException(status_code=401, detail="登录状态已失效，请重新登录")


def current_user(authorization: Optional[str] = Header(default=None)) -> Optional[Dict[str, Any]]:
    token = auth.bearer_token(authorization)
    return auth.verify(token) if token else None
