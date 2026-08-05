"""Correction-aware temporal contracts and deterministic As-Of resolution."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.chunks import ChunkSet, canonical_chunk_set_bytes
from alphalens_core.documents import (
    DocumentIR,
    DocumentManifest,
    NormalizedRect,
    canonical_document_ir_bytes,
)
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN

CORRECTION_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,159}$"
BLOCK_ID_PATTERN = r"^block_[a-z0-9][a-z0-9_-]{2,127}_p[0-9]{4}_b[0-9]{4}$"
CHUNK_ID_PATTERN = r"^chunk_[0-9a-f]{32}$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"

VersionStatus = Literal[
    "APPLICABLE",
    "PARTIALLY_CORRECTED",
    "SUPERSEDED",
    "CORRECTION",
    "CONFLICTED",
    "UNKNOWN",
]
CorrectionRelationType = Literal[
    "CORRECTS",
    "SUPERSEDES",
    "SUPPLEMENTS",
    "CANCELS",
    "REFERENCES",
]
CorrectionRelationScope = Literal["FIELD_LEVEL", "DOCUMENT_LEVEL"]
CorrectionDocumentRole = Literal["ORIGINAL", "CORRECTION", "SUPPLEMENT"]
CorrectionResolutionStatus = Literal[
    "RESOLVED",
    "NO_DOCUMENT",
    "CONFLICTED",
]
CorrectionAvailability = Literal["AVAILABLE", "NOT_YET_AVAILABLE"]


class CorrectionTemporalError(ValueError):
    """Base error for correction-aware temporal artifacts."""


class CorrectionTemporalIntegrityError(CorrectionTemporalError):
    """Raised when correction artifacts or relations cannot be trusted."""


class CorrectionUnknownFieldError(CorrectionTemporalError):
    """Raised when a query requests a field outside the frozen accepted set."""


class CorrectionTemporalModel(BaseModel):
    """Base model for immutable strict correction-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class CorrectionEvidenceLocator(CorrectionTemporalModel):
    """One server-owned source locator backed by DocumentIR and ChunkSet."""

    evidence_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    chunk_ids: tuple[str, ...] = Field(min_length=1)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    section_path: tuple[str, ...]
    bbox: tuple[NormalizedRect, ...] = Field(min_length=1)
    quote: str = Field(min_length=8, max_length=5000)

    @model_validator(mode="after")
    def validate_locator(self) -> CorrectionEvidenceLocator:
        if self.page_index + 1 != self.page_number:
            raise ValueError("Evidence page index and page number must agree")
        if not self.block_id.startswith(f"block_{self.document_id}_"):
            raise ValueError("Evidence Block must belong to its document")
        if len(self.chunk_ids) != len(set(self.chunk_ids)):
            raise ValueError("Evidence Chunk IDs must be unique")
        if any(re.fullmatch(CHUNK_ID_PATTERN, value) is None for value in self.chunk_ids):
            raise ValueError("Evidence Chunk IDs are invalid")
        return self


class CorrectionDocument(CorrectionTemporalModel):
    """One immutable document participating in a correction chain."""

    manifest_file_name: str = Field(min_length=3, max_length=200)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=8, max_length=500)
    document_type: str = Field(min_length=1, max_length=80)
    report_period: str = Field(min_length=4, max_length=80)
    published_date: date
    role: CorrectionDocumentRole
    source_sha256: str = Field(pattern=SHA256_PATTERN)
    document_ir_sha256: str = Field(pattern=SHA256_PATTERN)
    chunk_set_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_document(self) -> CorrectionDocument:
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("Correction company_code must be uppercase")
        if not self.manifest_file_name.endswith(".json"):
            raise ValueError("Correction manifest filename must end in .json")
        return self


class CorrectionRelation(CorrectionTemporalModel):
    """One directional relation from a newer source to an older target."""

    relation_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    relation_type: CorrectionRelationType
    scope: CorrectionRelationScope
    source_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    target_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    effective_at: datetime
    evidence_ids: tuple[str, ...] = Field(min_length=1)
    rationale: str = Field(min_length=20, max_length=1200)

    @model_validator(mode="after")
    def validate_relation(self) -> CorrectionRelation:
        if self.source_document_id == self.target_document_id:
            raise ValueError("Correction relation cannot be a self-loop")
        if self.effective_at.tzinfo is None or self.effective_at.utcoffset() is None:
            raise ValueError("Correction relation effective_at requires a timezone")
        if len(self.evidence_ids) != len(set(self.evidence_ids)):
            raise ValueError("Correction relation Evidence IDs must be unique")
        if self.relation_type == "SUPERSEDES" and self.scope != "DOCUMENT_LEVEL":
            raise ValueError("SUPERSEDES must use DOCUMENT_LEVEL scope")
        if self.relation_type == "CORRECTS" and self.scope != "FIELD_LEVEL":
            raise ValueError("CORRECTS must use FIELD_LEVEL scope")
        return self


