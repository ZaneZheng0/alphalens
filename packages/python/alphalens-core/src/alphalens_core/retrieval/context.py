"""Deterministic Parent/neighbor expansion and ContextPack compilation."""

from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, cast

from alphalens_core.chunks import ChildChunk, ParentChunk
from alphalens_core.retrieval.models import (
    ContextBudget,
    ContextCoverageItem,
    ContextEvidence,
    ContextEvidenceGroup,
    ContextPack,
    ControlledContextCompilerConfig,
    OnlineRetrievalResult,
    QueryResolution,
    RetrievalDocumentMetadata,
)


@dataclass(frozen=True)
class _ContextChoice:
    mode: Literal["parent_full", "child_window", "child_only"]
    text: str
    units: int
    neighbor_child_ids: tuple[str, ...]
    page_start: int
    page_end: int


@dataclass
class _PendingGroup:
    group_id: str
    parent: ParentChunk
    document: RetrievalDocumentMetadata
    choice: _ContextChoice
    evidence: list[ContextEvidence]


def compile_context_pack(
    *,
    query: QueryResolution,
    ranked_results: tuple[OnlineRetrievalResult, ...],
    children: Mapping[str, ChildChunk],
    parents: Mapping[str, ParentChunk],
    documents: Mapping[str, RetrievalDocumentMetadata],
    config: ControlledContextCompilerConfig,
    temporal_relation_resolution_applied: bool = False,
    additional_assumptions: tuple[str, ...] = (),
) -> ContextPack:
    """Build a bounded, deterministic server-owned ContextPack."""

    if query.status != "EXECUTE" or query.company_code is None:
        raise ValueError("ContextPack requires one executable routed query")
    if query.route not in {"text_rag", "temporal_rag"}:
        raise ValueError("ContextPack only supports executable M12 routes")
    executable_route = cast(
        Literal["text_rag", "temporal_rag"],
        query.route,
    )

    groups: OrderedDict[str, _PendingGroup] = OrderedDict()
    used_units = 0
    selected_evidence_count = 0
    seen_content: set[tuple[str, str]] = set()

    for result in ranked_results:
        if selected_evidence_count >= config.evidence_limit:
            break
        child = children.get(result.chunk_id)
        parent = parents.get(result.parent_chunk_id)
        document = documents.get(result.document_id)
        if child is None or parent is None or document is None:
            raise ValueError(
                f"Context source is missing for {result.chunk_id!r}"
            )
        _validate_context_identity(
            result,
            child=child,
            parent=parent,
            document=document,
        )
        dedupe_key = (document.document_id, child.content_hash)
        if dedupe_key in seen_content:
            continue

        pending = groups.get(parent.parent_chunk_id)
        if pending is None:
            if len(groups) >= config.parent_group_limit:
                continue
            remaining = config.budget_units - used_units
            choice = _choose_context(
                child=child,
                parent=parent,
                children=children,
                remaining_units=remaining,
                neighbor_window=config.neighbor_window,
            )
            if choice is None:
                continue
            pending = _PendingGroup(
                group_id=f"G{len(groups) + 1}",
                parent=parent,
                document=document,
                choice=choice,
                evidence=[],
            )
            groups[parent.parent_chunk_id] = pending
            used_units += choice.units

        evidence_id = f"{config.citation_prefix}{selected_evidence_count + 1}"
        pending.evidence.append(
            ContextEvidence(
                evidence_id=evidence_id,
                retrieval_rank=result.rank,
                retrieval_score=result.score,
                chunk_id=child.chunk_id,
                parent_chunk_id=parent.parent_chunk_id,
                document_id=document.document_id,
                company_code=document.company_code,
                title=document.title,
                document_type=document.document_type,
                report_period=document.report_period,
                published_date=document.published_date,
                page_number=child.page_number,
                section_path=child.section_path,
                quote=child.content,
                source_spans=child.source_spans,
            )
        )
        seen_content.add(dedupe_key)
        selected_evidence_count += 1

    compiled_groups = tuple(
        ContextEvidenceGroup(
            group_id=pending.group_id,
            parent_chunk_id=pending.parent.parent_chunk_id,
            document_id=pending.document.document_id,
            company_code=pending.document.company_code,
            title=pending.document.title,
            document_type=pending.document.document_type,
            report_period=pending.document.report_period,
            published_date=pending.document.published_date,
            section_path=pending.parent.section_path,
            page_start=pending.choice.page_start,
            page_end=pending.choice.page_end,
            context_mode=pending.choice.mode,
            context_text=pending.choice.text,
            context_units=pending.choice.units,
            neighbor_child_ids=pending.choice.neighbor_child_ids,
            evidence=tuple(pending.evidence),
        )
        for pending in groups.values()
    )
    evidence_ids = tuple(
        evidence.evidence_id
        for group in compiled_groups
        for evidence in group.evidence
    )
    coverage = (
        ContextCoverageItem(
            requirement="query_evidence",
            status="COVERED" if evidence_ids else "MISSING",
            evidence_ids=evidence_ids,
            note=(
                "At least one server-validated Child and expanded context is available."
                if evidence_ids
                else "No server-validated Child fit the ranked result and Context budget."
            ),
        ),
    )
    assumptions: list[str] = [
        "Context units use unicode-budget 1.0 and are not exact model tokens.",
        "Reranking is disabled because no M11 candidate passed the frozen gate.",
    ]
    if (
        query.temporal.as_of is not None
        and not temporal_relation_resolution_applied
    ):
        assumptions.append(
            "As-Of currently means filing publish_date is on or before the "
            f"cutoff {query.temporal.as_of.isoformat()}; relation/version "
            "resolution is not applied in M12."
        )
    if query.temporal.report_year is not None:
        assumptions.append(
            f"Report year {query.temporal.report_year} is retained as a parsed "
            "query attribute unless an explicit publication-date phrase made "
            "it a hard filter."
        )
    assumptions.extend(additional_assumptions)

    return ContextPack(
        schema_version="1.0",
        query=query.normalized_query,
        route=executable_route,
        company_code=query.company_code,
        coverage=coverage,
        evidence_groups=compiled_groups,
        assumptions=tuple(assumptions),
        allowed_citation_ids=evidence_ids,
        budget=ContextBudget(
            unit_name="unicode-budget",
            unit_version="1.0",
            maximum_units=config.budget_units,
            used_units=used_units,
            remaining_units=config.budget_units - used_units,
            exact_model_tokens=False,
        ),
        reranker_applied=False,
        temporal_relation_resolution_applied=(
            temporal_relation_resolution_applied
        ),
        answer_generation_allowed=False,
    )


