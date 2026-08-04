"""Build trusted M15 AnswerInputPack objects from validated retrieval/tool output."""

from datetime import date
from typing import Literal, cast

from alphalens_core.agent import (
    CalculateEventReturnToolOutput,
    InspectDocumentArtifactToolOutput,
    QueryMarketDataToolOutput,
    SearchDocumentsToolOutput,
)
from alphalens_core.answer.models import (
    AnswerInputPack,
    AnswerRect,
    AnswerSourceSpan,
    CalculationAnswerEvidence,
    DocumentAnswerEvidence,
)
from alphalens_core.retrieval import ContextPack


def build_agent_answer_input(
    *,
    query: str,
    as_of: date,
    agent_config_fingerprint: str,
    search: SearchDocumentsToolOutput,
    artifact: InspectDocumentArtifactToolOutput,
    market: QueryMarketDataToolOutput,
    calculation: CalculateEventReturnToolOutput,
) -> AnswerInputPack:
    """Bind the four validated M14 outputs into one immutable Answer input."""

    selected = next(
        (
            evidence
            for evidence in search.evidence
            if evidence.evidence_id == search.selected_evidence_id
        ),
        None,
    )
    if selected is None:
        raise ValueError("selected Agent Evidence is absent from search output")
    if (
        artifact.evidence_id != selected.evidence_id
        or artifact.document_id != selected.document_id
        or artifact.page_number != selected.page_number
    ):
        raise ValueError("artifact inspection does not match selected Evidence")
    if (
        market.symbol != calculation.symbol
        or market.benchmark != calculation.benchmark
    ):
        raise ValueError("market and calculation outputs do not share identity")
    document = DocumentAnswerEvidence(
        evidence_id=selected.evidence_id,
        document_id=selected.document_id,
        company_code=search.company_code,
        title=selected.title,
        published_date=selected.published_date,
        page_number=selected.page_number,
        section_path=selected.section_path,
        quote=selected.quote,
        content_url=artifact.content_url,
        source_spans=tuple(
            AnswerSourceSpan(
                block_id=span.block_id,
                page_index=span.page_index,
                page_number=span.page_number,
                start_char=span.start_char,
                end_char=span.end_char,
                bbox=AnswerRect(
                    x0=span.bbox.x0,
                    y0=span.bbox.y0,
                    x1=span.bbox.x1,
                    y1=span.bbox.y1,
                ),
            )
            for span in selected.source_spans
        ),
    )
    calculation_evidence = CalculationAnswerEvidence(
        evidence_id="C1",
        symbol=calculation.symbol,
        benchmark=calculation.benchmark,
        method=calculation.method,
        market_data_dataset_version=market.dataset_version,
        market_data_fingerprint=market.dataset_fingerprint,
        publication_date=calculation.publication_date,
        baseline_date=calculation.baseline_date,
        event_session_date=calculation.event_session_date,
        end_date=calculation.end_date,
        window_sessions=calculation.window_sessions,
        symbol_return=calculation.symbol_return,
        benchmark_return=calculation.benchmark_return,
        excess_return=calculation.excess_return,
        formula=calculation.formula,
        assumptions=calculation.assumptions,
    )
    assumptions = tuple(
        dict.fromkeys((*search.assumptions, *calculation.assumptions))
    )
    return AnswerInputPack(
        schema_version="1.0",
        input_mode="agent_event_return",
        query=query,
        company_code=search.company_code,
        as_of=as_of,
        current_document_id=search.current_document_id,
        current_document_published_date=(
            search.current_document_published_date
        ),
        context_fingerprint=search.context_fingerprint,
        agent_config_fingerprint=agent_config_fingerprint,
        document_evidence=(document,),
        calculation_evidence=(calculation_evidence,),
        allowed_evidence_ids=(document.evidence_id, calculation_evidence.evidence_id),
        assumptions=assumptions,
    )


def build_context_answer_input(
    *,
    query: str,
    as_of: date,
    current_document_id: str,
    current_document_published_date: date,
    agent_config_fingerprint: str,
    context_pack: ContextPack,
) -> AnswerInputPack:
    """Represent a validated text/temporal ContextPack in the M15 contract."""

    if context_pack.company_code not in {"AAPL", "NVDA"}:
        raise ValueError("Answer ContextPack company is unsupported")
    documents = tuple(
        DocumentAnswerEvidence(
            evidence_id=evidence.evidence_id,
            document_id=evidence.document_id,
            company_code=cast(
                Literal["AAPL", "NVDA"],
                context_pack.company_code,
            ),
            title=evidence.title,
            published_date=evidence.published_date,
            page_number=evidence.page_number,
            section_path=evidence.section_path,
            quote=evidence.quote,
            content_url=(
                f"/api/v1/documents/{evidence.document_id}/content"
            ),
            source_spans=tuple(
                AnswerSourceSpan(
                    block_id=span.block_id,
                    page_index=span.page_index,
                    page_number=span.page_number,
                    start_char=span.start_char,
                    end_char=span.end_char,
                    bbox=AnswerRect(
                        x0=span.bbox.x0,
                        y0=span.bbox.y0,
                        x1=span.bbox.x1,
                        y1=span.bbox.y1,
                    ),
                )
                for span in evidence.source_spans
            ),
        )
        for group in context_pack.evidence_groups
        for evidence in group.evidence
    )
    mode = (
        "temporal_retrieval"
        if context_pack.route == "temporal_rag"
        else "text_retrieval"
    )
    return AnswerInputPack(
        schema_version="1.0",
        input_mode=mode,
        query=query,
        company_code=cast(
            Literal["AAPL", "NVDA"],
            context_pack.company_code,
        ),
        as_of=as_of,
        current_document_id=current_document_id,
        current_document_published_date=current_document_published_date,
        context_fingerprint=context_pack.fingerprint,
        agent_config_fingerprint=agent_config_fingerprint,
        document_evidence=documents,
        calculation_evidence=(),
        allowed_evidence_ids=tuple(
            item.evidence_id for item in documents
        ),
        assumptions=context_pack.assumptions,
    )