class CorrectionItem(CorrectionTemporalModel):
    """One manually audited field-level old/new value correction."""

    correction_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    relation_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    field_path: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,240}$")
    field_label: str = Field(min_length=3, max_length=240)
    report_period: str = Field(min_length=4, max_length=80)
    unit: str = Field(min_length=1, max_length=80)
    old_value: Decimal
    new_value: Decimal
    adjustment: Decimal
    effective_at: datetime
    old_evidence_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    new_evidence_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    rationale: str = Field(min_length=20, max_length=1200)

    @model_validator(mode="after")
    def validate_item(self) -> CorrectionItem:
        if self.effective_at.tzinfo is None or self.effective_at.utcoffset() is None:
            raise ValueError("CorrectionItem effective_at requires a timezone")
        if self.new_value - self.old_value != self.adjustment:
            raise ValueError("CorrectionItem adjustment must equal new minus old")
        if self.old_evidence_id == self.new_evidence_id:
            raise ValueError("CorrectionItem old/new Evidence must differ")
        return self


class UnchangedField(CorrectionTemporalModel):
    """One original field intentionally outside the correction scope."""

    field_path: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,240}$")
    field_label: str = Field(min_length=3, max_length=240)
    report_period: str = Field(min_length=4, max_length=80)
    unit: str = Field(min_length=1, max_length=80)
    value: Decimal
    evidence_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    rationale: str = Field(min_length=20, max_length=800)


class CorrectionFieldAlias(CorrectionTemporalModel):
    """Deterministic query aliases for one accepted field."""

    field_path: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,240}$")
    aliases: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_aliases(self) -> CorrectionFieldAlias:
        normalized = tuple(value.strip().casefold() for value in self.aliases)
        if any(not value for value in normalized):
            raise ValueError("Correction aliases cannot be empty")
        if len(normalized) != len(set(normalized)):
            raise ValueError("Correction aliases must be unique")
        return self


