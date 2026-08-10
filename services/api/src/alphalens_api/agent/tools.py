"""Server-owned implementations of the four M14 typed tools."""

from typing import Literal, cast

from alphalens_core.agent import (
    AgentContractError,
    AgentEvidenceSelectionPolicy,
    AgentToolExecutionError,
    CalculateEventReturnToolInput,
    FilingEventMarketSnapshot,
    InspectDocumentArtifactToolInput,
    InspectDocumentArtifactToolOutput,
    QueryMarketDataToolInput,
    QueryMarketDataToolOutput,
    SearchDocumentsToolInput,
    SearchDocumentsToolOutput,
    SearchToolEvidence,
    ToolExecutionContext,
    ToolInput,
    ToolName,
    ToolOutput,
    ToolRect,
    ToolSourceSpan,
    calculate_event_return,
    query_market_snapshot,
    validate_supported_event_document,
)

from alphalens_api.market import MarketSqlQueryError, SqlMarketQueryRepository
from alphalens_api.retrieval.online_schemas import ControlledQueryRequest
from alphalens_api.retrieval.online_service import (
    ControlledOnlineRetrievalService,
    ControlledRetrievalApiError,
)


class SearchDocumentsToolAdapter:
    """Wrap the existing M13 service behind a narrower Agent contract."""

    def __init__(
        self,
        retrieval_service: ControlledOnlineRetrievalService,
        *,
        evidence_selection: AgentEvidenceSelectionPolicy,
    ) -> None:
        self._retrieval_service = retrieval_service
        self._evidence_selection = evidence_selection

    @property
    def name(self) -> ToolName:
        return "search_documents"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        if not isinstance(arguments, SearchDocumentsToolInput):
            raise AgentToolExecutionError(
                code="agent_search_input_type_error",
                message="search_documents received the wrong input type",
            )
        try:
            response = self._retrieval_service.query(
                ControlledQueryRequest(
                    query=arguments.query,
                    company_code=arguments.company_codes[0],
                    document_types=arguments.document_types,
                    published_from=context.published_from,
                    published_to=context.published_to,
                    as_of=arguments.as_of,
                )
            )
        except ControlledRetrievalApiError as error:
            raise AgentToolExecutionError(
                code=f"agent_search_{error.code}",
                message=error.public_message,
            ) from error
        temporal = response.temporal_resolution
        context_pack = response.context_pack
        if (
            response.status != "ONLINE_RETRIEVAL_COMPLETED"
            or response.query.route != "temporal_rag"
            or temporal is None
            or context_pack is None
        ):
            raise AgentToolExecutionError(
                code="agent_search_not_answerable",
                message=(
                    "search_documents did not return a validated Temporal "
                    "ContextPack"
                ),
            )
        evidence = tuple(
            sorted(
                (
                    SearchToolEvidence(
                        evidence_id=item.evidence_id,
                        retrieval_rank=item.retrieval_rank,
                        retrieval_score=item.retrieval_score,
                        document_id=item.document_id,
                        title=item.title,
                        published_date=item.published_date,
                        page_number=item.page_number,
                        section_path=item.section_path,
                        quote=item.quote,
                        source_spans=tuple(
                            ToolSourceSpan(
                                block_id=span.block_id,
                                page_index=span.page_index,
                                page_number=span.page_number,
                                start_char=span.start_char,
                                end_char=span.end_char,
                                bbox=ToolRect(
                                    x0=span.bbox.x0,
                                    y0=span.bbox.y0,
                                    x1=span.bbox.x1,
                                    y1=span.bbox.y1,
                                ),
                            )
                            for span in item.source_spans
                        ),
                        matched_event_terms=_matched_event_terms(
                            section_path=item.section_path,
                            quote=item.quote,
                            required_terms=(
                                self._evidence_selection.required_any_terms
                            ),
                        ),
                    )
                    for group in context_pack.evidence_groups
                    for item in group.evidence
                    if item.document_id == temporal.current_document_id
                ),
                key=lambda item: item.retrieval_rank,
            )
        )
        if not evidence:
            raise AgentToolExecutionError(
                code="agent_search_current_evidence_missing",
                message=(
                    "ContextPack has no Evidence from the current As-Of Filing"
                ),
            )
        eligible_evidence = tuple(
            item
            for item in evidence
            if len(item.matched_event_terms)
            >= self._evidence_selection.minimum_matched_terms
        )
        if not eligible_evidence:
            raise AgentToolExecutionError(
                code="agent_search_event_evidence_missing",
                message=(
                    "ContextPack did not return current-Filing Evidence that "
                    "supports the share-repurchase event"
                ),
            )
        selected_evidence = min(
            eligible_evidence,
            key=lambda item: item.retrieval_rank,
        )
        coverage = context_pack.coverage[0]
        if coverage.status != "COVERED":
            raise AgentToolExecutionError(
                code="agent_search_coverage_missing",
                message="ContextPack query Evidence coverage is missing",
            )
        current_state = next(
            (
                state
                for state in temporal.document_states
                if state.document_id == temporal.current_document_id
            ),
            None,
        )
        if current_state is None:
            raise AgentToolExecutionError(
                code="agent_search_current_document_missing",
                message="Temporal result has no current document descriptor",
            )
        company_code = response.query.company_code
        if company_code not in {"AAPL", "NVDA"}:
            raise AgentToolExecutionError(
                code="agent_search_company_invalid",
                message="controlled retrieval returned an unsupported company",
            )
        return SearchDocumentsToolOutput(
            retrieval_trace_id=response.trace_id,
            route="temporal_rag",
            company_code=cast(
                Literal["AAPL", "NVDA"],
                company_code,
            ),
            current_document_id=temporal.current_document_id,
            current_document_published_date=current_state.published_date,
            context_fingerprint=context_pack.fingerprint,
            coverage_status="COVERED",
            selected_evidence_id=selected_evidence.evidence_id,
            evidence_selection_strategy=(
                self._evidence_selection.strategy
            ),
            evidence=evidence,
            assumptions=context_pack.assumptions,
        )