def _choose_context(
    *,
    child: ChildChunk,
    parent: ParentChunk,
    children: Mapping[str, ChildChunk],
    remaining_units: int,
    neighbor_window: int,
) -> _ContextChoice | None:
    if parent.token_count <= remaining_units:
        neighbor_ids = _neighbor_ids(
            child.chunk_id,
            parent=parent,
            window=neighbor_window,
        )
        return _ContextChoice(
            mode="parent_full",
            text=parent.content,
            units=parent.token_count,
            neighbor_child_ids=neighbor_ids,
            page_start=parent.page_start,
            page_end=parent.page_end,
        )

    window_ids = _neighbor_ids(
        child.chunk_id,
        parent=parent,
        window=neighbor_window,
        include_self=True,
    )
    window_children = tuple(children[child_id] for child_id in window_ids)
    window_units = sum(item.contextualized_token_count for item in window_children)
    if window_units <= remaining_units:
        return _ContextChoice(
            mode="child_window",
            text="\n\n".join(
                f"{item.context_prefix}\n{item.content}"
                for item in window_children
            ),
            units=window_units,
            neighbor_child_ids=tuple(
                child_id for child_id in window_ids if child_id != child.chunk_id
            ),
            page_start=min(item.page_number for item in window_children),
            page_end=max(item.page_number for item in window_children),
        )

    if child.contextualized_token_count <= remaining_units:
        return _ContextChoice(
            mode="child_only",
            text=f"{child.context_prefix}\n{child.content}",
            units=child.contextualized_token_count,
            neighbor_child_ids=(),
            page_start=child.page_number,
            page_end=child.page_number,
        )
    return None


def _neighbor_ids(
    child_id: str,
    *,
    parent: ParentChunk,
    window: int,
    include_self: bool = False,
) -> tuple[str, ...]:
    try:
        position = parent.child_chunk_ids.index(child_id)
    except ValueError as error:
        raise ValueError("Child is not linked from its Parent") from error
    start = max(0, position - window)
    end = min(len(parent.child_chunk_ids), position + window + 1)
    return tuple(
        candidate
        for candidate in parent.child_chunk_ids[start:end]
        if include_self or candidate != child_id
    )


def _validate_context_identity(
    result: OnlineRetrievalResult,
    *,
    child: ChildChunk,
    parent: ParentChunk,
    document: RetrievalDocumentMetadata,
) -> None:
    if (
        result.chunk_id != child.chunk_id
        or result.parent_chunk_id != child.parent_chunk_id
        or child.parent_chunk_id != parent.parent_chunk_id
        or result.document_id != document.document_id
        or result.company_code != document.company_code
        or result.document_type != document.document_type
        or result.published_date != document.published_date
        or result.page_number != child.page_number
        or result.section_path != child.section_path
        or result.content_hash != child.content_hash
        or result.source_spans != child.source_spans
    ):
        raise ValueError(
            f"Context identity drifted for retrieval result {result.chunk_id!r}"
        )