class CorrectionCorpus(CorrectionTemporalModel):
    """Canonical real-source correction chain and stable field labels."""

    schema_version: Literal["1.0"]
    corpus_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    corpus_version: str = Field(pattern=CORRECTION_ID_PATTERN)
    frozen_on: date
    company_code: str = Field(min_length=1, max_length=32)
    event_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    event_type: Literal["financial_statement_correction"]
    report_period: str = Field(min_length=4, max_length=80)
    documents: tuple[CorrectionDocument, ...] = Field(min_length=2)
    evidence: tuple[CorrectionEvidenceLocator, ...] = Field(min_length=2)
    relations: tuple[CorrectionRelation, ...] = Field(min_length=1)
    correction_items: tuple[CorrectionItem, ...] = Field(min_length=1)
    unchanged_fields: tuple[UnchangedField, ...] = Field(min_length=1)
    field_aliases: tuple[CorrectionFieldAlias, ...] = Field(min_length=1)
    conflict_policy: Literal["NO_SILENT_MERGE_LATEST_EXPLICIT_V1"]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_corpus(self) -> CorrectionCorpus:
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("Correction corpus company_code must be uppercase")
        document_ids = [value.document_id for value in self.documents]
        evidence_ids = [value.evidence_id for value in self.evidence]
        relation_ids = [value.relation_id for value in self.relations]
        correction_ids = [value.correction_id for value in self.correction_items]
        field_paths = [value.field_path for value in self.field_aliases]
        for label, values in (
            ("document", document_ids),
            ("Evidence", evidence_ids),
            ("relation", relation_ids),
            ("correction", correction_ids),
            ("field alias", field_paths),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"Correction corpus {label} identities must be unique")
        originals = [value for value in self.documents if value.role == "ORIGINAL"]
        corrections = [value for value in self.documents if value.role == "CORRECTION"]
        if len(originals) != 1 or not corrections:
            raise ValueError("Correction corpus requires one original and a correction")
        if any(value.company_code != self.company_code for value in self.documents):
            raise ValueError("Correction corpus crosses company boundaries")
        if any(value.report_period != self.report_period for value in self.correction_items):
            raise ValueError("CorrectionItem report period conflicts with corpus")

        document_by_id = {value.document_id: value for value in self.documents}
        evidence_by_id = {value.evidence_id: value for value in self.evidence}
        relation_by_id = {value.relation_id: value for value in self.relations}
        known_documents = set(document_ids)
        known_evidence = set(evidence_ids)
        for locator in self.evidence:
            if locator.document_id not in known_documents:
                raise ValueError("Correction Evidence references an unknown document")
        for relation in self.relations:
            if {
                relation.source_document_id,
                relation.target_document_id,
            } - known_documents:
                raise ValueError("Correction relation references an unknown document")
            if set(relation.evidence_ids) - known_evidence:
                raise ValueError("Correction relation references unknown Evidence")
            source = document_by_id[relation.source_document_id]
            target = document_by_id[relation.target_document_id]
            if source.published_date < target.published_date:
                raise ValueError("Correction relation source predates target")
            if relation.effective_at.date() < source.published_date:
                raise ValueError("Correction relation is effective before source publication")
            if any(
                evidence_by_id[evidence_id].document_id != source.document_id
                for evidence_id in relation.evidence_ids
            ):
                raise ValueError("Relation Evidence must belong to its source document")

        correction_paths: set[str] = set()
        for item in self.correction_items:
            relation = relation_by_id.get(item.relation_id)
            if relation is None or relation.relation_type not in {
                "CORRECTS",
                "SUPERSEDES",
            }:
                raise ValueError(
                    "CorrectionItem requires a CORRECTS or SUPERSEDES relation"
                )
            if item.effective_at != relation.effective_at:
                raise ValueError("CorrectionItem effective time must match relation")
            old_locator = evidence_by_id.get(item.old_evidence_id)
            new_locator = evidence_by_id.get(item.new_evidence_id)
            if old_locator is None or new_locator is None:
                raise ValueError("CorrectionItem references unknown Evidence")
            if old_locator.document_id != relation.target_document_id:
                raise ValueError("CorrectionItem old Evidence must belong to target")
            if new_locator.document_id != relation.source_document_id:
                raise ValueError("CorrectionItem new Evidence must belong to source")
            correction_paths.add(item.field_path)

        unchanged_paths = {value.field_path for value in self.unchanged_fields}
        if correction_paths & unchanged_paths:
            raise ValueError("A field cannot be both corrected and unchanged")
        if any(value.evidence_id not in known_evidence for value in self.unchanged_fields):
            raise ValueError("Unchanged field references unknown Evidence")
        accepted_paths = correction_paths | unchanged_paths
        if set(field_paths) != accepted_paths:
            raise ValueError("Field aliases must cover exactly all accepted fields")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_correction_corpus_bytes(self)).hexdigest()


class CorrectionResolutionConfig(CorrectionTemporalModel):
    """Frozen routing and resolution policy layered over one correction corpus."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=CORRECTION_ID_PATTERN)
    corpus_id: str = Field(pattern=CORRECTION_ID_PATTERN)
    corpus_version: str = Field(pattern=CORRECTION_ID_PATTERN)
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    supported_company_codes: tuple[str, ...] = Field(min_length=1)
    supported_report_periods: tuple[str, ...] = Field(min_length=1)
    default_field_path: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,240}$")
    allowed_relation_types: tuple[CorrectionRelationType, ...] = Field(min_length=1)
    require_explicit_as_of: Literal[True]
    no_silent_merge: Literal[True]
    maximum_documents: int = Field(ge=2, le=20)
    deterministic_field_router: Literal[True]
    answer_model_enabled: Literal[False]
    production_approved: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_config(self) -> CorrectionResolutionConfig:
        if tuple(value.upper() for value in self.supported_company_codes) != (
            self.supported_company_codes
        ):
            raise ValueError("Correction config company codes must be uppercase")
        if len(self.supported_company_codes) != len(set(self.supported_company_codes)):
            raise ValueError("Correction config company codes must be unique")
        if len(self.allowed_relation_types) != len(set(self.allowed_relation_types)):
            raise ValueError("Correction relation types must be unique")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_correction_config_bytes(self)).hexdigest()


class CorrectionDocumentState(CorrectionTemporalModel):
    """One document's availability and effective version status at As-Of."""

    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    title: str
    document_type: str
    report_period: str
    published_date: date
    role: CorrectionDocumentRole
    availability: CorrectionAvailability
    version_status: VersionStatus
    contains_field_correction: bool


