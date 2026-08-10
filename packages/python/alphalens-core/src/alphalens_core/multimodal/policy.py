"""Deterministic text-first routing for selective multimodal Evidence."""

from __future__ import annotations

import re

from alphalens_core.multimodal.models import (
    MultimodalPageSignal,
    MultimodalTriggerDecision,
    MultimodalTriggerPolicy,
    MultimodalTriggerReason,
)


def decide_multimodal_trigger(
    *,
    query: str,
    page_signal: MultimodalPageSignal,
    policy: MultimodalTriggerPolicy,
) -> MultimodalTriggerDecision:
    """Apply the PRD trigger list in stable priority order."""

    normalized_query = _normalize_query(query)
    reasons: list[MultimodalTriggerReason] = []
    if any(_term_present(normalized_query, term) for term in policy.explicit_chart_terms):
        reasons.append("EXPLICIT_CHART_QUERY")
    if page_signal.scanned_page:
        reasons.append("SCANNED_PAGE")
    if (
        page_signal.low_text
        or page_signal.text_character_count < policy.low_text_character_threshold
    ):
        reasons.append("LOW_TEXT_QUALITY")
    if not page_signal.table_structure_complete:
        reasons.append("INCOMPLETE_TABLE_STRUCTURE")
    if not page_signal.text_evidence_sufficient:
        reasons.append("TEXT_EVIDENCE_INSUFFICIENT")

    if not reasons:
        return MultimodalTriggerDecision(
            mode="TEXT_ONLY",
            triggered=False,
            reason_codes=(),
            target_page_indexes=(),
            visual_call_budget=0,
        )
    return MultimodalTriggerDecision(
        mode="TARGETED_VISUAL",
        triggered=True,
        reason_codes=tuple(reasons),
        target_page_indexes=(page_signal.page_index,),
        visual_call_budget=policy.max_visual_calls,
    )


def _normalize_query(query: str) -> str:
    return re.sub(r"\s+", " ", query.strip().casefold())


def _term_present(query: str, term: str) -> bool:
    normalized_term = _normalize_query(term)
    if not normalized_term:
        return False
    if re.fullmatch(r"[a-z0-9_.-]+", normalized_term):
        pattern = rf"(?<![a-z0-9]){re.escape(normalized_term)}(?![a-z0-9])"
        return re.search(pattern, query) is not None
    return normalized_term in query
