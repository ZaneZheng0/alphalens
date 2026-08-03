"""Strict temporal corpus contracts with company and event-chain isolation."""

import hashlib
import json
import re
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    ManifestCatalogError,
    ManifestNotFoundError,
)
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN

TEMPORAL_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,159}$"
BLOCK_ID_PATTERN = r"^block_[a-z0-9][a-z0-9_-]{2,127}_p[0-9]{4}_b[0-9]{4}$"
MANIFEST_FILE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.json$"
CorpusSplit = Literal["development", "held_out", "adversarial"]
DocumentRelationType = Literal[
    "CORRECTS",
    "SUPERSEDES",
    "SUPPLEMENTS",
    "PROGRESSES",
    "CANCELS",
    "REFERENCES",
]
TemporalArtifactStatus = Literal["STORED", "ALREADY_PRESENT"]


class TemporalCorpusError(ValueError):
    """Raised when a temporal corpus cannot be loaded or trusted."""


class TemporalCorpusIntegrityError(TemporalCorpusError):
    """Raised when corpus bytes or referenced manifests conflict."""


class TemporalModel(BaseModel):
    """Base class for immutable strict temporal-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class CorpusDocument(TemporalModel):
    """One immutable source Manifest assigned to exactly one corpus split."""

    manifest_file_name: str = Field(pattern=MANIFEST_FILE_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    split: CorpusSplit
    event_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_document(self) -> "CorpusDocument":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("company_code must be uppercase and trimmed")
        if len(self.event_ids) != len(set(self.event_ids)):
            raise ValueError("Corpus document event IDs must be unique")
        if any(
            re.fullmatch(TEMPORAL_ID_PATTERN, event_id) is None
            for event_id in self.event_ids
        ):
            raise ValueError("Corpus document event IDs must be stable lowercase IDs")
        return self


class CorporateEvent(TemporalModel):
    """One source-backed corporate event chain."""

    event_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    event_type: Literal["share_repurchase"]
    event_date: date
    market_effective_trade_date: date | None = None
    status: Literal["IN_PROGRESS", "COMPLETED", "UNKNOWN"]
    split: CorpusSplit
    title: str = Field(min_length=8, max_length=300)
    document_ids: tuple[str, ...] = Field(min_length=2)

    @model_validator(mode="after")
    def validate_event(self) -> "CorporateEvent":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("event company_code must be uppercase and trimmed")
        if len(self.document_ids) != len(set(self.document_ids)):
            raise ValueError("CorporateEvent document IDs must be unique")
        if (
            self.market_effective_trade_date is not None
            and self.market_effective_trade_date < self.event_date
        ):
            raise ValueError(
                "market_effective_trade_date cannot precede event_date"
            )
        return self


class DocumentRelation(TemporalModel):
    """One directional source-backed relation between immutable documents."""

    relation_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    event_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    source_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    target_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    relation_type: DocumentRelationType
    effective_at: datetime
    evidence_block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    rationale: str = Field(min_length=12, max_length=800)

    @model_validator(mode="after")
    def validate_relation(self) -> "DocumentRelation":
        if self.source_document_id == self.target_document_id:
            raise ValueError("DocumentRelation cannot be a self-loop")
        if (
            self.effective_at.tzinfo is None
            or self.effective_at.utcoffset() is None
        ):
            raise ValueError("DocumentRelation effective_at must include a timezone")
        return self


class TemporalCorpusManifest(TemporalModel):
    """Canonical source, split, event, and relation identity for one corpus."""

    schema_version: Literal["1.0"]
    corpus_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    corpus_version: str = Field(pattern=TEMPORAL_ID_PATTERN)
    frozen_on: date
    split_policy: Literal["company_event_chain_isolated_v1"]
    chunk_config_version: Literal["parent-child-filings-v2"]
    documents: tuple[CorpusDocument, ...] = Field(min_length=2)
    events: tuple[CorporateEvent, ...] = Field(min_length=1)
    relations: tuple[DocumentRelation, ...] = Field(min_length=1)
    company_count: int = Field(ge=2)
    document_count: int = Field(ge=2)
    event_count: int = Field(ge=1)
    relation_count: int = Field(ge=1)
    adversarial_split_available: Literal[False]
    production_model_selection_eligible: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_corpus(self) -> "TemporalCorpusManifest":
        document_ids = [document.document_id for document in self.documents]
        manifest_file_names = [
            document.manifest_file_name for document in self.documents
        ]
        event_ids = [event.event_id for event in self.events]
        relation_ids = [relation.relation_id for relation in self.relations]
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("Temporal corpus document IDs must be unique")
        if len(manifest_file_names) != len(set(manifest_file_names)):
            raise ValueError("Temporal corpus Manifest filenames must be unique")
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("Temporal corpus event IDs must be unique")
        if len(relation_ids) != len(set(relation_ids)):
            raise ValueError("Temporal corpus relation IDs must be unique")
        if self.document_count != len(self.documents):
            raise ValueError("document_count does not match corpus documents")
        if self.event_count != len(self.events):
            raise ValueError("event_count does not match corpus events")
        if self.relation_count != len(self.relations):
            raise ValueError("relation_count does not match corpus relations")
        if self.company_count != len(
            {document.company_code for document in self.documents}
        ):
            raise ValueError("company_count does not match corpus documents")
        if not any(document.split == "development" for document in self.documents):
            raise ValueError("Temporal corpus requires a development partition")
        if not any(document.split == "held_out" for document in self.documents):
            raise ValueError("Temporal corpus requires a held-out partition")
        if any(document.split == "adversarial" for document in self.documents):
            raise ValueError(
                "M7 corpus cannot claim an adversarial split is available"
            )
        if any(
            relation.relation_type != "PROGRESSES"
            for relation in self.relations
        ):
            raise ValueError("M7 temporal corpus only supports PROGRESSES relations")

        known_documents = set(document_ids)
        known_events = set(event_ids)
        document_by_id = {
            document.document_id: document for document in self.documents
        }
        event_by_id = {event.event_id: event for event in self.events}

        for event in self.events:
            if not set(event.document_ids).issubset(known_documents):
                raise ValueError("CorporateEvent references an unknown document")
            event_documents = [
                document_by_id[document_id]
                for document_id in event.document_ids
            ]
            if any(
                document.company_code != event.company_code
                for document in event_documents
            ):
                raise ValueError("CorporateEvent crosses company boundaries")
            if any(document.split != event.split for document in event_documents):
                raise ValueError("CorporateEvent crosses corpus splits")
            if any(
                event.event_id not in document.event_ids
                for document in event_documents
            ):
                raise ValueError(
                    "Corpus document and CorporateEvent references are not reciprocal"
                )

        for document in self.documents:
            if not set(document.event_ids).issubset(known_events):
                raise ValueError("Corpus document references an unknown event")
            if any(
                document.document_id
                not in event_by_id[event_id].document_ids
                for event_id in document.event_ids
            ):
                raise ValueError(
                    "Corpus document and CorporateEvent references are not reciprocal"
                )

        company_splits: dict[str, set[CorpusSplit]] = defaultdict(set)
        for document in self.documents:
            company_splits[document.company_code].add(document.split)
        if any(len(splits) != 1 for splits in company_splits.values()):
            raise ValueError("Company crosses corpus splits")

        relation_pairs: set[tuple[str, str, str]] = set()
        for relation in self.relations:
            if relation.event_id not in known_events:
                raise ValueError("DocumentRelation references an unknown event")
            if (
                relation.source_document_id not in known_documents
                or relation.target_document_id not in known_documents
            ):
                raise ValueError("DocumentRelation references an unknown document")
            pair = (
                relation.relation_type,
                relation.source_document_id,
                relation.target_document_id,
            )
            if pair in relation_pairs:
                raise ValueError("Temporal corpus relation edge is duplicated")
            relation_pairs.add(pair)
            event = event_by_id[relation.event_id]
            if (
                relation.source_document_id not in event.document_ids
                or relation.target_document_id not in event.document_ids
            ):
                raise ValueError(
                    "DocumentRelation documents must belong to its event chain"
                )
        return self

    @property
    def fingerprint(self) -> str:
        """Return the byte identity of the complete canonical corpus."""

        return hashlib.sha256(
            canonical_temporal_corpus_bytes(self)
        ).hexdigest()


class TemporalCorpusValidation(TemporalModel):
    """Deterministic validation summary against committed source manifests."""

    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    company_count: int = Field(ge=2)
    document_count: int = Field(ge=2)
    event_count: int = Field(ge=1)
    relation_count: int = Field(ge=1)
    development_document_count: int = Field(ge=1)
    held_out_document_count: int = Field(ge=1)
    source_manifests_verified: Literal[True]
    company_split_isolation_verified: Literal[True]
    event_chain_isolation_verified: Literal[True]
    relation_chronology_verified: Literal[True]
    relation_evidence_blocks_verified: Literal[True]


class TemporalBatchDocumentResult(TemporalModel):
    """Canonical verified acquisition/parse/chunk outcome for one corpus document."""

    manifest_file_name: str = Field(pattern=MANIFEST_FILE_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    split: CorpusSplit
    published_date: date
    source_artifact_status: TemporalArtifactStatus
    parse_artifact_status: TemporalArtifactStatus
    parse_status: Literal["PARSED", "PARTIALLY_PARSED"]
    chunk_artifact_status: TemporalArtifactStatus
    source_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_size_bytes: int = Field(ge=1)
    document_ir_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    parser_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    page_count: int = Field(ge=1)
    text_block_count: int = Field(ge=1)
    parse_quality: float = Field(ge=0, le=1)
    chunk_set_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    chunk_config_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    parent_count: int = Field(ge=1)
    child_count: int = Field(ge=1)
    represented_source_character_ratio: float = Field(ge=0, le=1)
    relation_evidence_block_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_document_result(self) -> "TemporalBatchDocumentResult":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("batch document company_code must be uppercase and trimmed")
        if len(self.relation_evidence_block_ids) != len(
            set(self.relation_evidence_block_ids)
        ):
            raise ValueError("batch relation Evidence Block IDs must be unique")
        expected_prefix = f"block_{self.document_id}_"
        if any(
            re.fullmatch(BLOCK_ID_PATTERN, block_id) is None
            or not block_id.startswith(expected_prefix)
            for block_id in self.relation_evidence_block_ids
        ):
            raise ValueError(
                "batch relation Evidence Blocks must belong to the document"
            )
        return self


class TemporalCorpusBatchReport(TemporalModel):
    """Canonical reproducible report for one bounded temporal-corpus batch run."""

    schema_version: Literal["1.0"]
    report_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    report_version: str = Field(pattern=TEMPORAL_ID_PATTERN)
    corpus_id: str = Field(pattern=TEMPORAL_ID_PATTERN)
    corpus_version: str = Field(pattern=TEMPORAL_ID_PATTERN)
    corpus_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    verified_on: date
    parser_config_version: str = Field(min_length=1, max_length=80)
    parser_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    chunk_config_version: Literal["parent-child-filings-v2"]
    chunk_config_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    documents: tuple[TemporalBatchDocumentResult, ...] = Field(min_length=2)
    document_count: int = Field(ge=2)
    source_artifacts_verified: Literal[True]
    document_ir_artifacts_verified: Literal[True]
    chunk_set_artifacts_verified: Literal[True]
    relation_evidence_blocks_verified: Literal[True]
    model_selection_status: Literal["MODEL_SELECTION_NOT_RUN"]
    adversarial_split_status: Literal["ADVERSARIAL_SPLIT_DEFERRED"]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_report(self) -> "TemporalCorpusBatchReport":
        if self.document_count != len(self.documents):
            raise ValueError("document_count does not match batch documents")
        document_ids = [document.document_id for document in self.documents]
        manifest_file_names = [
            document.manifest_file_name for document in self.documents
        ]
        if len(document_ids) != len(set(document_ids)):
            raise ValueError("batch document IDs must be unique")
        if len(manifest_file_names) != len(set(manifest_file_names)):
            raise ValueError("batch Manifest filenames must be unique")
        expected_order = tuple(
            document.document_id
            for document in sorted(
                self.documents,
                key=lambda document: (
                    document.company_code,
                    document.published_date,
                    document.document_id,
                ),
            )
        )
        if tuple(document_ids) != expected_order:
            raise ValueError(
                "batch documents are not in canonical company/date order"
            )
        if any(
            document.parser_fingerprint != self.parser_fingerprint
            for document in self.documents
        ):
            raise ValueError("batch document Parser fingerprints conflict")
        if any(
            document.chunk_config_fingerprint
            != self.chunk_config_fingerprint
            for document in self.documents
        ):
            raise ValueError("batch document ChunkConfig fingerprints conflict")
        return self

    @property
    def fingerprint(self) -> str:
        """Return the exact byte identity of the canonical batch report."""

        return hashlib.sha256(
            canonical_temporal_batch_report_bytes(self)
        ).hexdigest()


def load_temporal_corpus(path: Path) -> TemporalCorpusManifest:
    """Load one committed canonical temporal corpus."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise TemporalCorpusError(
            f"Temporal corpus {resolved_path} does not exist."
        )
    try:
        payload = resolved_path.read_bytes()
    except OSError as error:
        raise TemporalCorpusError(
            f"Temporal corpus {resolved_path} cannot be read."
        ) from error
    return parse_temporal_corpus_bytes(payload)


