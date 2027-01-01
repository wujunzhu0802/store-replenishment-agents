"""Session, password reset and password change endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException, Query, Response

from core.observability import counter
from server import auth
from server.api.deps import resolve_session
from server.api.schemas import (
    ChangePasswordRequest,
    LoginRequest,
    ResetChallengeRequest,
    ResetPasswordRequest,
)

router = APIRouter(tags=["auth"])


@router.get("/api/auth/demo-accounts")
def auth_demo_accounts() -> Dict[str, Any]:
    return auth.demo_accounts()


@router.post("/api/auth/login")
def auth_login(req: LoginRequest, response: Response) -> Dict[str, Any]:
    result = auth.login(req.username, req.password)
    if not result["ok"]:
        counter("auth.login.failed")
        raise HTTPException(status_code=401, detail=result["error"])
    counter("auth.login.success")
    response.set_cookie(
        auth.SESSION_COOKIE,
        result["token"],
        max_age=auth.DEMO_TTL_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
    )
    return {"token": result["token"], "user": result["user"]}


@router.post("/api/auth/reset-challenge")
def auth_reset_challenge(req: ResetChallengeRequest) -> Dict[str, Any]:
    challenge = auth.reset_challenge(req.username)
    if not challenge:
        raise HTTPException(status_code=404, detail="账号不存在，请核对后重试")
    return challenge


@router.post("/api/auth/reset-password")
def auth_reset_password(req: ResetPasswordRequest) -> Dict[str, Any]:
    result = auth.reset_password(req.username, req.answer, req.new_password)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    counter("auth.password.reset")
    return result


@router.post("/api/auth/change-password")
def auth_change_password(
    req: ChangePasswordRequest,
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    user, _, _ = resolve_session(authorization, cookie, token)
    if not user:
        raise HTTPException(status_code=401, detail="登录状态已失效，请重新登录")
    result = auth.change_password_for_user(user["username"], req.old_password, req.new_password)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    counter("auth.password.changed")
    return result


@router.get("/api/auth/me")
def auth_me(
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    user, _, _ = resolve_session(authorization, cookie, token)
    if not user:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return {"user": user}


@router.get("/api/auth/session-info")
def auth_session_info(
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Diagnose which token transport survived the reverse proxy."""
    user, via, candidates = resolve_session(authorization, cookie, token)
    return {
        "authenticated": bool(user),
        "via": via,
        "user": user,
        "active_sessions": auth.active_session_count(),
        "header_received": bool(authorization),
        "cookie_received": bool(auth.cookie_token(cookie)),
        "query_received": bool(token and token.strip()),
        "candidate_count": len(candidates),
    }


@router.post("/api/auth/logout")
def auth_logout(
    response: Response,
    authorization: Optional[str] = Header(default=None),
    cookie: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    _, _, candidates = resolve_session(authorization, cookie, token)
    for value, _ in candidates:
        auth.logout(value)
    response.delete_cookie(auth.SESSION_COOKIE, path="/")
    return {"ok": True}
