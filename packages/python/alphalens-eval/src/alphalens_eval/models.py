"""Strict Gold Dataset contracts bound to stable DocumentIR evidence."""

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Literal

from alphalens_core.chunks import ChunkSet, canonical_chunk_set_bytes
from alphalens_core.documents import DocumentIR, canonical_document_ir_bytes
from alphalens_core.temporal import TemporalCorpusManifest
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

EVAL_ID_PATTERN = r"^[a-z][a-z0-9_-]{2,119}$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
BLOCK_ID_PATTERN = r"^block_[a-z0-9][a-z0-9_-]{2,127}_p[0-9]{4}_b[0-9]{4}$"
ARTIFACT_ID_PATTERN = r"^artifact_[a-z0-9][a-z0-9_-]{2,159}$"

DatasetSplit = Literal["development", "held_out", "adversarial"]
QueryLanguage = Literal["en", "zh-CN"]
QueryType = Literal["amount", "fact", "explanation", "location", "comparison"]
NegativeType = Literal[
    "same_topic_wrong_measure",
    "same_metric_wrong_period",
    "same_period_wrong_metric",
    "scope_confusion",
    "annual_vs_quarterly",
    "amount_vs_explanation",
    "geography_confusion",
]


class GoldDatasetError(ValueError):
    """Raised when a committed Dataset cannot be trusted."""


class GoldDatasetIntegrityError(GoldDatasetError):
    """Raised when labels conflict with source artifacts or canonical bytes."""