def canonical_temporal_corpus_bytes(
    corpus: TemporalCorpusManifest,
) -> bytes:
    """Serialize a temporal corpus into canonical human-auditable JSON."""

    payload = json.dumps(
        corpus.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_temporal_corpus_bytes(payload: bytes) -> TemporalCorpusManifest:
    """Validate UTF-8, schema, and canonical temporal-corpus bytes."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TemporalCorpusIntegrityError(
            "Temporal corpus is not valid UTF-8."
        ) from error
    try:
        corpus = TemporalCorpusManifest.model_validate_json(decoded)
    except ValidationError as error:
        raise TemporalCorpusIntegrityError(
            "Temporal corpus does not satisfy schema 1.0."
        ) from error
    if canonical_temporal_corpus_bytes(corpus) != payload:
        raise TemporalCorpusIntegrityError(
            "Temporal corpus bytes are valid JSON but are not canonical."
        )
    return corpus


def load_temporal_batch_report(path: Path) -> TemporalCorpusBatchReport:
    """Load one committed canonical temporal-corpus batch report."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise TemporalCorpusError(
            f"Temporal batch report {resolved_path} does not exist."
        )
    try:
        payload = resolved_path.read_bytes()
    except OSError as error:
        raise TemporalCorpusError(
            f"Temporal batch report {resolved_path} cannot be read."
        ) from error
    return parse_temporal_batch_report_bytes(payload)


