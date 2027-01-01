"""Demo authentication with password reset and change-password support.

Demo credentials are intentionally public on first launch so the site can be
presented without external identity providers. Passwords are salted-hashed and
persisted to data/auth_users.json so password changes survive restarts.
Business APIs remain callable without a token for backward compatibility with
existing automation; when an Authorization header is present it is validated.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]
USERS_PATH = ROOT / "data" / "auth_users.json"
SESSIONS_PATH = ROOT / "data" / "auth_sessions.json"
SESSION_COOKIE = "wb_session"
DEMO_TTL_SECONDS = 12 * 3600
MIN_PASSWORD_LEN = 6
MAX_FAILURES = 5
LOCK_SECONDS = 30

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
        "security_question": "您负责的调拨区域编码是什么？",
        "security_answer": "SH-A",
        "security_hint": "演示提示：SH-A",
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
        "security_question": "您所在门店的编码是什么？",
        "security_answer": "SH-A01",
        "security_hint": "演示提示：SH-A01",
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
        "security_question": "总部管理口令是什么？",
        "security_answer": "HQ",
        "security_hint": "演示提示：HQ",
    },
}

_lock = threading.Lock()
_sessions: Dict[str, Dict[str, Any]] = {}
_failures: Dict[str, Dict[str, Any]] = {}
_password_state: Dict[str, Dict[str, Any]] = {}


def _load_sessions() -> Dict[str, Dict[str, Any]]:
    """Reload sessions from disk so tokens survive restarts and worker boundaries."""
    if not SESSIONS_PATH.exists():
        return {}
    try:
        saved = json.loads(SESSIONS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(saved, dict):
        return {}
    now = time.time()
    return {
        token: entry
        for token, entry in saved.items()
        if isinstance(entry, dict) and isinstance(entry.get("user"), dict)
        and isinstance(entry.get("expires_at"), (int, float)) and entry["expires_at"] >= now
    }


def _save_sessions() -> None:
    """Atomic write to avoid torn reads under concurrent requests."""
    try:
        SESSIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = SESSIONS_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(_sessions, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, SESSIONS_PATH)
    except OSError:
        pass  # Fall back to in-memory sessions on read-only storage


_sessions = _load_sessions()


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((salt + ":" + password).encode("utf-8")).hexdigest()


def _load_state() -> None:
    """Load persisted password hashes, falling back to default demo credentials."""
    global _password_state
    saved: Dict[str, Any] = {}
    if USERS_PATH.exists():
        try:
            saved = json.loads(USERS_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
    state: Dict[str, Dict[str, Any]] = {}
    for username, cfg in DEMO_ACCOUNTS.items():
        entry = saved.get(username)
        if isinstance(entry, dict) and entry.get("salt") and entry.get("password_hash"):
            state[username] = {
                "salt": entry["salt"],
                "password_hash": entry["password_hash"],
                "password_changed": bool(entry.get("password_changed", False)),
            }
        else:
            salt = secrets.token_hex(8)
            state[username] = {
                "salt": salt,
                "password_hash": _hash_password(cfg["password"], salt),
                "password_changed": False,
            }
    _password_state = state
    _save_state()


def _save_state() -> None:
    USERS_PATH.parent.mkdir(parents=True, exist_ok=True)
    USERS_PATH.write_text(json.dumps(_password_state, ensure_ascii=False, indent=2), encoding="utf-8")


_load_state()


def _check_password(username: str, password: str) -> bool:
    state = _password_state.get(username)
    if not state:
        return False
    return secrets.compare_digest(state["password_hash"], _hash_password(password or "", state["salt"]))


def _set_password(username: str, password: str) -> None:
    salt = secrets.token_hex(8)
    _password_state[username] = {
        "salt": salt,
        "password_hash": _hash_password(password, salt),
        "password_changed": True,
    }
    _save_state()


def _validate_new_password(password: str) -> Optional[str]:
    if not password or len(password) < MIN_PASSWORD_LEN:
        return f"新密码长度不能少于 {MIN_PASSWORD_LEN} 位"
    if len(password) > 32:
        return "新密码长度不能超过 32 位"
    return None


def _normalize_answer(answer: str) -> str:
    return "".join((answer or "").split()).upper()


def _locked_for(username: str) -> int:
    info = _failures.get(username)
    if not info:
        return 0
    remaining = int(info["until"] - time.time())
    if remaining <= 0:
        _failures.pop(username, None)
        return 0
    return remaining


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
                "password_changed": _password_state.get(name, {}).get("password_changed", False),
            }
            for name, cfg in DEMO_ACCOUNTS.items()
        ],
    }


def login(username: str, password: str) -> Dict[str, Any]:
    """Return {ok, token, user, error, retry_after}."""
    name = (username or "").strip()
    cfg = DEMO_ACCOUNTS.get(name)
    locked = _locked_for(name)
    if locked > 0:
        return {"ok": False, "error": f"密码错误次数过多，请 {locked} 秒后再试", "retry_after": locked}
    if not cfg or not _check_password(name, password):
        failures = _failures.setdefault(name, {"count": 0, "until": 0.0})
        failures["count"] += 1
        if failures["count"] >= MAX_FAILURES:
            failures["until"] = time.time() + LOCK_SECONDS
            failures["count"] = 0
            return {"ok": False, "error": f"密码连续错误 {MAX_FAILURES} 次，账号已临时锁定 {LOCK_SECONDS} 秒", "retry_after": LOCK_SECONDS}
        return {"ok": False, "error": "账号或密码错误，请核对后重试"}
    _failures.pop(name, None)
    token = secrets.token_urlsafe(24)
    user = _public_user(name, cfg)
    with _lock:
        _sessions.update(_load_sessions())
        _prune()
        _sessions[token] = {"user": user, "expires_at": time.time() + DEMO_TTL_SECONDS}
        _save_sessions()
    return {"ok": True, "token": token, "user": user}


def reset_challenge(username: str) -> Optional[Dict[str, Any]]:
    name = (username or "").strip()
    cfg = DEMO_ACCOUNTS.get(name)
    if not cfg:
        return None
    return {
        "username": name,
        "display_name": cfg["display_name"],
        "question": cfg["security_question"],
        "hint": cfg["security_hint"],
    }


def reset_password(username: str, answer: str, new_password: str) -> Dict[str, Any]:
    name = (username or "").strip()
    cfg = DEMO_ACCOUNTS.get(name)
    if not cfg:
        return {"ok": False, "error": "账号不存在，请核对后重试"}
    if _normalize_answer(answer) != _normalize_answer(cfg["security_answer"]):
        return {"ok": False, "error": "密保答案不正确，请核对演示提示后重试"}
    err = _validate_new_password(new_password)
    if err:
        return {"ok": False, "error": err}
    with _lock:
        _set_password(name, new_password)
        _failures.pop(name, None)
    return {"ok": True, "message": "密码已重置，请使用新密码登录"}


def change_password(token: Optional[str], old_password: str, new_password: str) -> Dict[str, Any]:
    user = verify(token)
    if not user:
        return {"ok": False, "error": "登录状态已失效，请重新登录"}
    return change_password_for_user(user["username"], old_password, new_password)


def change_password_for_user(name: str, old_password: str, new_password: str) -> Dict[str, Any]:
    if not _check_password(name, old_password):
        return {"ok": False, "error": "当前密码不正确"}
    if _check_password(name, new_password):
        return {"ok": False, "error": "新密码不能与当前密码相同"}
    err = _validate_new_password(new_password)
    if err:
        return {"ok": False, "error": err}
    with _lock:
        _set_password(name, new_password)
    return {"ok": True, "message": "密码已修改，下次登录请使用新密码"}


def verify(token: Optional[str]) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    with _lock:
        _sessions.update(_load_sessions())
        session = _sessions.get(token)
        if not session:
            return None
        if session["expires_at"] < time.time():
            _sessions.pop(token, None)
            _save_sessions()
            return None
        return dict(session["user"])


def logout(token: Optional[str]) -> bool:
    if not token:
        return False
    with _lock:
        _sessions.update(_load_sessions())
        existed = _sessions.pop(token, None) is not None
        if existed:
            _save_sessions()
        return existed


def active_session_count() -> int:
    with _lock:
        _sessions.update(_load_sessions())
        _prune()
        return len(_sessions)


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


def cookie_token(cookie_header: Optional[str]) -> Optional[str]:
    """Parse wb_session from a Cookie header."""
    if not cookie_header:
        return None
    for part in cookie_header.split(";"):
        if "=" not in part:
            continue
        key, value = part.strip().split("=", 1)
        if key.strip() == SESSION_COOKIE and value.strip():
            return value.strip()
    return None


def candidate_tokens(
    authorization: Optional[str] = None,
    cookie_header: Optional[str] = None,
    query_token: Optional[str] = None,
) -> list:
    """Return [(token, via)] candidates in priority order.

    Hosted preview proxies may strip OR overwrite the Authorization header with
    a platform token (e.g. ``sit_...``). Trying every transport and accepting the
    first valid application session makes authentication resilient to both.
    """
    out = []
    for value, via in (
        (cookie_token(cookie_header), "cookie"),
        (query_token.strip() if isinstance(query_token, str) else None, "query"),
        (bearer_token(authorization), "header"),
    ):
        if value and value not in [t for t, _ in out]:
            out.append((value, via))
    return out


def verify_any(candidates: list):
    """Return (user, via) for the first valid candidate, else (None, None)."""
    for token, via in candidates:
        user = verify(token)
        if user:
            return user, via
    return None, None


def extract_token(
    authorization: Optional[str] = None,
    cookie_header: Optional[str] = None,
    query_token: Optional[str] = None,
) -> Optional[str]:
    candidates = candidate_tokens(authorization, cookie_header, query_token)
    return candidates[0][0] if candidates else None