class EvalModel(BaseModel):
    """Base class for immutable strict Eval-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class StableEvidenceSpan(EvalModel):
    """One exact source span whose identity is independent of Chunk IDs."""

    document_id: str = Field(pattern=r"^document_[a-z0-9][a-z0-9_-]{2,119}$")
    block_id: str = Field(pattern=BLOCK_ID_PATTERN)
    artifact_id: str | None = Field(default=None, pattern=ARTIFACT_ID_PATTERN)
    page_index: int = Field(ge=0)
    page_number: int = Field(ge=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(ge=1)
    span: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_span_identity(self) -> "StableEvidenceSpan":
        if self.page_number != self.page_index + 1:
            raise ValueError("evidence page_number must equal page_index + 1")
        if self.end_char <= self.start_char:
            raise ValueError("evidence span must have positive character length")
        if len(self.span) != self.end_char - self.start_char:
            raise ValueError("evidence span length must match its character range")
        return self

    @property
    def identity(self) -> tuple[str, str, int, int]:
        """Return the stable identity used for duplicate/conflict checks."""

        return (
            self.document_id,
            self.block_id,
            self.start_char,
            self.end_char,
        )


class GoldEvidence(StableEvidenceSpan):
    """Required evidence with a committed graded relevance label."""

    evidence_id: str = Field(pattern=EVAL_ID_PATTERN)
    relevance_grade: int = Field(ge=1, le=3)
    annotation: str = Field(min_length=8, max_length=800)


class HardNegative(StableEvidenceSpan):
    """A confusable but incorrect source span for one query."""

    negative_id: str = Field(pattern=EVAL_ID_PATTERN)
    negative_type: NegativeType
    rationale: str = Field(min_length=8, max_length=800)
    confusable_with_evidence_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_confusable_ids(self) -> "HardNegative":
        if len(self.confusable_with_evidence_ids) != len(
            set(self.confusable_with_evidence_ids)
        ):
            raise ValueError("Hard Negative evidence references must be unique")
        return self


class GoldQueryFilters(EvalModel):
    """User-visible filters supplied to a retriever without using Gold labels."""

    company_codes: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_company_codes(self) -> "GoldQueryFilters":
        normalized = tuple(code.strip().upper() for code in self.company_codes)
        if normalized != self.company_codes:
            raise ValueError("company codes must be uppercase and trimmed")
        if len(normalized) != len(set(normalized)):
            raise ValueError("company codes must be unique")
        return self


class GoldQueryCase(EvalModel):
    """One auditable retrieval query and its stable labels."""

    case_id: str = Field(pattern=EVAL_ID_PATTERN)
    question: str = Field(min_length=8, max_length=1_000)
    language: QueryLanguage
    query_type: QueryType
    expected_status: Literal["ANSWERABLE"]
    split: DatasetSplit
    query_filters: GoldQueryFilters
    relevant_document_ids: tuple[str, ...] = Field(min_length=1)
    required_evidence: tuple[GoldEvidence, ...] = Field(min_length=1)
    hard_negatives: tuple[HardNegative, ...] = ()
    tags: tuple[str, ...] = Field(min_length=1)
    leakage_group: str = Field(pattern=EVAL_ID_PATTERN)
    near_duplicate_group: str | None = Field(
        default=None,
        pattern=EVAL_ID_PATTERN,
    )
    annotation_rationale: str = Field(min_length=12, max_length=1_200)

    @model_validator(mode="after")
    def validate_case_labels(self) -> "GoldQueryCase":
        if self.question != self.question.strip():
            raise ValueError("question must be trimmed")
        if len(self.relevant_document_ids) != len(set(self.relevant_document_ids)):
            raise ValueError("relevant document IDs must be unique")
        if len(self.tags) != len(set(self.tags)):
            raise ValueError("case tags must be unique")
        if any(
            re.fullmatch(EVAL_ID_PATTERN, tag) is None
            for tag in self.tags
        ):
            raise ValueError("case tags must use stable lowercase IDs")

        evidence_ids = [label.evidence_id for label in self.required_evidence]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence IDs must be unique within a case")
        negative_ids = [label.negative_id for label in self.hard_negatives]
        if len(negative_ids) != len(set(negative_ids)):
            raise ValueError("Hard Negative IDs must be unique within a case")

        relevant_documents = set(self.relevant_document_ids)
        if any(
            label.document_id not in relevant_documents
            for label in self.required_evidence
        ):
            raise ValueError("required evidence must belong to a relevant document")
        if any(
            evidence_id not in set(evidence_ids)
            for negative in self.hard_negatives
            for evidence_id in negative.confusable_with_evidence_ids
        ):
            raise ValueError("Hard Negative references an unknown evidence ID")

        positive_identities = {
            label.identity for label in self.required_evidence
        }
        if any(
            negative.identity in positive_identities
            for negative in self.hard_negatives
        ):
            raise ValueError("Hard Negative cannot be identical to required evidence")
        return self


class DatasetSourceDocument(EvalModel):
    """Exact public source and derived-artifact identity used for annotation."""

    document_id: str = Field(pattern=r"^document_[a-z0-9][a-z0-9_-]{2,119}$")
    company_code: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=3, max_length=300)
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    parser_fingerprint: str = Field(pattern=SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_source_document(self) -> "DatasetSourceDocument":
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("Dataset source company_code must be uppercase and trimmed")
        return self


class GoldDataset(EvalModel):
    """Canonical versioned finance retrieval Dataset Manifest."""

    schema_version: Literal["1.0"]
    dataset_id: str = Field(pattern=EVAL_ID_PATTERN)
    dataset_version: str = Field(pattern=EVAL_ID_PATTERN)
    created_on: date
    annotation_policy_version: Literal["stable-evidence-v1"]
    lifecycle: Literal["FOUNDATION"]
    scope: Literal[
        "single_public_filing",
        "multi_document_temporal_corpus",
    ]
    split_policy: Literal[
        "development_only_single_document_fixture",
        "group_isolated_v1",
        "company_event_chain_isolated_v1",
    ]
    source_documents: tuple[DatasetSourceDocument, ...] = Field(min_length=1)
    cases: tuple[GoldQueryCase, ...] = Field(min_length=1)
    smoke_case_ids: tuple[str, ...] = Field(min_length=1, max_length=20)
    case_count: int = Field(ge=1)
    hard_negative_count: int = Field(ge=0)
    stable_evidence_labels: Literal[True]
    production_candidate_selection_eligible: Literal[False]
    limitations: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_dataset(self) -> "GoldDataset":
        source_ids = [source.document_id for source in self.source_documents]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Dataset source document IDs must be unique")

        case_ids = [case.case_id for case in self.cases]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("Dataset case IDs must be unique")
        normalized_questions = [
            " ".join(case.question.casefold().split())
            for case in self.cases
        ]
        if len(normalized_questions) != len(set(normalized_questions)):
            raise ValueError("Dataset questions must be unique after normalization")
        if self.case_count != len(self.cases):
            raise ValueError("case_count does not match Dataset cases")

        hard_negative_count = sum(
            len(case.hard_negatives) for case in self.cases
        )
        if self.hard_negative_count != hard_negative_count:
            raise ValueError("hard_negative_count does not match Dataset cases")

        if len(self.smoke_case_ids) != len(set(self.smoke_case_ids)):
            raise ValueError("smoke case IDs must be unique")
        if not set(self.smoke_case_ids).issubset(case_ids):
            raise ValueError("smoke case IDs must reference Dataset cases")

        known_sources = set(source_ids)
        if any(
            document_id not in known_sources
            for case in self.cases
            for document_id in case.relevant_document_ids
        ):
            raise ValueError("case references a document outside Dataset sources")
        if any(
            label.document_id not in known_sources
            for case in self.cases
            for label in (*case.required_evidence, *case.hard_negatives)
        ):
            raise ValueError("label references a document outside Dataset sources")

        evidence_ids = [
            label.evidence_id
            for case in self.cases
            for label in case.required_evidence
        ]
        negative_ids = [
            label.negative_id
            for case in self.cases
            for label in case.hard_negatives
        ]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence IDs must be globally unique")
        if len(negative_ids) != len(set(negative_ids)):
            raise ValueError("Hard Negative IDs must be globally unique")
        if set(evidence_ids).intersection(negative_ids):
            raise ValueError("evidence and Hard Negative IDs cannot overlap")

        _validate_group_split_isolation(
            self.cases,
            attribute="leakage_group",
        )
        _validate_group_split_isolation(
            self.cases,
            attribute="near_duplicate_group",
        )
        if (
            self.split_policy == "development_only_single_document_fixture"
            and any(case.split != "development" for case in self.cases)
        ):
            raise ValueError(
                "development-only Dataset cannot contain held-out or adversarial cases"
            )
        if self.split_policy == "company_event_chain_isolated_v1":
            if self.scope != "multi_document_temporal_corpus":
                raise ValueError(
                    "company/event-chain split requires a temporal corpus scope"
                )
            source_by_id = {
                source.document_id: source for source in self.source_documents
            }
            company_splits: dict[str, set[DatasetSplit]] = {}
            for case in self.cases:
                relevant_companies = {
                    source_by_id[document_id].company_code
                    for document_id in case.relevant_document_ids
                }
                if len(relevant_companies) != 1:
                    raise ValueError(
                        "temporal Dataset cases cannot cross company boundaries"
                    )
                if set(case.query_filters.company_codes) != relevant_companies:
                    raise ValueError(
                        "temporal Dataset query filters must match the "
                        "relevant company"
                    )
                company_code = next(iter(relevant_companies))
                company_splits.setdefault(company_code, set()).add(case.split)
            if any(len(splits) != 1 for splits in company_splits.values()):
                raise ValueError("Dataset company crosses case splits")
            if not any(case.split == "development" for case in self.cases):
                raise ValueError(
                    "temporal Dataset requires development cases"
                )
            if not any(case.split == "held_out" for case in self.cases):
                raise ValueError("temporal Dataset requires held-out cases")
            if any(case.split == "adversarial" for case in self.cases):
                raise ValueError(
                    "M7 temporal Dataset cannot claim an adversarial split"
                )
        return self

    @property
    def fingerprint(self) -> str:
        """Return the byte identity of the complete canonical Dataset."""

        return hashlib.sha256(canonical_gold_dataset_bytes(self)).hexdigest()


class DatasetArtifactValidation(EvalModel):
    """Deterministic source and retrievability validation summary."""

    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    source_document_count: int = Field(ge=1)
    case_count: int = Field(ge=1)
    evidence_count: int = Field(ge=1)
    hard_negative_count: int = Field(ge=0)
    document_ir_labels_verified: Literal[True]
    chunk_coverage_verified: Literal[True]
    hard_negative_separation_verified: Literal[True]


class TemporalDatasetValidation(EvalModel):
    """Cross-check a temporal Dataset against its frozen corpus boundary."""

    dataset_id: str
    dataset_version: str
    dataset_fingerprint: str = Field(pattern=SHA256_PATTERN)
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    source_document_count: int = Field(ge=2)
    development_case_count: int = Field(ge=1)
    held_out_case_count: int = Field(ge=1)
    source_identity_verified: Literal[True]
    company_split_isolation_verified: Literal[True]
    event_chain_isolation_verified: Literal[True]
    label_split_isolation_verified: Literal[True]


def load_gold_dataset(path: Path) -> GoldDataset:
    """Load and canonicalize one committed UTF-8 Gold Dataset."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise GoldDatasetError(f"Gold Dataset {resolved_path} does not exist.")
    try:
        payload = resolved_path.read_bytes()
    except OSError as error:
        raise GoldDatasetError(
            f"Gold Dataset {resolved_path} cannot be read."
        ) from error
    return parse_gold_dataset_bytes(payload)