def canonical_temporal_batch_report_bytes(
    report: TemporalCorpusBatchReport,
) -> bytes:
    """Serialize a temporal batch report into canonical UTF-8 JSON."""

    payload = json.dumps(
        report.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_temporal_batch_report_bytes(
    payload: bytes,
) -> TemporalCorpusBatchReport:
    """Validate UTF-8, schema, and canonical batch-report bytes."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TemporalCorpusIntegrityError(
            "Temporal batch report is not valid UTF-8."
        ) from error
    try:
        report = TemporalCorpusBatchReport.model_validate_json(decoded)
    except ValidationError as error:
        raise TemporalCorpusIntegrityError(
            "Temporal batch report does not satisfy schema 1.0."
        ) from error
    if canonical_temporal_batch_report_bytes(report) != payload:
        raise TemporalCorpusIntegrityError(
            "Temporal batch report bytes are valid JSON but are not canonical."
        )
    return report


def validate_temporal_batch_report(
    report: TemporalCorpusBatchReport,
    *,
    corpus: TemporalCorpusManifest,
) -> None:
    """Fail closed when a batch report conflicts with its frozen corpus."""

    if (
        report.corpus_id != corpus.corpus_id
        or report.corpus_version != corpus.corpus_version
        or report.corpus_fingerprint != corpus.fingerprint
        or report.verified_on != corpus.frozen_on
        or report.chunk_config_version != corpus.chunk_config_version
        or report.document_count != corpus.document_count
    ):
        raise TemporalCorpusIntegrityError(
            "Temporal batch report conflicts with corpus identity."
        )

    corpus_documents = {
        document.document_id: document for document in corpus.documents
    }
    if tuple(document.document_id for document in report.documents) != tuple(
        document.document_id for document in corpus.documents
    ):
        raise TemporalCorpusIntegrityError(
            "Temporal batch report document order conflicts with corpus."
        )
    for result in report.documents:
        corpus_document = corpus_documents[result.document_id]
        if (
            result.manifest_file_name != corpus_document.manifest_file_name
            or result.company_code != corpus_document.company_code
            or result.split != corpus_document.split
        ):
            raise TemporalCorpusIntegrityError(
                f"Temporal batch document conflicts for {result.document_id!r}."
            )

    reported_evidence = {
        block_id
        for document in report.documents
        for block_id in document.relation_evidence_block_ids
    }
    expected_evidence = {
        relation.evidence_block_id for relation in corpus.relations
    }
    if reported_evidence != expected_evidence:
        raise TemporalCorpusIntegrityError(
            "Temporal batch relation Evidence Blocks conflict with corpus."
        )


def validate_temporal_corpus_manifests(
    corpus: TemporalCorpusManifest,
    *,
    catalog: DocumentManifestCatalog,
    relation_evidence_block_ids: set[str],
) -> TemporalCorpusValidation:
    """Cross-check corpus identities, chronology, splits, and relation evidence."""

    loaded: dict[str, DocumentManifest] = {}
    for document in corpus.documents:
        try:
            manifest = catalog.load_manifest(document.manifest_file_name)
        except (ManifestCatalogError, ManifestNotFoundError) as error:
            raise TemporalCorpusIntegrityError(
                f"Corpus source Manifest {document.manifest_file_name!r} "
                "cannot be verified."
            ) from error
        if (
            manifest.document.document_id != document.document_id
            or manifest.document.company_code != document.company_code
        ):
            raise TemporalCorpusIntegrityError(
                f"Corpus document identity conflicts for {document.document_id!r}."
            )
        loaded[document.document_id] = manifest

    expected_order = tuple(
        document.document_id
        for document in sorted(
            corpus.documents,
            key=lambda document: (
                document.company_code,
                loaded[document.document_id].document.published_date,
                document.document_id,
            ),
        )
    )
    actual_order = tuple(document.document_id for document in corpus.documents)
    if actual_order != expected_order:
        raise TemporalCorpusIntegrityError(
            "Temporal corpus documents are not in canonical company/date order."
        )

    event_by_id = {event.event_id: event for event in corpus.events}
    relation_order = tuple(
        relation.relation_id
        for relation in sorted(
            corpus.relations,
            key=lambda relation: (
                relation.event_id,
                relation.effective_at,
                relation.relation_id,
            ),
        )
    )
    if tuple(relation.relation_id for relation in corpus.relations) != relation_order:
        raise TemporalCorpusIntegrityError(
            "Temporal corpus relations are not in canonical event/time order."
        )

    for event in corpus.events:
        first_publication = min(
            loaded[document_id].document.published_date
            for document_id in event.document_ids
        )
        if event.event_date > first_publication:
            raise TemporalCorpusIntegrityError(
                f"CorporateEvent {event.event_id!r} starts after its first source."
            )

    for relation in corpus.relations:
        source = loaded[relation.source_document_id].document
        target = loaded[relation.target_document_id].document
        event = event_by_id[relation.event_id]
        if source.company_code != target.company_code:
            raise TemporalCorpusIntegrityError(
                f"DocumentRelation {relation.relation_id!r} crosses companies."
            )
        source_split = next(
            document.split
            for document in corpus.documents
            if document.document_id == relation.source_document_id
        )
        target_split = next(
            document.split
            for document in corpus.documents
            if document.document_id == relation.target_document_id
        )
        if source_split != target_split or source_split != event.split:
            raise TemporalCorpusIntegrityError(
                f"DocumentRelation {relation.relation_id!r} crosses splits."
            )
        if (
            relation.relation_type == "PROGRESSES"
            and source.published_date <= target.published_date
        ):
            raise TemporalCorpusIntegrityError(
                f"PROGRESSES relation {relation.relation_id!r} is not chronological."
            )
        if relation.effective_at.date() < source.published_date:
            raise TemporalCorpusIntegrityError(
                f"DocumentRelation {relation.relation_id!r} is effective before "
                "its source publication."
            )
        if relation.evidence_block_id not in relation_evidence_block_ids:
            raise TemporalCorpusIntegrityError(
                f"DocumentRelation {relation.relation_id!r} has unverified "
                "evidence Block."
            )
        expected_block_prefix = f"block_{source.document_id}_"
        if not relation.evidence_block_id.startswith(expected_block_prefix):
            raise TemporalCorpusIntegrityError(
                f"DocumentRelation {relation.relation_id!r} evidence Block "
                "does not belong to its source document."
            )

    return TemporalCorpusValidation(
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        company_count=corpus.company_count,
        document_count=corpus.document_count,
        event_count=corpus.event_count,
        relation_count=corpus.relation_count,
        development_document_count=sum(
            document.split == "development" for document in corpus.documents
        ),
        held_out_document_count=sum(
            document.split == "held_out" for document in corpus.documents
        ),
        source_manifests_verified=True,
        company_split_isolation_verified=True,
        event_chain_isolation_verified=True,
        relation_chronology_verified=True,
        relation_evidence_blocks_verified=True,
    )
