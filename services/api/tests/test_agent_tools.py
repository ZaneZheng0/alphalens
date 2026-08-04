from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from alphalens_api.agent.tools import SearchDocumentsToolAdapter
from alphalens_core.agent import (
    AgentToolExecutionError,
    SearchDocumentsToolInput,
    ToolExecutionContext,
    load_single_agent_config,
)


class _RetrievalService:
    def __init__(self, response: SimpleNamespace) -> None:
        self.response = response

    def query(self, request: object) -> SimpleNamespace:
        del request
        return self.response


def test_search_tool_selects_best_event_relevant_current_evidence(
) -> None:
    project_root = _project_root()
    config = load_single_agent_config(
        project_root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    adapter = SearchDocumentsToolAdapter(
        _RetrievalService(
            _response(
                (
                    _evidence(
                        evidence_id="E1",
                        rank=1,
                        page_number=80,
                        section_path=("Item 6. Exhibits",),
                        quote="Date: August 28, 2024.",
                    ),
                    _evidence(
                        evidence_id="E2",
                        rank=2,
                        page_number=20,
                        section_path=("Capital Return Program",),
                        quote=(
                            "The company repurchased shares and disclosed "
                            "available authorization."
                        ),
                    ),
                )
            )
        ),
        evidence_selection=config.evidence_selection,
    )

    output = adapter.invoke(
        SearchDocumentsToolInput(
            query=(
                "As of 2024-08-28, what share repurchase activity did NVDA "
                "disclose?"
            ),
            company_codes=("NVDA",),
            as_of=date(2024, 8, 28),
        ),
        ToolExecutionContext(results={}),
    )

    assert output.selected_evidence_id == "E2"
    assert output.evidence[0].matched_event_terms == ()
    assert output.evidence[1].matched_event_terms == (
        "repurchase",
        "authorization",
        "capital return",
    )


def test_search_tool_fails_closed_without_event_evidence() -> None:
    project_root = _project_root()
    config = load_single_agent_config(
        project_root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    adapter = SearchDocumentsToolAdapter(
        _RetrievalService(
            _response(
                (
                    _evidence(
                        evidence_id="E1",
                        rank=1,
                        page_number=80,
                        section_path=("Item 6. Exhibits",),
                        quote="Date: August 28, 2024.",
                    ),
                )
            )
        ),
        evidence_selection=config.evidence_selection,
    )

    with pytest.raises(AgentToolExecutionError) as error:
        adapter.invoke(
            SearchDocumentsToolInput(
                query=(
                    "As of 2024-08-28, what share repurchase activity did "
                    "NVDA disclose?"
                ),
                company_codes=("NVDA",),
                as_of=date(2024, 8, 28),
            ),
            ToolExecutionContext(results={}),
        )

    assert error.value.code == "agent_search_event_evidence_missing"


def _response(evidence: tuple[SimpleNamespace, ...]) -> SimpleNamespace:
    return SimpleNamespace(
        status="ONLINE_RETRIEVAL_COMPLETED",
        trace_id="1" * 64,
        query=SimpleNamespace(route="temporal_rag", company_code="NVDA"),
        temporal_resolution=SimpleNamespace(
            current_document_id="document_nvidia_fy2025_q2_10q",
            document_states=(
                SimpleNamespace(
                    document_id="document_nvidia_fy2025_q2_10q",
                    published_date=date(2024, 8, 28),
                ),
            ),
        ),
        context_pack=SimpleNamespace(
            fingerprint="2" * 64,
            evidence_groups=(SimpleNamespace(evidence=evidence),),
            coverage=(
                SimpleNamespace(
                    status="COVERED",
                    evidence_ids=tuple(item.evidence_id for item in evidence),
                ),
            ),
            assumptions=("test",),
        ),
    )


def _evidence(
    *,
    evidence_id: str,
    rank: int,
    page_number: int,
    section_path: tuple[str, ...],
    quote: str,
) -> SimpleNamespace:
    return SimpleNamespace(
        evidence_id=evidence_id,
        retrieval_rank=rank,
        retrieval_score=1 / (60 + rank),
        document_id="document_nvidia_fy2025_q2_10q",
        title="NVIDIA FY2025 Q2 Form 10-Q",
        published_date=date(2024, 8, 28),
        page_number=page_number,
        section_path=section_path,
        quote=quote,
        source_spans=(
            SimpleNamespace(
                block_id=(
                    "block_document_nvidia_fy2025_q2_10q_"
                    f"p{page_number:04d}_b0001"
                ),
                page_index=page_number - 1,
                page_number=page_number,
                start_char=0,
                end_char=len(quote),
                bbox=SimpleNamespace(x0=0.1, y0=0.2, x1=0.9, y1=0.4),
            ),
        ),
    )


def _project_root() -> Path:
    return Path(__file__).resolve().parents[3]
