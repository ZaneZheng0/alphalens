from __future__ import annotations

import logging

from alphalens_api.security.redaction import (
    REDACTED,
    RedactingLogFilter,
    install_redacting_log_filter,
    redact_log_text,
)


def test_redact_log_text_removes_common_secret_forms() -> None:
    value = redact_log_text(
        "password=alpha Authorization: Bearer token-value "
        "url=https://reader:database-secret@postgres:5432/alphalens"
    )

    assert "password=alpha" not in value
    assert "token-value" not in value
    assert "database-secret" not in value
    assert value.count(REDACTED) == 3


def test_redacting_filter_formats_before_redaction_and_installs_once() -> None:
    logger = logging.getLogger("alphalens-redaction-test")
    logger.filters.clear()
    install_redacting_log_filter(logger)
    install_redacting_log_filter(logger)

    record = logging.LogRecord(
        name=logger.name,
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="session_token=%s",
        args=("local-session-secret",),
        exc_info=None,
    )

    assert len(logger.filters) == 1
    assert isinstance(logger.filters[0], RedactingLogFilter)
    assert logger.filters[0].filter(record) is True
    assert record.getMessage() == f"session_token={REDACTED}"
