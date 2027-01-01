"""Environment-driven settings for the replenishment platform.

Pattern adapted from fastapi/full-stack-fastapi-template (MIT), simplified to
stay stdlib-only so the five core agents keep zero third-party dependencies.
"""

from __future__ import annotations

import os
import warnings
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parents[1]


def _load_dotenv(path: Path) -> Dict[str, str]:
    """Minimal KEY=VALUE parser; does not override real environment variables."""
    values: Dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            values[key] = value
    return values


def _as_bool(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    project_name: str = "门店补货与库存调拨 · 多智能体系统"
    version: str = "2.0.0"
    environment: str = "development"
    api_v1_str: str = "/api"

    # Storage & logging paths (relative to project root unless absolute)
    data_dir: str = "data"
    logs_dir: str = "logs"
    audit_path: Optional[str] = "logs/audit.jsonl"
    app_log_path: str = "logs/app.jsonl"
    workbench_db: str = "data/workbench.sqlite3"
    kb_db: str = "kb/kb.sqlite3"
    checkpoint_path: str = "data/workflow_checkpoints.jsonl"

    # Security & orchestration
    session_ttl_hours: int = 12
    max_failed_logins: int = 5
    lockout_seconds: int = 30
    fanout_max_workers: int = 4
    agent_timeout_seconds: float = 10.0

    # Observability
    log_level: str = "INFO"
    log_format: str = "json"
    log_to_stdout: bool = False
    cors_origins: str = ""

    @classmethod
    def from_env(
        cls,
        env: Optional[Dict[str, Any]] = None,
        dotenv_path: Optional[Path] = None,
    ) -> "Settings":
        source: Dict[str, Any] = {}
        if dotenv_path is None:
            dotenv_path = ROOT / ".env"
        source.update(_load_dotenv(dotenv_path))
        source.update(os.environ if env is None else env)
        normalized = {str(k).upper(): v for k, v in source.items()}
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            key = f.name.upper()
            if key not in normalized:
                continue
            raw = normalized[key]
            if f.type in (int, "int"):
                kwargs[f.name] = int(raw)
            elif f.type in (float, "float"):
                kwargs[f.name] = float(raw)
            elif f.type in (bool, "bool"):
                kwargs[f.name] = _as_bool(raw)
            elif f.type in (Optional[str], "Optional[str]"):
                kwargs[f.name] = None if str(raw).strip().lower() in {"", "none", "null"} else str(raw)
            else:
                kwargs[f.name] = raw
        settings = cls(**kwargs)
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.environment not in {"development", "testing", "production"}:
            raise ValueError(f"invalid environment: {self.environment}")
        if self.session_ttl_hours <= 0 or self.max_failed_logins <= 0 or self.lockout_seconds <= 0:
            raise ValueError("security settings must be positive")
        if self.fanout_max_workers <= 0 or self.agent_timeout_seconds <= 0:
            raise ValueError("orchestration settings must be positive")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
            raise ValueError(f"invalid log_level: {self.log_level}")
        if self.environment == "production":
            warnings.warn(
                "Demo accounts use public passwords; do not expose this build as production "
                "without replacing server/auth.py DEMO_ACCOUNTS.",
                stacklevel=2,
            )

    def path(self, relative: str) -> Path:
        p = Path(relative)
        return p if p.is_absolute() else ROOT / p

    def as_dict(self) -> Dict[str, Any]:
        return {
            "project_name": self.project_name,
            "version": self.version,
            "environment": self.environment,
            "api_v1_str": self.api_v1_str,
            "data_dir": self.data_dir,
            "logs_dir": self.logs_dir,
            "audit_path": self.audit_path,
            "app_log_path": self.app_log_path,
            "workbench_db": self.workbench_db,
            "kb_db": self.kb_db,
            "checkpoint_path": self.checkpoint_path,
            "session_ttl_hours": self.session_ttl_hours,
            "max_failed_logins": self.max_failed_logins,
            "lockout_seconds": self.lockout_seconds,
            "fanout_max_workers": self.fanout_max_workers,
            "agent_timeout_seconds": self.agent_timeout_seconds,
            "log_level": self.log_level,
            "log_format": self.log_format,
            "log_to_stdout": self.log_to_stdout,
        }


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings.from_env()
    return _settings


def reload_settings(env: Optional[Dict[str, Any]] = None) -> Settings:
    global _settings
    _settings = Settings.from_env(env=env)
    return _settings
