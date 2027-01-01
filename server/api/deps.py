"""Shared API dependencies."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from fastapi import Header, HTTPException, Query

from core.config import get_settings, Settings
from server import auth


def get_config() -> Settings:
    return get_settings()


def require_bearer_if_present(
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> None:
    """Validate a token when supplied, accepting cookie/query/header transports."""
    candidates = auth.candidate_tokens(authorization, cookie, token)
    if candidates and auth.verify_any(candidates)[0] is None:
        raise HTTPException(status_code=401, detail="登录状态已失效，请重新登录")


def current_user(
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Optional[Dict[str, Any]]:
    user, _ = auth.verify_any(auth.candidate_tokens(authorization, cookie, token))
    return user


def resolve_session(
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Tuple[Optional[Dict[str, Any]], Optional[str], list]:
    """Resolve the active session across all available token transports."""
    candidates = auth.candidate_tokens(authorization, cookie, token)
    user, via = auth.verify_any(candidates)
    return user, via, candidates