class CorrectionConflictCandidate(CorrectionTemporalModel):
    """One incompatible value candidate retained for conflict disclosure."""

    correction_id: str
    value: Decimal
    document_id: str
    evidence_id: str
    effective_at: datetime


class CorrectionResolution(CorrectionTemporalModel):
    """Deterministic correction-aware state for one field and As-Of date."""

    schema_version: Literal["1.0"]
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    status: CorrectionResolutionStatus
    company_code: str
    event_id: str
    report_period: str
    field_path: str
    field_label: str
    unit: str
    requested_as_of: date
    available_document_ids: tuple[str, ...]
    excluded_future_document_ids: tuple[str, ...]
    document_states: tuple[CorrectionDocumentState, ...]
    applied_relation_ids: tuple[str, ...]
    relation_types_applied: tuple[CorrectionRelationType, ...]
    old_value: Decimal | None
    effective_value: Decimal | None
    adjustment: Decimal | None
    old_evidence_id: str | None
    effective_evidence_id: str | None
    correction_ids_applied: tuple[str, ...]
    conflicts: tuple[CorrectionConflictCandidate, ...]
    preserved_unchanged_fields: tuple[UnchangedField, ...]
    field_level_correction_applied: bool
    document_level_supersession_applied: bool
    no_silent_merge: Literal[True]
    rationale: str
    assumptions: tuple[str, ...]


class CorrectionArtifactValidation(CorrectionTemporalModel):
    """Exact source/DocumentIR/ChunkSet/locator validation summary."""

    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    document_count: int = Field(ge=2)
    evidence_count: int = Field(ge=2)
    source_manifests_verified: Literal[True]
    document_ir_hashes_verified: Literal[True]
    chunk_set_hashes_verified: Literal[True]
    evidence_blocks_verified: Literal[True]
    evidence_quotes_verified: Literal[True]
    evidence_bboxes_verified: Literal[True]
    evidence_chunk_coverage_verified: Literal[True]
    correction_values_verified: Literal[True]
    unchanged_values_verified: Literal[True]


