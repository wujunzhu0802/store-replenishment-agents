"""Structured logging, correlation context and in-process metrics.

Pattern adapted from hynek/structlog (MIT/Apache-2.0): bound context via
contextvars and JSON event dictionaries, implemented on the stdlib only.
"""

from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional

from core.config import get_settings

_context: ContextVar[Dict[str, Any]] = ContextVar("replenish_log_context", default={})
_levels = {"DEBUG": 10, "INFO": 20, "WARNING": 30, "ERROR": 40}
_lock = threading.Lock()
_metrics: Dict[str, Any] = {"counters": {}, "timings": {}}
_started = time.monotonic()


def new_correlation_id() -> str:
    return uuid.uuid4().hex[:12]


def bind_context(**fields: Any) -> Any:
    """Merge fields into the current context; returns a reset token."""
    merged = dict(_context.get())
    merged.update({k: v for k, v in fields.items() if v is not None})
    return _context.set(merged)


def reset_context(token: Any) -> None:
    _context.reset(token)


@contextmanager
def correlation_context(**fields: Any) -> Iterator[Dict[str, Any]]:
    token = bind_context(**fields)
    try:
        yield dict(_context.get())
    finally:
        reset_context(token)


def bound_context() -> Dict[str, Any]:
    return dict(_context.get())


def counter(name: str, value: int = 1) -> None:
    with _lock:
        _metrics["counters"][name] = _metrics["counters"].get(name, 0) + value


def timing(name: str, duration_ms: float) -> None:
    with _lock:
        bucket = _metrics["timings"].setdefault(name, [])
        bucket.append(round(float(duration_ms), 2))
        if len(bucket) > 200:
            del bucket[:-200]


@contextmanager
def timed(name: str) -> Iterator[None]:
    started = time.perf_counter()
    try:
        yield
    finally:
        timing(name, (time.perf_counter() - started) * 1000)


def metrics_snapshot() -> Dict[str, Any]:
    with _lock:
        timings_out: Dict[str, Dict[str, Any]] = {}
        for name, values in _metrics["timings"].items():
            ordered = sorted(values)
            timings_out[name] = {
                "count": len(ordered),
                "avg_ms": round(sum(ordered) / len(ordered), 2),
                "p95_ms": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))],
                "max_ms": ordered[-1],
            }
        return {
            "uptime_seconds": round(time.monotonic() - _started, 2),
            "counters": dict(_metrics["counters"]),
            "timings": timings_out,
        }


def reset_metrics() -> None:
    with _lock:
        _metrics["counters"].clear()
        _metrics["timings"].clear()


class StructuredLogger:
    def __init__(self, name: str) -> None:
        self.name = name

    def log(self, event: str, level: str = "INFO", **fields: Any) -> Dict[str, Any]:
        settings = get_settings()
        if _levels.get(level, 20) < _levels.get(settings.log_level, 20):
            return {}
        record: Dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "level": level,
            "logger": self.name,
            "event": event,
        }
        record.update(bound_context())
        record.update(fields)
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":"), default=str)
        if settings.app_log_path:
            path = settings.path(settings.app_log_path)
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                with _lock:
                    with path.open("a", encoding="utf-8") as fh:
                        fh.write(line + "\n")
            except OSError:
                pass
        if settings.log_to_stdout:
            print(line, file=sys.stdout, flush=True)
        return record

    def debug(self, event: str, **fields: Any) -> Dict[str, Any]:
        return self.log(event, "DEBUG", **fields)

    def info(self, event: str, **fields: Any) -> Dict[str, Any]:
        return self.log(event, "INFO", **fields)

    def warning(self, event: str, **fields: Any) -> Dict[str, Any]:
        return self.log(event, "WARNING", **fields)

    def error(self, event: str, **fields: Any) -> Dict[str, Any]:
        return self.log(event, "ERROR", **fields)


_loggers: Dict[str, StructuredLogger] = {}


def get_logger(name: str = "app") -> StructuredLogger:
    if name not in _loggers:
        _loggers[name] = StructuredLogger(name)
    return _loggers[name]
