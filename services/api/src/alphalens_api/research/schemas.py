"""Public schemas for the M1 research fixture."""

from datetime import date
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from alphalens_api.errors import ApiErrorDetail, ApiErrorResponse


class ResearchApiModel(BaseModel):
    """Base model for camel-cased, immutable research API contracts."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        frozen=True,
        populate_by_name=True,
    )


class ResearchFilters(ResearchApiModel):
    """Filters accepted by the deterministic fixture endpoint."""

    company_codes: tuple[str, ...] = ()
    date_from: date | None = None
    date_to: date | None = None
    as_of: date | None = None
    event_types: tuple[str, ...] = ()
    document_types: tuple[str, ...] = ()
    benchmark: str | None = None
    window_sessions: int | None = Field(default=None, ge=1, le=20)

    @model_validator(mode="after")
    def validate_filters(self) -> "ResearchFilters":
        if len(self.company_codes) != len(set(self.company_codes)):
            raise ValueError("companyCodes cannot contain duplicates")
        if len(self.event_types) != len(set(self.event_types)):
            raise ValueError("eventTypes cannot contain duplicates")
        if len(self.document_types) != len(set(self.document_types)):
            raise ValueError("documentTypes cannot contain duplicates")
        if (
            self.date_from is not None
            and self.date_to is not None
            and self.date_from > self.date_to
        ):
            raise ValueError("dateFrom cannot be after dateTo")
        if self.as_of is not None:
            if self.date_from is not None and self.as_of < self.date_from:
                raise ValueError("asOf cannot be before dateFrom")
            if self.date_to is not None and self.as_of > self.date_to:
                raise ValueError("asOf cannot be after dateTo")
        return self


class ResearchTaskCreateRequest(ResearchApiModel):
    """Request used to execute the single M1 fixture."""

    query: str = Field(min_length=1, max_length=500)
    filters: ResearchFilters = Field(default_factory=ResearchFilters)
    mode: Literal["fixture"] = "fixture"


class ResearchTaskCreatedResponse(ResearchApiModel):
    """Stable handle returned after the synchronous fixture completes."""

    task_id: str
    status: Literal["COMPLETED"]
    snapshot_url: str
    events_url: None = None


class Claim(ResearchApiModel):
    """A structured answer claim backed by server-issued evidence IDs."""

    claim_id: str
    text: str
    evidence_ids: list[str]
    support_status: Literal[
        "SUPPORTED",
        "PARTIALLY_SUPPORTED",
        "CONFLICTED",
    ]


class ResearchAnswer(ResearchApiModel):
    """Validated answer object rendered by the workbench."""

    status: Literal[
        "ANSWERABLE",
        "PARTIAL",
        "CONFLICTED",
        "UNANSWERABLE",
        "CLARIFICATION_REQUIRED",
    ]
    summary: str
    claims: list[Claim]
    calculations: list[str]
    assumptions: list[str]
    conflicts: list[str]
    limitations: list[str]


class Citation(ResearchApiModel):
    """Server-resolved source location for one claim."""

    citation_id: str
    claim_id: str
    evidence_id: str
    document_id: str
    block_id: str
    page_number: int = Field(ge=1)
    page_label: str
    quote: str


class SourceDocument(ResearchApiModel):
    """Public filing metadata attached to the fixture answer."""

    document_id: str
    company_code: str
    company_name: str
    title: str
    document_type: str
    published_date: date
    source_name: str
    source_url: AnyHttpUrl
    source_hash: str
    content_url: str
    content_available: bool


class ResearchExecution(ResearchApiModel):
    """Machine-readable disclosure of which M1 capabilities actually ran."""

    mode: Literal["deterministic_fixture"]
    retrieval_performed: Literal[False]
    model_called: Literal[False]
    citation_resolution: Literal["server_fixture"]


class TraceStep(ResearchApiModel):
    """Deterministic trace entry shown in the M1 workbench."""

    sequence: int = Field(ge=1)
    code: str
    label: str
    detail: str
    status: Literal["COMPLETED"]


class ResearchTaskSnapshot(ResearchApiModel):
    """Completed task snapshot returned by the fixture service."""

    task_id: str
    trace_id: str
    schema_version: Literal["1.0"]
    query: str
    route: Literal["fixture"]
    status: Literal["COMPLETED"]
    answer: ResearchAnswer
    citations: list[Citation]
    documents: list[SourceDocument]
    execution: ResearchExecution
    trace: list[TraceStep]


class CitationDetail(ResearchApiModel):
    """Resolved citation plus the public source document."""

    citation: Citation
    document: SourceDocument


__all__ = [
    "ApiErrorDetail",
    "ApiErrorResponse",
    "Citation",
    "CitationDetail",
    "Claim",
    "ResearchAnswer",
    "ResearchExecution",
    "ResearchFilters",
    "ResearchTaskCreateRequest",
    "ResearchTaskCreatedResponse",
    "ResearchTaskSnapshot",
    "SourceDocument",
    "TraceStep",
]