def canonical_correction_corpus_bytes(corpus: CorrectionCorpus) -> bytes:
    """Serialize a correction corpus into canonical UTF-8 JSON."""

    payload = json.dumps(
        corpus.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_correction_config_bytes(
    config: CorrectionResolutionConfig,
) -> bytes:
    """Serialize the correction policy into canonical UTF-8 JSON."""

    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_correction_resolution_bytes(
    resolution: CorrectionResolution,
) -> bytes:
    """Serialize one resolution for deterministic Eval and replay."""

    payload = json.dumps(
        resolution.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def load_correction_corpus(path: Path) -> CorrectionCorpus:
    """Load and canonical-byte validate one committed correction corpus."""

    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise CorrectionTemporalError(f"Correction corpus {resolved} does not exist")
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise CorrectionTemporalError(f"Correction corpus {resolved} cannot be read") from error
    try:
        corpus = CorrectionCorpus.model_validate_json(payload)
    except ValidationError as error:
        raise CorrectionTemporalIntegrityError(
            "Correction corpus does not satisfy schema 1.0"
        ) from error
    if canonical_correction_corpus_bytes(corpus) != payload:
        raise CorrectionTemporalIntegrityError(
            "Correction corpus JSON is valid but not canonical"
        )
    return corpus


def load_correction_config(path: Path) -> CorrectionResolutionConfig:
    """Load and canonical-byte validate one committed correction policy."""

    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise CorrectionTemporalError(f"Correction config {resolved} does not exist")
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise CorrectionTemporalError(f"Correction config {resolved} cannot be read") from error
    try:
        config = CorrectionResolutionConfig.model_validate_json(payload)
    except ValidationError as error:
        raise CorrectionTemporalIntegrityError(
            "Correction config does not satisfy schema 1.0"
        ) from error
    if canonical_correction_config_bytes(config) != payload:
        raise CorrectionTemporalIntegrityError(
            "Correction config JSON is valid but not canonical"
        )
    return config


def validate_correction_corpus_artifacts(
    corpus: CorrectionCorpus,
    *,
    manifests: dict[str, DocumentManifest],
    document_irs: dict[str, DocumentIR],
    chunk_sets: dict[str, ChunkSet],
) -> CorrectionArtifactValidation:
    """Cross-verify every committed correction locator against real artifacts."""

    expected_documents = {value.document_id for value in corpus.documents}
    if set(document_irs) != expected_documents or set(chunk_sets) != expected_documents:
        raise CorrectionTemporalIntegrityError(
            "Correction artifact document sets do not match the corpus"
        )
    if set(manifests) != {value.manifest_file_name for value in corpus.documents}:
        raise CorrectionTemporalIntegrityError(
            "Correction Manifest filenames do not match the corpus"
        )
    for document in corpus.documents:
        manifest = manifests[document.manifest_file_name]
        source = manifest.document
        document_ir = document_irs[document.document_id]
        chunk_set = chunk_sets[document.document_id]
        if (
            source.document_id != document.document_id
            or source.company_code != document.company_code
            or source.title != document.title
            or source.document_type != document.document_type
            or source.report_period != document.report_period
            or source.published_date != document.published_date
            or source.source.expected_sha256 != document.source_sha256
        ):
            raise CorrectionTemporalIntegrityError(
                f"Correction Manifest conflicts for {document.document_id}"
            )
        if (
            document_ir.document_id != document.document_id
            or document_ir.source_hash != document.source_sha256
            or hashlib.sha256(canonical_document_ir_bytes(document_ir)).hexdigest()
            != document.document_ir_sha256
        ):
            raise CorrectionTemporalIntegrityError(
                f"Correction DocumentIR conflicts for {document.document_id}"
            )
        if (
            chunk_set.document_id != document.document_id
            or chunk_set.source_hash != document.source_sha256
            or chunk_set.document_ir_hash != document.document_ir_sha256
            or hashlib.sha256(canonical_chunk_set_bytes(chunk_set)).hexdigest()
            != document.chunk_set_sha256
        ):
            raise CorrectionTemporalIntegrityError(
                f"Correction ChunkSet conflicts for {document.document_id}"
            )

    for locator in corpus.evidence:
        document_ir = document_irs[locator.document_id]
        chunk_set = chunk_sets[locator.document_id]
        if locator.page_index >= len(document_ir.pages):
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence page is unavailable: {locator.evidence_id}"
            )
        page = document_ir.pages[locator.page_index]
        if page.page_number != locator.page_number:
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence page identity conflicts: {locator.evidence_id}"
            )
        block = next(
            (value for value in page.blocks if value.block_id == locator.block_id),
            None,
        )
        if block is None or block.text is None:
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence Block is unavailable: {locator.evidence_id}"
            )
        if block.text != locator.quote:
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence quote conflicts: {locator.evidence_id}"
            )
        if locator.bbox != (block.bbox,):
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence BBox conflicts: {locator.evidence_id}"
            )
        child_ids = tuple(
            value.chunk_id
            for value in chunk_set.children
            if any(span.block_id == locator.block_id for span in value.source_spans)
        )
        if child_ids != locator.chunk_ids:
            raise CorrectionTemporalIntegrityError(
                f"Correction Evidence Chunk coverage conflicts: {locator.evidence_id}"
            )
    evidence_by_id = {value.evidence_id: value for value in corpus.evidence}
    for item in corpus.correction_items:
        old_quote = evidence_by_id[item.old_evidence_id].quote
        new_quote = evidence_by_id[item.new_evidence_id].quote
        if not _decimal_appears(item.old_value, old_quote):
            raise CorrectionTemporalIntegrityError(
                f"Correction old value conflicts with Evidence: {item.correction_id}"
            )
        if not _decimal_appears(item.new_value, new_quote):
            raise CorrectionTemporalIntegrityError(
                f"Correction new value conflicts with Evidence: {item.correction_id}"
            )
        if not _decimal_appears(item.adjustment, new_quote):
            raise CorrectionTemporalIntegrityError(
                f"Correction adjustment conflicts with Evidence: {item.correction_id}"
            )
    for field in corpus.unchanged_fields:
        if not _decimal_appears(
            field.value,
            evidence_by_id[field.evidence_id].quote,
        ):
            raise CorrectionTemporalIntegrityError(
                f"Unchanged value conflicts with Evidence: {field.field_path}"
            )
    return CorrectionArtifactValidation(
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        document_count=len(corpus.documents),
        evidence_count=len(corpus.evidence),
        source_manifests_verified=True,
        document_ir_hashes_verified=True,
        chunk_set_hashes_verified=True,
        evidence_blocks_verified=True,
        evidence_quotes_verified=True,
        evidence_bboxes_verified=True,
        evidence_chunk_coverage_verified=True,
        correction_values_verified=True,
        unchanged_values_verified=True,
    )