def canonical_gold_dataset_bytes(dataset: GoldDataset) -> bytes:
    """Serialize the Dataset into stable, human-auditable UTF-8 JSON."""

    payload = json.dumps(
        dataset.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def parse_gold_dataset_bytes(payload: bytes) -> GoldDataset:
    """Validate UTF-8, schema, and canonical Dataset serialization."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise GoldDatasetIntegrityError(
            "Gold Dataset is not valid UTF-8."
        ) from error
    try:
        dataset = GoldDataset.model_validate_json(decoded)
    except ValidationError as error:
        raise GoldDatasetIntegrityError(
            "Gold Dataset does not satisfy schema 1.0."
        ) from error
    if canonical_gold_dataset_bytes(dataset) != payload:
        raise GoldDatasetIntegrityError(
            "Gold Dataset bytes are valid JSON but are not canonical."
        )
    return dataset


def validate_dataset_artifacts(
    dataset: GoldDataset,
    *,
    document_irs: Mapping[str, DocumentIR],
    chunk_sets: Mapping[str, ChunkSet],
) -> DatasetArtifactValidation:
    """Verify every label against exact DocumentIR and current Chunk coverage."""

    sources = {source.document_id: source for source in dataset.source_documents}
    if set(document_irs) != set(sources):
        raise GoldDatasetIntegrityError(
            "DocumentIR inputs must match the Dataset source document set."
        )
    if set(chunk_sets) != set(sources):
        raise GoldDatasetIntegrityError(
            "ChunkSet inputs must match the Dataset source document set."
        )

    block_index: dict[str, dict[str, tuple[int, int, str]]] = {}
    for document_id, source in sources.items():
        document_ir = document_irs[document_id]
        chunk_set = chunk_sets[document_id]
        document_ir_hash = hashlib.sha256(
            canonical_document_ir_bytes(document_ir)
        ).hexdigest()
        chunk_set_hash = hashlib.sha256(
            canonical_chunk_set_bytes(chunk_set)
        ).hexdigest()
        if (
            document_ir.document_id != document_id
            or document_ir.source_hash != source.source_hash
            or document_ir_hash != source.document_ir_hash
            or document_ir.parser_fingerprint != source.parser_fingerprint
        ):
            raise GoldDatasetIntegrityError(
                f"DocumentIR identity conflicts for {document_id!r}."
            )
        if (
            chunk_set.document_id != document_id
            or chunk_set.source_hash != source.source_hash
            or chunk_set.document_ir_hash != source.document_ir_hash
            or chunk_set_hash != source.chunk_set_hash
            or chunk_set.chunk_config_fingerprint
            != source.chunk_config_fingerprint
        ):
            raise GoldDatasetIntegrityError(
                f"ChunkSet identity conflicts for {document_id!r}."
            )

        blocks: dict[str, tuple[int, int, str]] = {}
        for page in document_ir.pages:
            for block in page.blocks:
                if block.block_type == "text" and block.text is not None:
                    blocks[block.block_id] = (
                        page.page_index,
                        page.page_number,
                        block.text,
                    )
        block_index[document_id] = blocks

    labels = [
        label
        for case in dataset.cases
        for label in (*case.required_evidence, *case.hard_negatives)
    ]
    covering_child_ids: dict[
        tuple[str, str, int, int],
        frozenset[str],
    ] = {}
    for label in labels:
        block = block_index[label.document_id].get(label.block_id)
        if block is None:
            raise GoldDatasetIntegrityError(
                f"Label {label.identity!r} references an unknown text Block."
            )
        page_index, page_number, text = block
        if (
            label.page_index != page_index
            or label.page_number != page_number
        ):
            raise GoldDatasetIntegrityError(
                f"Label {label.identity!r} conflicts with Block page identity."
            )
        if label.end_char > len(text):
            raise GoldDatasetIntegrityError(
                f"Label {label.identity!r} exceeds Block text length."
            )
        if text[label.start_char : label.end_char] != label.span:
            raise GoldDatasetIntegrityError(
                f"Label {label.identity!r} does not match exact DocumentIR text."
            )
        child_ids = _covering_child_ids(chunk_sets[label.document_id], label)
        if not child_ids:
            raise GoldDatasetIntegrityError(
                f"Label {label.identity!r} is not covered by any current Child."
            )
        covering_child_ids[label.identity] = child_ids

    for case in dataset.cases:
        evidence_by_id = {
            evidence.evidence_id: evidence
            for evidence in case.required_evidence
        }
        for negative in case.hard_negatives:
            negative_child_ids = covering_child_ids[negative.identity]
            for evidence_id in negative.confusable_with_evidence_ids:
                evidence = evidence_by_id[evidence_id]
                if evidence.document_id != negative.document_id:
                    continue
                shared_child_ids = negative_child_ids.intersection(
                    covering_child_ids[evidence.identity]
                )
                if shared_child_ids:
                    shared = ", ".join(sorted(shared_child_ids))
                    raise GoldDatasetIntegrityError(
                        f"Hard Negative {negative.negative_id!r} shares current "
                        f"Child coverage with Evidence {evidence_id!r}: {shared}."
                    )

    return DatasetArtifactValidation(
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        source_document_count=len(dataset.source_documents),
        case_count=len(dataset.cases),
        evidence_count=sum(
            len(case.required_evidence) for case in dataset.cases
        ),
        hard_negative_count=sum(
            len(case.hard_negatives) for case in dataset.cases
        ),
        document_ir_labels_verified=True,
        chunk_coverage_verified=True,
        hard_negative_separation_verified=True,
    )


def validate_dataset_temporal_corpus(
    dataset: GoldDataset,
    *,
    corpus: TemporalCorpusManifest,
) -> TemporalDatasetValidation:
    """Verify source, company, event-chain, and label split isolation."""

    if (
        dataset.scope != "multi_document_temporal_corpus"
        or dataset.split_policy != "company_event_chain_isolated_v1"
    ):
        raise GoldDatasetIntegrityError(
            "Dataset is not a company/event-chain isolated temporal Dataset."
        )
    if tuple(
        source.document_id for source in dataset.source_documents
    ) != tuple(document.document_id for document in corpus.documents):
        raise GoldDatasetIntegrityError(
            "Dataset source document order conflicts with temporal corpus."
        )

    corpus_document_by_id = {
        document.document_id: document for document in corpus.documents
    }
    for source in dataset.source_documents:
        corpus_document = corpus_document_by_id[source.document_id]
        if source.company_code != corpus_document.company_code:
            raise GoldDatasetIntegrityError(
                f"Dataset source company conflicts for {source.document_id!r}."
            )

    for case in dataset.cases:
        relevant_documents = [
            corpus_document_by_id[document_id]
            for document_id in case.relevant_document_ids
        ]
        companies = {
            document.company_code for document in relevant_documents
        }
        splits = {document.split for document in relevant_documents}
        common_event_ids = set(relevant_documents[0].event_ids)
        for document in relevant_documents[1:]:
            common_event_ids.intersection_update(document.event_ids)
        if len(companies) != 1 or splits != {case.split}:
            raise GoldDatasetIntegrityError(
                f"Dataset case {case.case_id!r} crosses corpus boundaries."
            )
        if case.leakage_group not in common_event_ids:
            raise GoldDatasetIntegrityError(
                f"Dataset case {case.case_id!r} is not bound to a common "
                "corpus event chain."
            )
        for label in (*case.required_evidence, *case.hard_negatives):
            label_document = corpus_document_by_id[label.document_id]
            if (
                label_document.company_code not in companies
                or label_document.split != case.split
                or case.leakage_group not in label_document.event_ids
            ):
                raise GoldDatasetIntegrityError(
                    f"Dataset label {label.identity!r} crosses the case split "
                    "or event chain."
                )

    return TemporalDatasetValidation(
        dataset_id=dataset.dataset_id,
        dataset_version=dataset.dataset_version,
        dataset_fingerprint=dataset.fingerprint,
        corpus_id=corpus.corpus_id,
        corpus_version=corpus.corpus_version,
        corpus_fingerprint=corpus.fingerprint,
        source_document_count=len(dataset.source_documents),
        development_case_count=sum(
            case.split == "development" for case in dataset.cases
        ),
        held_out_case_count=sum(
            case.split == "held_out" for case in dataset.cases
        ),
        source_identity_verified=True,
        company_split_isolation_verified=True,
        event_chain_isolation_verified=True,
        label_split_isolation_verified=True,
    )


def _validate_group_split_isolation(
    cases: tuple[GoldQueryCase, ...],
    *,
    attribute: Literal["leakage_group", "near_duplicate_group"],
) -> None:
    group_splits: dict[str, DatasetSplit] = {}
    for case in cases:
        group = getattr(case, attribute)
        if group is None:
            continue
        previous = group_splits.setdefault(group, case.split)
        if previous != case.split:
            raise ValueError(
                f"{attribute} {group!r} crosses Dataset splits"
            )


def _covering_child_ids(
    chunk_set: ChunkSet,
    label: StableEvidenceSpan,
) -> frozenset[str]:
    return frozenset(
        child.chunk_id
        for child in chunk_set.children
        if any(
            source_span.block_id == label.block_id
            and source_span.start_char <= label.start_char
            and source_span.end_char >= label.end_char
            for source_span in child.source_spans
        )
    )
