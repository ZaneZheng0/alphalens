"""Deterministic provider-neutral application-layer RRF for M12."""

import math
from typing import Literal

from alphalens_core.retrieval.models import (
    ControlledRetrievalParameters,
    OnlineRetrievalResult,
    OnlineRrfContribution,
    OnlineRrfTrace,
)


def fuse_online_rrf(
    *,
    bm25_results: tuple[OnlineRetrievalResult, ...],
    dense_results: tuple[OnlineRetrievalResult, ...],
    parameters: ControlledRetrievalParameters,
) -> tuple[
    tuple[OnlineRetrievalResult, ...],
    tuple[OnlineRrfTrace, ...],
]:
    """Fuse BM25 and Dense rankings while retaining every contribution."""

    by_chunk: dict[
        str,
        tuple[OnlineRetrievalResult, list[OnlineRrfContribution]],
    ] = {}
    lanes: tuple[
        tuple[
            Literal["bm25", "dense"],
            float,
            tuple[OnlineRetrievalResult, ...],
        ],
        ...,
    ] = (
        ("bm25", parameters.rrf_bm25_weight, bm25_results),
        ("dense", parameters.rrf_dense_weight, dense_results),
    )
    for source, weight, results in lanes:
        for result in results:
            contribution = round(
                weight / (parameters.rrf_rank_constant + result.rank),
                parameters.rrf_score_precision_decimals,
            )
            existing = by_chunk.get(result.chunk_id)
            if existing is None:
                contribution_list: list[OnlineRrfContribution] = []
                by_chunk[result.chunk_id] = (result, contribution_list)
            else:
                canonical, contribution_list = existing
                _require_same_identity(canonical, result)
            contribution_list.append(
                OnlineRrfContribution(
                    source=source,
                    source_rank=result.rank,
                    source_score=result.score,
                    weight=weight,
                    contribution=contribution,
                )
            )

    scored: list[
        tuple[
            float,
            str,
            OnlineRetrievalResult,
            tuple[OnlineRrfContribution, ...],
        ]
    ] = []
    for chunk_id, (result, contributions) in by_chunk.items():
        ordered_contributions = tuple(
            sorted(
                contributions,
                key=lambda item: 0 if item.source == "bm25" else 1,
            )
        )
        score = round(
            math.fsum(
                item.contribution for item in ordered_contributions
            ),
            parameters.rrf_score_precision_decimals,
        )
        scored.append(
            (score, chunk_id, result, ordered_contributions)
        )
    scored.sort(key=lambda item: (-item[0], item[1]))

    fused: list[OnlineRetrievalResult] = []
    traces: list[OnlineRrfTrace] = []
    for rank, (score, _, source_result, trace_contributions) in enumerate(
        scored[: parameters.rrf_top_k],
        start=1,
    ):
        result = source_result.model_copy(
            update={"rank": rank, "score": score}
        )
        fused.append(result)
        traces.append(
            OnlineRrfTrace(
                rank=rank,
                score=score,
                chunk_id=result.chunk_id,
                contributions=trace_contributions,
            )
        )
    return tuple(fused), tuple(traces)


def _require_same_identity(
    left: OnlineRetrievalResult,
    right: OnlineRetrievalResult,
) -> None:
    if left.model_dump(
        mode="python",
        exclude={"rank", "score"},
    ) != right.model_dump(
        mode="python",
        exclude={"rank", "score"},
    ):
        raise ValueError(
            f"retrieval lanes disagree on metadata for {left.chunk_id!r}"
        )