def resolve_correction_as_of(
    corpus: CorrectionCorpus,
    *,
    as_of: date,
    field_path: str,
) -> CorrectionResolution:
    """Resolve one accepted field without future leakage or silent merging."""

    aliases = {value.field_path for value in corpus.field_aliases}
    if field_path not in aliases:
        raise CorrectionUnknownFieldError(
            f"Field {field_path!r} is outside the frozen correction set"
        )
    ordered_documents = tuple(
        sorted(corpus.documents, key=lambda value: (value.published_date, value.document_id))
    )
    available = tuple(value for value in ordered_documents if value.published_date <= as_of)
    future = tuple(value for value in ordered_documents if value.published_date > as_of)
    original = next(value for value in ordered_documents if value.role == "ORIGINAL")
    preserved = tuple(
        value
        for value in corpus.unchanged_fields
        if _evidence_document(corpus, value.evidence_id).published_date <= as_of
    )
    if not available:
        return _resolution(
            corpus,
            as_of=as_of,
            field_path=field_path,
            status="NO_DOCUMENT",
            ordered_documents=ordered_documents,
            available=available,
            future=future,
            document_statuses={},
            applied_relations=(),
            old_value=None,
            effective_value=None,
            adjustment=None,
            old_evidence_id=None,
            effective_evidence_id=None,
            correction_ids=(),
            conflicts=(),
            preserved=preserved,
            rationale="No source document was published by the requested As-Of date.",
        )

    available_ids = {value.document_id for value in available}
    applied_relations = tuple(
        value
        for value in corpus.relations
        if value.effective_at.date() <= as_of
        and value.source_document_id in available_ids
        and value.target_document_id in available_ids
    )
    document_statuses: dict[str, VersionStatus] = {
        value.document_id: (
            "CORRECTION"
            if value.role == "CORRECTION"
            else "APPLICABLE"
        )
        for value in available
    }
    for relation in applied_relations:
        if relation.relation_type == "CORRECTS" and relation.scope == "FIELD_LEVEL":
            document_statuses[relation.target_document_id] = "PARTIALLY_CORRECTED"
            document_statuses[relation.source_document_id] = "CORRECTION"
        elif relation.relation_type in {"SUPERSEDES", "CANCELS"}:
            document_statuses[relation.target_document_id] = "SUPERSEDED"

    unchanged = next(
        (value for value in corpus.unchanged_fields if value.field_path == field_path),
        None,
    )
    if unchanged is not None:
        evidence_document = _evidence_document(corpus, unchanged.evidence_id)
        if evidence_document.document_id not in available_ids:
            return _resolution(
                corpus,
                as_of=as_of,
                field_path=field_path,
                status="NO_DOCUMENT",
                ordered_documents=ordered_documents,
                available=available,
                future=future,
                document_statuses=document_statuses,
                applied_relations=applied_relations,
                old_value=None,
                effective_value=None,
                adjustment=None,
                old_evidence_id=None,
                effective_evidence_id=None,
                correction_ids=(),
                conflicts=(),
                preserved=preserved,
                rationale="The unchanged-field source was not available at As-Of.",
            )
        return _resolution(
            corpus,
            as_of=as_of,
            field_path=field_path,
            status="RESOLVED",
            ordered_documents=ordered_documents,
            available=available,
            future=future,
            document_statuses=document_statuses,
            applied_relations=applied_relations,
            old_value=unchanged.value,
            effective_value=unchanged.value,
            adjustment=Decimal("0"),
            old_evidence_id=unchanged.evidence_id,
            effective_evidence_id=unchanged.evidence_id,
            correction_ids=(),
            conflicts=(),
            preserved=preserved,
            rationale=unchanged.rationale,
        )

    candidates = tuple(
        value
        for value in corpus.correction_items
        if value.field_path == field_path
        and value.effective_at.date() <= as_of
        and _relation(corpus, value.relation_id).source_document_id in available_ids
        and _relation(corpus, value.relation_id).target_document_id in available_ids
    )
    original_item = next(
        value
        for value in corpus.correction_items
        if value.field_path == field_path
    )
    if not candidates:
        return _resolution(
            corpus,
            as_of=as_of,
            field_path=field_path,
            status="RESOLVED",
            ordered_documents=ordered_documents,
            available=available,
            future=future,
            document_statuses=document_statuses,
            applied_relations=applied_relations,
            old_value=original_item.old_value,
            effective_value=original_item.old_value,
            adjustment=Decimal("0"),
            old_evidence_id=original_item.old_evidence_id,
            effective_evidence_id=original_item.old_evidence_id,
            correction_ids=(),
            conflicts=(),
            preserved=preserved,
            rationale=(
                "The original value remains effective because no correction was "
                "published by the requested As-Of date."
            ),
        )

    latest_effective_at = max(value.effective_at for value in candidates)
    latest = tuple(value for value in candidates if value.effective_at == latest_effective_at)
    values = {value.new_value for value in latest}
    if len(values) > 1:
        conflicts = tuple(
            CorrectionConflictCandidate(
                correction_id=value.correction_id,
                value=value.new_value,
                document_id=_relation(corpus, value.relation_id).source_document_id,
                evidence_id=value.new_evidence_id,
                effective_at=value.effective_at,
            )
            for value in sorted(latest, key=lambda item: item.correction_id)
        )
        for conflict in conflicts:
            document_statuses[conflict.document_id] = "CONFLICTED"
        document_statuses[original.document_id] = "CONFLICTED"
        return _resolution(
            corpus,
            as_of=as_of,
            field_path=field_path,
            status="CONFLICTED",
            ordered_documents=ordered_documents,
            available=available,
            future=future,
            document_statuses=document_statuses,
            applied_relations=applied_relations,
            old_value=original_item.old_value,
            effective_value=None,
            adjustment=None,
            old_evidence_id=original_item.old_evidence_id,
            effective_evidence_id=None,
            correction_ids=tuple(value.correction_id for value in latest),
            conflicts=conflicts,
            preserved=preserved,
            rationale=(
                "Multiple equally applicable correction values conflict; no value "
                "is adopted by array order or source order."
            ),
        )

    selected = min(latest, key=lambda value: value.correction_id)
    selected_relation = _relation(corpus, selected.relation_id)
    if selected_relation.scope == "FIELD_LEVEL":
        document_statuses[selected_relation.target_document_id] = "PARTIALLY_CORRECTED"
    else:
        document_statuses[selected_relation.target_document_id] = "SUPERSEDED"
    document_statuses[selected_relation.source_document_id] = "CORRECTION"
    return _resolution(
        corpus,
        as_of=as_of,
        field_path=field_path,
        status="RESOLVED",
        ordered_documents=ordered_documents,
        available=available,
        future=future,
        document_statuses=document_statuses,
        applied_relations=applied_relations,
        old_value=selected.old_value,
        effective_value=selected.new_value,
        adjustment=selected.adjustment,
        old_evidence_id=selected.old_evidence_id,
        effective_evidence_id=selected.new_evidence_id,
        correction_ids=tuple(value.correction_id for value in candidates),
        conflicts=(),
        preserved=preserved,
        rationale=selected.rationale,
    )


