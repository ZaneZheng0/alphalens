"""Deterministic As-Of availability and PROGRESSES path resolution."""

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime
from itertools import pairwise
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN
from alphalens_core.retrieval.models import QueryResolution
from alphalens_core.temporal.models import (
    CorporateEvent,
    DocumentRelation,
    TemporalCorpusManifest,
)

TemporalResolutionMode = Literal[
    "STATE_AS_OF",
    "LATEST_STATE",
    "PROGRESSION_COMPARE",
]
TemporalAsOfSource = Literal[
    "EXPLICIT_AS_OF",
    "PUBLISHED_TO",
    "REFERENCE_DATE",
]
TemporalAvailability = Literal["AVAILABLE", "NOT_YET_AVAILABLE"]
TemporalDocumentRole = Literal[
    "CURRENT",
    "PRIOR",
    "HISTORICAL",
    "FILTERED_OUT",
    "FUTURE",
]


class TemporalAsOfError(ValueError):
    """Raised when the M13 Config or temporal request is invalid."""


class TemporalAsOfIntegrityError(TemporalAsOfError):
    """Raised when an event chain or relation Evidence cannot be trusted."""


class TemporalAsOfNoDocumentError(TemporalAsOfError):
    """Raised when no eligible source existed by the requested cutoff."""


