"""Lightweight demo authentication for the replenishment workbench.

Demo credentials are intentionally public so the site can be presented without
external identity providers. Tokens live in memory and expire after 12 hours.
Business APIs remain callable without a token for backward compatibility with
existing automation; when an Authorization header is present it is validated.
"""

from __future__ import annotations

import secrets
import threading
import time
from typing import Any, Dict, Optional

DEMO_TTL_SECONDS = 12 * 3600

DEMO_ACCOUNTS: Dict[str, Dict[str, Any]] = {
    "manager": {
        "password": "123456",
        "display_name": "林岚",
        "role": "区域经理",
        "role_label": "区域经理 · 审批与决策",
        "store": "SH-A 区",
        "avatar": "林",
        "permissions": ["测算建议", "确认出单", "驳回建议", "导出单据", "查看规则"],
        "description": "可审核调拨/补货建议并生成正式单据",
    },
    "store": {
        "password": "123456",
        "display_name": "陈明",
        "role": "店长",
        "role_label": "店长 · SH-A01 主店",
        "store": "SH-A01",
        "avatar": "陈",
        "permissions": ["录入数据", "测算建议", "确认出单", "驳回建议", "查看规则"],
        "description": "负责本店数据录入、补货测算与单据确认",
    },
    "admin": {
        "password": "123456",
        "display_name": "周敏",
        "role": "系统管理员",
        "role_label": "系统管理员 · 档案与规则",
        "store": "总部",
        "avatar": "周",
        "permissions": ["门店档案", "SKU 档案", "业务规则", "查看全部数据"],
        "description": "维护门店/SKU 档案与业务规则知识库",
    },
}

_lock = threading.Lock()
_sessions: Dict[str, Dict[str, Any]] = {}


def demo_accounts() -> Dict[str, Any]:
    """Public demo account list for the login screen."""
    return {
        "default_password": "123456",
        "accounts": [
            {
                "username": name,
                "display_name": cfg["display_name"],
                "role": cfg["role"],
                "role_label": cfg["role_label"],
                "description": cfg["description"],
            }
            for name, cfg in DEMO_ACCOUNTS.items()
        ],
    }


def _public_user(username: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "username": username,
        "display_name": cfg["display_name"],
        "role": cfg["role"],
        "role_label": cfg["role_label"],
        "store": cfg["store"],
        "avatar": cfg["avatar"],
        "permissions": list(cfg["permissions"]),
    }


def login(username: str, password: str) -> Optional[Dict[str, Any]]:
    cfg = DEMO_ACCOUNTS.get((username or "").strip())
    if not cfg or cfg["password"] != (password or ""):
        return None
    token = secrets.token_urlsafe(24)
    user = _public_user(username.strip(), cfg)
    with _lock:
        _prune()
        _sessions[token] = {"user": user, "expires_at": time.time() + DEMO_TTL_SECONDS}
    return {"token": token, "user": user}


def verify(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    with _lock:
        session = _sessions.get(token)
        if not session:
            return None
        if session["expires_at"] < time.time():
            _sessions.pop(token, None)
            return None
        return dict(session["user"])


def logout(token: Optional[str]) -> bool:
    if not token:
        return False
    with _lock:
        return _sessions.pop(token, None) is not None


def _prune() -> None:
    now = time.time()
    for key in [k for k, v in _sessions.items() if v["expires_at"] < now]:
        _sessions.pop(key, None)


def bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None