def _resolution(
    corpus: CorrectionCorpus,
    *,
    as_of: date,
    field_path: str,
    status: CorrectionResolutionStatus,
    ordered_documents: tuple[CorrectionDocument, ...],
    available: tuple[CorrectionDocument, ...],
    future: tuple[CorrectionDocument, ...],
    document_statuses: dict[str, VersionStatus],
    applied_relations: tuple[CorrectionRelation, ...],
    old_value: Decimal | None,
    effective_value: Decimal | None,
    adjustment: Decimal | None,
    old_evidence_id: str | None,
    effective_evidence_id: str | None,
    correction_ids: tuple[str, ...],
    conflicts: tuple[CorrectionConflictCandidate, ...],
    preserved: tuple[UnchangedField, ...],
    rationale: str,
) -> CorrectionResolution:
    field = next(value for value in corpus.field_aliases if value.field_path == field_path)
    correction = next(
        (value for value in corpus.correction_items if value.field_path == field_path),
        None,
    )
    unchanged = next(
        (value for value in corpus.unchanged_fields if value.field_path == field_path),
        None,
    )
    if correction is not None:
        label = correction.field_label
        unit = correction.unit
    elif unchanged is not None:
        label = unchanged.field_label
        unit = unchanged.unit
    else:
        raise CorrectionTemporalIntegrityError(
            f"Accepted field {field_path!r} has no field definition"
        )
    corrected_document_ids = {
        _relation(corpus, value.relation_id).target_document_id
        for value in corpus.correction_items
        if value.effective_at.date() <= as_of
    }
    states = tuple(
        CorrectionDocumentState(
            document_id=value.document_id,
            title=value.title,
            document_type=value.document_type,
            report_period=value.report_period,
            published_date=value.published_date,
            role=value.role,
            availability=(
                "AVAILABLE" if value in available else "NOT_YET_AVAILABLE"
            ),
            version_status=(
                document_statuses.get(value.document_id, "UNKNOWN")
                if value in available
                else "UNKNOWN"
            ),
            contains_field_correction=value.document_id in corrected_document_ids,
        )
        for value in ordered_documents
    )
    relation_types = cast(
        tuple[CorrectionRelationType, ...],
        tuple(dict.fromkeys(value.relation_type for value in applied_relations)),
    )
    return CorrectionResolution(
        schema_version="1.0",
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        status=status,
        company_code=corpus.company_code,
        event_id=corpus.event_id,
        report_period=corpus.report_period,
        field_path=field.field_path,
        field_label=label,
        unit=unit,
        requested_as_of=as_of,
        available_document_ids=tuple(value.document_id for value in available),
        excluded_future_document_ids=tuple(value.document_id for value in future),
        document_states=states,
        applied_relation_ids=tuple(value.relation_id for value in applied_relations),
        relation_types_applied=relation_types,
        old_value=old_value,
        effective_value=effective_value,
        adjustment=adjustment,
        old_evidence_id=old_evidence_id,
        effective_evidence_id=effective_evidence_id,
        correction_ids_applied=correction_ids,
        conflicts=conflicts,
        preserved_unchanged_fields=preserved,
        field_level_correction_applied=any(
            value.relation_type == "CORRECTS" and value.scope == "FIELD_LEVEL"
            for value in applied_relations
        ),
        document_level_supersession_applied=any(
            value.relation_type in {"SUPERSEDES", "CANCELS"}
            and value.scope == "DOCUMENT_LEVEL"
            for value in applied_relations
        ),
        no_silent_merge=True,
        rationale=rationale,
        assumptions=(
            "Only documents published on or before As-Of are available.",
            "Field-level CORRECTS does not replace unchanged original content.",
            "Equally applicable incompatible values produce CONFLICTED.",
            "All pages, Blocks, quotes, BBoxes, and Chunk IDs are server-owned.",
        ),
    )


