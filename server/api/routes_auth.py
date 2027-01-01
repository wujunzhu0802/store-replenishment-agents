"""Session, password reset and password change endpoints."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException

from core.observability import counter
from server import auth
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
def auth_login(req: LoginRequest) -> Dict[str, Any]:
    result = auth.login(req.username, req.password)
    if not result["ok"]:
        counter("auth.login.failed")
        raise HTTPException(status_code=401, detail=result["error"])
    counter("auth.login.success")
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
) -> Dict[str, Any]:
    result = auth.change_password(auth.bearer_token(authorization), req.old_password, req.new_password)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result["error"])
    counter("auth.password.changed")
    return result


@router.get("/api/auth/me")
def auth_me(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    user = auth.verify(auth.bearer_token(authorization))
    if not user:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    return {"user": user}


@router.post("/api/auth/logout")
def auth_logout(authorization: Optional[str] = Header(default=None)) -> Dict[str, Any]:
    auth.logout(auth.bearer_token(authorization))
    return {"ok": True}
