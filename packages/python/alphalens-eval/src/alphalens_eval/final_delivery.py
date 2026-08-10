"""Canonical M23 document-operations acceptance evidence."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

_SHA256_PATTERN = r"^[0-9a-f]{64}$"

M23OperationAction = Literal[
    "VERIFY_PIPELINE",
    "REPARSE",
    "RECHUNK",
    "REEMBED",
    "REINDEX",
    "DELETE",
]
M23OperationStatus = Literal["COMPLETED", "BLOCKED"]
M23ExecutionMode = Literal["api_verify", "explicit_cli"]
M23ArtifactStatus = Literal["VERIFIED", "PUBLISHED"]

_EXPECTED_ACTIONS = frozenset(
    {
        "VERIFY_PIPELINE",
        "REPARSE",
        "RECHUNK",
        "REEMBED",
        "REINDEX",
        "DELETE",
    }
)
_CLI_ACTIONS = frozenset({"REPARSE", "RECHUNK", "REEMBED", "REINDEX"})


class FinalDeliveryAcceptanceError(ValueError):
    """Raised when M23 final-delivery evidence is unavailable."""


class FinalDeliveryAcceptanceIntegrityError(FinalDeliveryAcceptanceError):
    """Raised when canonical M23 evidence is invalid or has drifted."""


class _FinalDeliveryModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class M23OperationOutcome(_FinalDeliveryModel):
    action: M23OperationAction
    operation_id: str = Field(pattern=r"^op_[0-9a-f]{32}$")
    document_id: str = Field(min_length=3, max_length=128)
    status: M23OperationStatus
    stage: Literal["parsing", "chunking", "embedding", "indexed", "failed"]
    execution_mode: M23ExecutionMode
    cli_required: bool
    failure_code: str | None = Field(default=None, max_length=160)
    artifact_status: M23ArtifactStatus | None = None
    artifact_fingerprint: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    idempotency_verified: bool
    arbitrary_execution_enabled: Literal[False]
    runtime_network_access: Literal[False]
    destructive_source_delete_performed: Literal[False]

    @model_validator(mode="after")
    def validate_action_boundary(self) -> M23OperationOutcome:
        if self.action in _CLI_ACTIONS:
            if (
                self.status != "COMPLETED"
                or self.execution_mode != "explicit_cli"
                or not self.cli_required
                or self.artifact_status is None
                or self.artifact_fingerprint is None
                or self.failure_code is not None
            ):
                raise ValueError("M23 CLI operation outcome is incomplete")
        elif self.action == "VERIFY_PIPELINE":
            if (
                self.status != "COMPLETED"
                or self.execution_mode != "api_verify"
                or self.cli_required
                or self.failure_code is not None
                or self.artifact_status is not None
                or self.artifact_fingerprint is not None
            ):
                raise ValueError("M23 verify outcome conflicts with API-only semantics")
        elif (
            self.status != "BLOCKED"
            or self.execution_mode != "explicit_cli"
            or self.cli_required
            or self.failure_code != "immutable_corpus_delete_denied"
            or self.artifact_status is not None
            or self.artifact_fingerprint is not None
        ):
            raise ValueError("M23 delete outcome must be blocked without execution")
        if not self.idempotency_verified:
            raise ValueError("Every M23 operation path must prove idempotency")
        return self


class M23OperationsAcceptanceReport(_FinalDeliveryModel):
    schema_version: Literal["1.0"]
    report_id: Literal["m23_document_operations_acceptance"]
    report_version: Literal["m23_document_operations_acceptance_v1"]
    status: Literal["M23_DOCUMENT_OPERATIONS_ACCEPTED"]
    executed_on: date
    git_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    corpus_fingerprint: str = Field(pattern=_SHA256_PATTERN)
    selected_document_id: str = Field(min_length=3, max_length=128)
    total_document_count: Literal[123]
    boundary_status: Literal["DOCUMENT_OPERATIONS_BOUNDARY_READY"]
    guest_read_status: Literal[403]
    missing_csrf_status: Literal[403]
    arbitrary_field_status: Literal[422]
    operations: tuple[M23OperationOutcome, ...] = Field(min_length=6, max_length=6)
    all_operations_accepted: Literal[True]
    arbitrary_execution_enabled: Literal[False]
    runtime_network_access: Literal[False]
    immutable_source_delete_allowed: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> M23OperationsAcceptanceReport:
        counts = Counter(value.action for value in self.operations)
        if frozenset(counts) != _EXPECTED_ACTIONS or any(
            count != 1 for count in counts.values()
        ):
            raise ValueError("M23 operation actions must appear exactly once")
        if any(value.document_id != self.selected_document_id for value in self.operations):
            raise ValueError("M23 operation document identity has drifted")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_m23_operations_report_bytes(self)).hexdigest()


def load_m23_operations_report(path: Path) -> M23OperationsAcceptanceReport:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise FinalDeliveryAcceptanceError(
            f"M23 operations acceptance Report {resolved} does not exist."
        )
    try:
        return parse_m23_operations_report_bytes(resolved.read_bytes())
    except OSError as error:
        raise FinalDeliveryAcceptanceError(
            f"M23 operations acceptance Report {resolved} cannot be read."
        ) from error


def parse_m23_operations_report_bytes(
    payload: bytes,
) -> M23OperationsAcceptanceReport:
    return _parse_canonical_model(
        payload,
        M23OperationsAcceptanceReport,
        canonical_m23_operations_report_bytes,
    )


def canonical_m23_operations_report_bytes(
    report: M23OperationsAcceptanceReport,
) -> bytes:
    return (
        json.dumps(
            report.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _parse_canonical_model[ModelT: BaseModel](
    payload: bytes,
    model_type: type[ModelT],
    serializer: Callable[[ModelT], bytes],
) -> ModelT:
    try:
        model = model_type.model_validate_json(payload)
    except ValidationError as error:
        raise FinalDeliveryAcceptanceIntegrityError(
            "M23 operations acceptance Report does not satisfy schema 1.0."
        ) from error
    if serializer(model) != payload:
        raise FinalDeliveryAcceptanceIntegrityError(
            "M23 operations acceptance Report bytes are not canonical."
        )
    return model