def _relation(corpus: CorrectionCorpus, relation_id: str) -> CorrectionRelation:
    relation = next(
        (value for value in corpus.relations if value.relation_id == relation_id),
        None,
    )
    if relation is None:
        raise CorrectionTemporalIntegrityError(
            f"Correction relation {relation_id!r} is missing"
        )
    return relation


def _evidence_document(
    corpus: CorrectionCorpus,
    evidence_id: str,
) -> CorrectionDocument:
    locator = next(
        (value for value in corpus.evidence if value.evidence_id == evidence_id),
        None,
    )
    if locator is None:
        raise CorrectionTemporalIntegrityError(
            f"Correction Evidence {evidence_id!r} is missing"
        )
    document = next(
        (value for value in corpus.documents if value.document_id == locator.document_id),
        None,
    )
    if document is None:
        raise CorrectionTemporalIntegrityError(
            f"Correction Evidence document {locator.document_id!r} is missing"
        )
    return document


def _decimal_appears(value: Decimal, quote: str) -> bool:
    absolute = abs(value)
    plain = format(absolute, "f")
    grouped = format(absolute, ",f")
    tokens = {plain, grouped}
    if value < 0:
        tokens.update(
            {
                f"-{plain}",
                f"-{grouped}",
                f"({plain})",
                f"({grouped})",
            }
        )
    return any(token in quote for token in tokens)