class InspectDocumentArtifactToolAdapter:
    """Inspect only Evidence produced by this task's prior search call."""

    @property
    def name(self) -> ToolName:
        return "inspect_document_artifact"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        if not isinstance(arguments, InspectDocumentArtifactToolInput):
            raise AgentToolExecutionError(
                code="agent_artifact_input_type_error",
                message="inspect_document_artifact received the wrong input type",
            )
        search = context.require(arguments.search_call_id)
        if not isinstance(search, SearchDocumentsToolOutput):
            raise AgentToolExecutionError(
                code="agent_artifact_search_dependency_invalid",
                message="artifact inspection requires a validated search output",
            )
        evidence = next(
            (
                item
                for item in search.evidence
                if item.evidence_id == arguments.evidence_id
            ),
            None,
        )
        if evidence is None:
            raise AgentToolExecutionError(
                code="agent_artifact_evidence_not_returned",
                message=(
                    "artifact inspection cannot access Evidence outside the "
                    "current task"
                ),
            )
        span = evidence.source_spans[0]
        return InspectDocumentArtifactToolOutput(
            evidence_id=evidence.evidence_id,
            document_id=evidence.document_id,
            page_index=span.page_index,
            page_number=span.page_number,
            block_id=span.block_id,
            bbox=span.bbox,
            quote=evidence.quote,
            content_url=(
                f"/api/v1/documents/{evidence.document_id}/content"
            ),
            source_span_count=len(evidence.source_spans),
        )


