"""Bounded logging redaction for credentials and authorization material."""

from __future__ import annotations

import logging
import re

_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?i)\b(password|passwd|secret|token|authorization|cookie|"
    r"api[_-]?key|session[_-]?(?:key|token)|signing[_-]?key)\b"
    r"(\s*[:=]\s*)(?:Bearer\s+)?([^\s,;]+)"
)
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_URL_CREDENTIAL = re.compile(r"(?P<scheme>https?://[^:/\s]+:)[^@/\s]+@")
REDACTED = "[REDACTED]"


def redact_log_text(value: str) -> str:
    """Remove common secret forms without changing non-sensitive log structure."""

    redacted = _SENSITIVE_ASSIGNMENT.sub(
        lambda match: f"{match.group(1)}{match.group(2)}{REDACTED}",
        value,
    )
    redacted = _BEARER.sub(f"Bearer {REDACTED}", redacted)
    return _URL_CREDENTIAL.sub(rf"\g<scheme>{REDACTED}@", redacted)


class RedactingLogFilter(logging.Filter):
    """Render one LogRecord, redact it once, and drop unsafe formatting args."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_log_text(record.getMessage())
        record.args = ()
        return True


def install_redacting_log_filter(logger: logging.Logger | None = None) -> None:
    """Install one idempotent filter on the selected or root logger."""

    target = logger or logging.getLogger()
    if any(isinstance(value, RedactingLogFilter) for value in target.filters):
        return
    target.addFilter(RedactingLogFilter())


__all__ = [
    "REDACTED",
    "RedactingLogFilter",
    "install_redacting_log_filter",
    "redact_log_text",
]