class TemporalAsOfModel(BaseModel):
    """Immutable strict base for M13 temporal resolution values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class TemporalAsOfUpstreamIdentity(TemporalAsOfModel):
    corpus_id: str
    corpus_version: str
    corpus_fingerprint: str = Field(pattern=SHA256_PATTERN)
    batch_report_version: str
    batch_report_fingerprint: str = Field(pattern=SHA256_PATTERN)
    controlled_retrieval_config_version: Literal[
        "controlled-online-retrieval-v1"
    ]
    controlled_retrieval_config_fingerprint: str = Field(
        pattern=SHA256_PATTERN
    )


class TemporalAsOfQueryPolicy(TemporalAsOfModel):
    comparison_terms: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_terms(self) -> "TemporalAsOfQueryPolicy":
        normalized = tuple(term.strip() for term in self.comparison_terms)
        if any(not term for term in normalized):
            raise ValueError("temporal comparison terms cannot be blank")
        if len({term.casefold() for term in normalized}) != len(normalized):
            raise ValueError("temporal comparison terms must be unique")
        return self


class TemporalAsOfResolutionPolicy(TemporalAsOfModel):
    supported_event_type: Literal["share_repurchase"]
    supported_relation_types: tuple[Literal["PROGRESSES"], ...] = Field(
        min_length=1,
        max_length=1,
    )
    current_document_policy: Literal[
        "latest_eligible_published_on_or_before_cutoff"
    ]
    relation_effective_granularity: Literal["calendar_date"]
    comparison_document_limit: Literal[2]
    require_linear_adjacent_progression_path: Literal[True]
    require_relation_evidence_locator: Literal[True]


class TemporalAsOfBoundaries(TemporalAsOfModel):
    correction_items_available: Literal[False]
    supersession_resolution_enabled: Literal[False]
    cancellation_resolution_enabled: Literal[False]
    conflict_resolution_enabled: Literal[False]
    answer_generation_enabled: Literal[False]
    production_approved: Literal[False]


class TemporalAsOfConfig(TemporalAsOfModel):
    schema_version: Literal["1.0"]
    config_version: Literal["temporal-as-of-resolution-v1"]
    purpose: Literal["TEMPORAL_AS_OF_RESOLUTION"]
    upstream: TemporalAsOfUpstreamIdentity
    query_policy: TemporalAsOfQueryPolicy
    resolution: TemporalAsOfResolutionPolicy
    boundaries: TemporalAsOfBoundaries

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_temporal_as_of_config_bytes(self)
        ).hexdigest()


class TemporalDocumentDescriptor(TemporalAsOfModel):
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    document_type: str = Field(min_length=1, max_length=64)
    report_period: str | None = Field(default=None, max_length=100)
    published_date: date


class TemporalRelationEvidenceLocator(TemporalAsOfModel):
    block_id: str
    page_number: int = Field(ge=1)
    chunk_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_locator(self) -> "TemporalRelationEvidenceLocator":
        if len(self.chunk_ids) != len(set(self.chunk_ids)):
            raise ValueError("relation Evidence Chunk IDs must be unique")
        return self


class TemporalDocumentState(TemporalAsOfModel):
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    document_type: str
    report_period: str | None
    published_date: date
    availability: TemporalAvailability
    role: TemporalDocumentRole
    eligible_for_query: bool
    selected_for_retrieval: bool


class TemporalProgressionEdge(TemporalAsOfModel):
    relation_id: str
    relation_type: Literal["PROGRESSES"]
    source_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    target_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_published_date: date
    target_published_date: date
    effective_at: datetime
    evidence_block_id: str
    evidence_page_number: int = Field(ge=1)
    evidence_chunk_ids: tuple[str, ...] = Field(min_length=1)
    rationale: str

    @model_validator(mode="after")
    def validate_edge(self) -> "TemporalProgressionEdge":
        if self.source_published_date <= self.target_published_date:
            raise ValueError("PROGRESSES source must be published after target")
        if self.effective_at.date() < self.source_published_date:
            raise ValueError("PROGRESSES cannot be effective before source publication")
        if len(self.evidence_chunk_ids) != len(set(self.evidence_chunk_ids)):
            raise ValueError("PROGRESSES Evidence Chunk IDs must be unique")
        if not self.evidence_block_id.strip() or not self.rationale.strip():
            raise ValueError("PROGRESSES Evidence and rationale cannot be blank")
        return self


class TemporalAsOfResolution(TemporalAsOfModel):
    schema_version: Literal["1.0"]
    config_version: Literal["temporal-as-of-resolution-v1"]
    config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    mode: TemporalResolutionMode
    company_code: str
    event_id: str
    event_status: Literal["IN_PROGRESS", "COMPLETED", "UNKNOWN"]
    requested_as_of: date | None
    effective_as_of: date
    as_of_source: TemporalAsOfSource
    available_document_ids: tuple[str, ...] = Field(min_length=1)
    eligible_document_ids: tuple[str, ...] = Field(min_length=1)
    excluded_future_document_ids: tuple[str, ...]
    current_document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    prior_document_id: str | None = Field(
        default=None,
        pattern=DOCUMENT_ID_PATTERN,
    )
    retrieval_document_ids: tuple[str, ...] = Field(min_length=1, max_length=2)
    document_states: tuple[TemporalDocumentState, ...] = Field(min_length=2)
    progression_edges: tuple[TemporalProgressionEdge, ...]
    relation_types_applied: tuple[Literal["PROGRESSES"], ...]
    correction_resolution_applied: Literal[False]
    supersession_resolution_applied: Literal[False]
    cancellation_resolution_applied: Literal[False]
    conflict_resolution_applied: Literal[False]
    assumptions: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_resolution(self) -> "TemporalAsOfResolution":
        collections = (
            self.available_document_ids,
            self.eligible_document_ids,
            self.excluded_future_document_ids,
            self.retrieval_document_ids,
        )
        if any(len(values) != len(set(values)) for values in collections):
            raise ValueError("temporal document ID collections must be unique")
        available = set(self.available_document_ids)
        eligible = set(self.eligible_document_ids)
        future = set(self.excluded_future_document_ids)
        retrieval = set(self.retrieval_document_ids)
        if available & future:
            raise ValueError("available and future documents cannot overlap")
        if not eligible.issubset(available):
            raise ValueError("eligible documents must be available by As-Of")
        if not retrieval.issubset(eligible):
            raise ValueError("retrieval documents must be query eligible")
        if self.current_document_id not in eligible:
            raise ValueError("current document must be query eligible")
        if self.current_document_id != self.eligible_document_ids[-1]:
            raise ValueError("current document must be the latest eligible document")
        expected_prior = (
            self.eligible_document_ids[-2]
            if len(self.eligible_document_ids) > 1
            else None
        )
        if self.prior_document_id != expected_prior:
            raise ValueError("prior document must precede current in eligible order")
        if self.retrieval_document_ids[0] != self.current_document_id:
            raise ValueError("current document must lead the retrieval scope")
        if (
            self.prior_document_id is not None
            and self.prior_document_id not in eligible
        ):
            raise ValueError("prior document must be query eligible")
        if (
            self.mode != "PROGRESSION_COMPARE"
            and len(self.retrieval_document_ids) != 1
        ):
            raise ValueError("state queries may retrieve only the current document")
        expected_retrieval = (
            (self.current_document_id, self.prior_document_id)
            if self.mode == "PROGRESSION_COMPARE"
            and self.prior_document_id is not None
            else (self.current_document_id,)
        )
        if self.retrieval_document_ids != expected_retrieval:
            raise ValueError("retrieval scope conflicts with temporal mode")
        if any(
            edge.source_document_id not in available
            or edge.target_document_id not in available
            for edge in self.progression_edges
        ):
            raise ValueError("applied relation references an unavailable document")
        timeline_ids = tuple(state.document_id for state in self.document_states)
        if len(timeline_ids) != len(set(timeline_ids)):
            raise ValueError("timeline document IDs must be unique")
        if self.document_states != tuple(
            sorted(
                self.document_states,
                key=lambda state: (state.published_date, state.document_id),
            )
        ):
            raise ValueError("timeline must use canonical publication order")
        if set(timeline_ids) != available | future:
            raise ValueError("timeline must contain every available and future document")
        timeline_available = tuple(
            state.document_id
            for state in self.document_states
            if state.document_id in available
        )
        timeline_eligible = tuple(
            state.document_id
            for state in self.document_states
            if state.document_id in eligible
        )
        timeline_future = tuple(
            state.document_id
            for state in self.document_states
            if state.document_id in future
        )
        if (
            self.available_document_ids != timeline_available
            or self.eligible_document_ids != timeline_eligible
            or self.excluded_future_document_ids != timeline_future
        ):
            raise ValueError("temporal document sets must follow timeline order")
        current_states = tuple(
            state for state in self.document_states if state.role == "CURRENT"
        )
        if len(current_states) != 1 or (
            current_states[0].document_id != self.current_document_id
        ):
            raise ValueError("timeline must expose exactly one current document")
        prior_states = tuple(
            state for state in self.document_states if state.role == "PRIOR"
        )
        if (
            (self.prior_document_id is None and prior_states)
            or (
                self.prior_document_id is not None
                and (
                    len(prior_states) != 1
                    or prior_states[0].document_id != self.prior_document_id
                )
            )
        ):
            raise ValueError("timeline prior role conflicts with prior document")
        for state in self.document_states:
            expected_available = state.document_id in available
            expected_eligible = state.document_id in eligible
            expected_selected = state.document_id in retrieval
            expected_role: TemporalDocumentRole
            if state.document_id in future:
                expected_role = "FUTURE"
            elif state.document_id == self.current_document_id:
                expected_role = "CURRENT"
            elif state.document_id == self.prior_document_id:
                expected_role = "PRIOR"
            elif not expected_eligible:
                expected_role = "FILTERED_OUT"
            else:
                expected_role = "HISTORICAL"
            if (
                state.availability
                != ("AVAILABLE" if expected_available else "NOT_YET_AVAILABLE")
                or state.eligible_for_query != expected_eligible
                or state.selected_for_retrieval != expected_selected
                or state.role != expected_role
            ):
                raise ValueError("timeline state flags conflict with document sets")
        current_index = timeline_ids.index(self.current_document_id)
        chain_ids = timeline_ids[: current_index + 1]
        expected_pairs = tuple(
            (source, target) for target, source in pairwise(chain_ids)
        )
        actual_pairs = tuple(
            (edge.source_document_id, edge.target_document_id)
            for edge in self.progression_edges
        )
        if actual_pairs != expected_pairs:
            raise ValueError("PROGRESSES path is not the adjacent timeline prefix")
        timeline_by_id = {
            state.document_id: state for state in self.document_states
        }
        if any(
            edge.source_published_date
            != timeline_by_id[edge.source_document_id].published_date
            or edge.target_published_date
            != timeline_by_id[edge.target_document_id].published_date
            or edge.effective_at.date() > self.effective_as_of
            for edge in self.progression_edges
        ):
            raise ValueError("PROGRESSES edge dates conflict with the timeline")
        expected_relation_types: tuple[Literal["PROGRESSES"], ...] = (
            ("PROGRESSES",) if self.progression_edges else ()
        )
        if self.relation_types_applied != expected_relation_types:
            raise ValueError("applied relation types conflict with progression path")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(
            canonical_temporal_as_of_resolution_bytes(self)
        ).hexdigest()


def load_temporal_as_of_config(path: Path) -> TemporalAsOfConfig:
    resolved = path.expanduser().resolve()
    if not resolved.is_file():
        raise TemporalAsOfError(
            f"temporal As-Of config {resolved} does not exist"
        )
    try:
        payload = resolved.read_bytes()
    except OSError as error:
        raise TemporalAsOfError(
            f"temporal As-Of config {resolved} cannot be read"
        ) from error
    try:
        config = TemporalAsOfConfig.model_validate_json(payload)
    except ValidationError as error:
        raise TemporalAsOfError(
            f"temporal As-Of config {resolved} is invalid"
        ) from error
    if canonical_temporal_as_of_config_bytes(config) != payload:
        raise TemporalAsOfIntegrityError(
            "temporal As-Of config bytes are not canonical"
        )
    return config


def canonical_temporal_as_of_config_bytes(
    config: TemporalAsOfConfig,
) -> bytes:
    payload = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def canonical_temporal_as_of_resolution_bytes(
    resolution: TemporalAsOfResolution,
) -> bytes:
    payload = json.dumps(
        resolution.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()


def resolve_temporal_as_of(
    *,
    query: QueryResolution,
    corpus: TemporalCorpusManifest,
    documents: Mapping[str, TemporalDocumentDescriptor],
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator],
    config: TemporalAsOfConfig,
    reference_date: date,
) -> TemporalAsOfResolution:
    """Resolve one evidence-backed event chain at a deterministic cutoff."""

    if (
        query.status != "EXECUTE"
        or query.route != "temporal_rag"
        or query.company_code is None
    ):
        raise TemporalAsOfError(
            "Temporal As-Of resolution requires an executable temporal query"
        )
    _validate_upstream(config, corpus=corpus)
    event = _select_event(
        corpus,
        company_code=query.company_code,
        event_type=config.resolution.supported_event_type,
    )
    requested_as_of, effective_as_of, as_of_source = _resolve_cutoff(
        query,
        reference_date=reference_date,
    )
    ordered_documents = _ordered_event_documents(
        event,
        documents=documents,
    )
    available_documents = tuple(
        document
        for document in ordered_documents
        if document.published_date <= effective_as_of
    )
    future_documents = tuple(
        document
        for document in ordered_documents
        if document.published_date > effective_as_of
    )
    eligible_documents = tuple(
        document
        for document in available_documents
        if (
            not query.document_types
            or document.document_type in query.document_types
        )
        and (
            query.temporal.published_from is None
            or document.published_date >= query.temporal.published_from
        )
        and (
            query.temporal.published_to is None
            or document.published_date <= query.temporal.published_to
        )
    )
    if not eligible_documents:
        raise TemporalAsOfNoDocumentError(
            "No event-chain document is eligible by the requested As-Of cutoff"
        )

    current = eligible_documents[-1]
    prior = eligible_documents[-2] if len(eligible_documents) > 1 else None
    mode = _resolve_mode(query, config=config)
    retrieval_documents = (
        (current, prior)
        if mode == "PROGRESSION_COMPARE" and prior is not None
        else (current,)
    )
    chain_documents = tuple(
        document
        for document in available_documents
        if document.published_date <= current.published_date
    )
    progression_edges = _resolve_progression_path(
        event,
        chain_documents=chain_documents,
        corpus=corpus,
        relation_evidence=relation_evidence,
        config=config,
        effective_as_of=effective_as_of,
    )
    eligible_ids = {document.document_id for document in eligible_documents}
    retrieval_ids = {
        document.document_id for document in retrieval_documents
    }
    document_states = tuple(
        TemporalDocumentState(
            document_id=document.document_id,
            document_type=document.document_type,
            report_period=document.report_period,
            published_date=document.published_date,
            availability=(
                "AVAILABLE"
                if document.published_date <= effective_as_of
                else "NOT_YET_AVAILABLE"
            ),
            role=_document_role(
                document,
                current=current,
                prior=prior,
                effective_as_of=effective_as_of,
                eligible_ids=eligible_ids,
            ),
            eligible_for_query=document.document_id in eligible_ids,
            selected_for_retrieval=document.document_id in retrieval_ids,
        )
        for document in ordered_documents
    )
    applied_relation_types: tuple[Literal["PROGRESSES"], ...] = (
        ("PROGRESSES",) if progression_edges else ()
    )
    assumptions = [
        (
            "Only documents published on or before "
            f"{effective_as_of.isoformat()} are available to this resolution."
        ),
        (
            "Current means the latest query-eligible filing by publication "
            "date, not legal supersession of earlier filings."
        ),
        (
            "Only source-backed PROGRESSES relations are applied; correction, "
            "supersession, cancellation, and conflict resolution are unavailable."
        ),
        (
            "Relation effective times use calendar-day granularity because "
            "the source corpus has no intraday publication timestamps."
        ),
    ]
    if as_of_source == "REFERENCE_DATE":
        assumptions.append(
            "No explicit cutoff was supplied; the deterministic request "
            f"reference date {reference_date.isoformat()} is used."
        )

    return TemporalAsOfResolution(
        schema_version="1.0",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        mode=mode,
        company_code=query.company_code,
        event_id=event.event_id,
        event_status=event.status,
        requested_as_of=requested_as_of,
        effective_as_of=effective_as_of,
        as_of_source=as_of_source,
        available_document_ids=tuple(
            document.document_id for document in available_documents
        ),
        eligible_document_ids=tuple(
            document.document_id for document in eligible_documents
        ),
        excluded_future_document_ids=tuple(
            document.document_id for document in future_documents
        ),
        current_document_id=current.document_id,
        prior_document_id=prior.document_id if prior is not None else None,
        retrieval_document_ids=tuple(
            document.document_id for document in retrieval_documents
        ),
        document_states=document_states,
        progression_edges=progression_edges,
        relation_types_applied=applied_relation_types,
        correction_resolution_applied=False,
        supersession_resolution_applied=False,
        cancellation_resolution_applied=False,
        conflict_resolution_applied=False,
        assumptions=tuple(assumptions),
    )


def _validate_upstream(
    config: TemporalAsOfConfig,
    *,
    corpus: TemporalCorpusManifest,
) -> None:
    upstream = config.upstream
    if (
        upstream.corpus_id != corpus.corpus_id
        or upstream.corpus_version != corpus.corpus_version
        or upstream.corpus_fingerprint != corpus.fingerprint
    ):
        raise TemporalAsOfIntegrityError(
            "Temporal As-Of Config conflicts with the frozen corpus"
        )


def _select_event(
    corpus: TemporalCorpusManifest,
    *,
    company_code: str,
    event_type: str,
) -> CorporateEvent:
    matches = tuple(
        event
        for event in corpus.events
        if event.company_code == company_code
        and event.event_type == event_type
    )
    if len(matches) != 1:
        raise TemporalAsOfIntegrityError(
            "Temporal query must resolve exactly one supported event chain"
        )
    return matches[0]


def _resolve_cutoff(
    query: QueryResolution,
    *,
    reference_date: date,
) -> tuple[date | None, date, TemporalAsOfSource]:
    if query.temporal.as_of is not None:
        return (
            query.temporal.as_of,
            query.temporal.as_of,
            "EXPLICIT_AS_OF",
        )
    if query.temporal.published_to is not None:
        return (
            None,
            query.temporal.published_to,
            "PUBLISHED_TO",
        )
    return None, reference_date, "REFERENCE_DATE"


def _ordered_event_documents(
    event: CorporateEvent,
    *,
    documents: Mapping[str, TemporalDocumentDescriptor],
) -> tuple[TemporalDocumentDescriptor, ...]:
    try:
        values = tuple(documents[document_id] for document_id in event.document_ids)
    except KeyError as error:
        raise TemporalAsOfIntegrityError(
            "Temporal event references a document missing from the online corpus"
        ) from error
    if any(document.company_code != event.company_code for document in values):
        raise TemporalAsOfIntegrityError(
            "Temporal event document crosses the company boundary"
        )
    expected = tuple(
        sorted(
            values,
            key=lambda item: (item.published_date, item.document_id),
        )
    )
    if values != expected:
        raise TemporalAsOfIntegrityError(
            "Temporal event documents are not in canonical publication order"
        )
    return values


def _resolve_mode(
    query: QueryResolution,
    *,
    config: TemporalAsOfConfig,
) -> TemporalResolutionMode:
    folded = query.normalized_query.casefold()
    if any(term.casefold() in folded for term in config.query_policy.comparison_terms):
        return "PROGRESSION_COMPARE"
    if query.temporal.latest_only:
        return "LATEST_STATE"
    return "STATE_AS_OF"


def _resolve_progression_path(
    event: CorporateEvent,
    *,
    chain_documents: tuple[TemporalDocumentDescriptor, ...],
    corpus: TemporalCorpusManifest,
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator],
    config: TemporalAsOfConfig,
    effective_as_of: date,
) -> tuple[TemporalProgressionEdge, ...]:
    relations = tuple(
        relation
        for relation in corpus.relations
        if relation.event_id == event.event_id
        and relation.relation_type
        in config.resolution.supported_relation_types
        and relation.effective_at.date() <= effective_as_of
    )
    relation_by_pair = {
        (relation.source_document_id, relation.target_document_id): relation
        for relation in relations
    }
    edges: list[TemporalProgressionEdge] = []
    for target, source in pairwise(chain_documents):
        relation = relation_by_pair.get(
            (source.document_id, target.document_id)
        )
        if relation is None:
            raise TemporalAsOfIntegrityError(
                "Temporal event chain is missing an adjacent PROGRESSES edge"
            )
        edges.append(
            _progression_edge(
                relation,
                source=source,
                target=target,
                relation_evidence=relation_evidence,
            )
        )
    return tuple(edges)


def _progression_edge(
    relation: DocumentRelation,
    *,
    source: TemporalDocumentDescriptor,
    target: TemporalDocumentDescriptor,
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator],
) -> TemporalProgressionEdge:
    locator = relation_evidence.get(relation.evidence_block_id)
    if locator is None or locator.block_id != relation.evidence_block_id:
        raise TemporalAsOfIntegrityError(
            "Applied PROGRESSES relation lacks a verified Evidence locator"
        )
    if source.published_date <= target.published_date:
        raise TemporalAsOfIntegrityError(
            "Applied PROGRESSES relation is not chronological"
        )
    if relation.effective_at.date() < source.published_date:
        raise TemporalAsOfIntegrityError(
            "Applied relation is effective before source publication"
        )
    return TemporalProgressionEdge(
        relation_id=relation.relation_id,
        relation_type="PROGRESSES",
        source_document_id=source.document_id,
        target_document_id=target.document_id,
        source_published_date=source.published_date,
        target_published_date=target.published_date,
        effective_at=relation.effective_at,
        evidence_block_id=relation.evidence_block_id,
        evidence_page_number=locator.page_number,
        evidence_chunk_ids=locator.chunk_ids,
        rationale=relation.rationale,
    )


def _document_role(
    document: TemporalDocumentDescriptor,
    *,
    current: TemporalDocumentDescriptor,
    prior: TemporalDocumentDescriptor | None,
    effective_as_of: date,
    eligible_ids: set[str],
) -> TemporalDocumentRole:
    if document.published_date > effective_as_of:
        return "FUTURE"
    if document.document_id == current.document_id:
        return "CURRENT"
    if prior is not None and document.document_id == prior.document_id:
        return "PRIOR"
    if document.document_id not in eligible_ids:
        return "FILTERED_OUT"
    return "HISTORICAL"