class QueryMarketDataToolAdapter:
    """Read aligned prices from the committed snapshot without network access."""

    def __init__(
        self,
        *,
        snapshot: FilingEventMarketSnapshot,
        maximum_calendar_span_days: int,
    ) -> None:
        self._snapshot = snapshot
        self._maximum_calendar_span_days = maximum_calendar_span_days

    @property
    def name(self) -> ToolName:
        return "query_market_data"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        if not isinstance(arguments, QueryMarketDataToolInput):
            raise AgentToolExecutionError(
                code="agent_market_input_type_error",
                message="query_market_data received the wrong input type",
            )
        search = context.require("call_01_search_documents")
        if not isinstance(search, SearchDocumentsToolOutput):
            raise AgentToolExecutionError(
                code="agent_market_search_dependency_invalid",
                message="market data requires a validated search output",
            )
        try:
            validate_supported_event_document(
                self._snapshot,
                document_id=search.current_document_id,
                company_code=search.company_code,
                published_date=search.current_document_published_date,
                benchmark=arguments.benchmark,
            )
            return query_market_snapshot(
                self._snapshot,
                arguments,
                maximum_calendar_span_days=self._maximum_calendar_span_days,
            )
        except AgentContractError as error:
            raise AgentToolExecutionError(
                code="agent_market_snapshot_unavailable",
                message=str(error),
            ) from error


class SqlQueryMarketDataToolAdapter:
    """Execute the M18 allowlisted template through a read-only DB role."""

    def __init__(self, repository: SqlMarketQueryRepository) -> None:
        self._repository = repository

    @property
    def name(self) -> ToolName:
        return "query_market_data"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        if not isinstance(arguments, QueryMarketDataToolInput):
            raise AgentToolExecutionError(
                code="agent_market_input_type_error",
                message="query_market_data received the wrong input type",
            )
        search = context.require("call_01_search_documents")
        if not isinstance(search, SearchDocumentsToolOutput):
            raise AgentToolExecutionError(
                code="agent_market_search_dependency_invalid",
                message="market data requires a validated search output",
            )
        if context.task_id is None or context.call_id is None:
            raise AgentToolExecutionError(
                code="agent_market_sql_context_missing",
                message="SQL market query requires durable Task and call identity",
            )
        try:
            return self._repository.query_aligned_window(
                arguments,
                document_id=search.current_document_id,
                published_date=search.current_document_published_date,
                task_id=context.task_id,
                call_id=context.call_id,
                retry_count=context.retry_count,
            )
        except MarketSqlQueryError as error:
            raise AgentToolExecutionError(
                code=error.code,
                message=error.message,
            ) from error


class CalculateEventReturnToolAdapter:
    """Run the fixed event-return formula over a prior market-data result."""

    @property
    def name(self) -> ToolName:
        return "calculate_event_return"

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput:
        if not isinstance(arguments, CalculateEventReturnToolInput):
            raise AgentToolExecutionError(
                code="agent_calculation_input_type_error",
                message="calculate_event_return received the wrong input type",
            )
        market = context.require(arguments.market_data_call_id)
        search = context.require("call_01_search_documents")
        if not isinstance(market, QueryMarketDataToolOutput):
            raise AgentToolExecutionError(
                code="agent_calculation_market_dependency_invalid",
                message="calculation requires a validated market-data output",
            )
        if not isinstance(search, SearchDocumentsToolOutput):
            raise AgentToolExecutionError(
                code="agent_calculation_search_dependency_invalid",
                message="calculation requires a validated search output",
            )
        if arguments.publication_date != search.current_document_published_date:
            raise AgentToolExecutionError(
                code="agent_calculation_event_date_mismatch",
                message=(
                    "calculation publication date differs from the selected "
                    "Filing"
                ),
            )
        try:
            return calculate_event_return(market, arguments)
        except AgentContractError as error:
            raise AgentToolExecutionError(
                code="agent_calculation_window_invalid",
                message=str(error),
            ) from error


def _matched_event_terms(
    *,
    section_path: tuple[str, ...],
    quote: str,
    required_terms: tuple[str, ...],
) -> tuple[str, ...]:
    searchable = " ".join((*section_path, quote)).casefold()
    return tuple(term for term in required_terms if term in searchable)
