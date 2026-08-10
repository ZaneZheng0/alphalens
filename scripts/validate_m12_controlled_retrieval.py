"""Validate the frozen M12 Config against every M7-M11 identity."""

import json
from datetime import date
from pathlib import Path

from alphalens_core.indexing import IndexConfig, load_index_config
from alphalens_core.retrieval import (
    ControlledQueryInput,
    ControlledRetrievalConfig,
    load_controlled_retrieval_config,
    route_controlled_query,
)
from alphalens_core.temporal import (
    TemporalCorpusBatchReport,
    TemporalCorpusManifest,
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    FoundationIndexReport,
    HybridRetrievalConfig,
    HybridRetrievalFoundationReport,
    QwenFoundationEmbeddingConfig,
    RerankerSelectionReport,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
    load_hybrid_retrieval_config,
    load_hybrid_retrieval_report,
    load_reranker_selection_config,
    load_reranker_selection_report,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_embedding_manifest,
    validate_foundation_index_report,
    validate_hybrid_retrieval_report_config,
    validate_reranker_selection_report_config,
)

EXPECTED_CONFIG_FINGERPRINT = (
    "3eae80327f9674bb15232eb8d4966c886924aeaef7e9ce3b7b5d99ca187ed7c4"
)
REFERENCE_DATE = date(2026, 8, 3)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    controlled = load_controlled_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    if controlled.fingerprint != EXPECTED_CONFIG_FINGERPRINT:
        raise ValueError(
            "M12 Config changed without a new version or validator freeze."
        )

    corpus = load_temporal_corpus(
        root
        / "data"
        / "corpora"
        / "temporal-repurchase-foundation-v1.json"
    )
    batch_report = load_temporal_batch_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "temporal-repurchase-foundation-v1.batch.json"
    )
    validate_temporal_batch_report(batch_report, corpus=corpus)

    selection_config = load_embedding_selection_config(
        root
        / "configs"
        / "eval"
        / "embedding-model-selection-onnx-int8-v1.json"
    )
    selection_report = load_embedding_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "embedding-model-selection-foundation-v1.json"
    )
    validate_embedding_selection_report_config(
        selection_report,
        selection_config,
    )
    embedding_config = load_foundation_embedding_config(
        root
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    validate_foundation_embedding_config(
        embedding_config,
        selection_config=selection_config,
        selection_report=selection_report,
    )
    embedding_manifest = load_foundation_embedding_manifest(
        root
        / "data"
        / "corpora"
        / "reports"
        / "qwen-embedding-corpus-foundation-v1.json"
    )
    validate_foundation_embedding_manifest(
        embedding_manifest,
        embedding_config=embedding_config,
        corpus=corpus,
        batch_report=batch_report,
    )

    index_config = load_index_config(
        root
        / "configs"
        / "indexing"
        / "elasticsearch-filings-foundation-v1.json"
    )
    index_report = load_foundation_index_report(
        root
        / "data"
        / "corpora"
        / "reports"
        / "qwen-corpus-index-foundation-v1.json"
    )
    validate_foundation_index_report(
        index_report,
        embedding_config=embedding_config,
        embedding_manifest=embedding_manifest,
        index_config=index_config,
    )

    hybrid_config = load_hybrid_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "hybrid-retrieval-foundation-v1.json"
    )
    hybrid_report = load_hybrid_retrieval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "hybrid-retrieval-foundation-v1.json"
    )
    validate_hybrid_retrieval_report_config(hybrid_report, hybrid_config)

    reranker_config = load_reranker_selection_config(
        root
        / "configs"
        / "eval"
        / "reranker-selection-onnx-int8-v1.json"
    )
    reranker_report = load_reranker_selection_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "reranker-selection-foundation-v1.json"
    )
    validate_reranker_selection_report_config(
        reranker_report,
        reranker_config,
        hybrid_config=hybrid_config,
        hybrid_report=hybrid_report,
    )

    _validate_upstream_identities(
        controlled,
        corpus=corpus,
        batch_report=batch_report,
        embedding_config=embedding_config,
        index_config=index_config,
        index_report=index_report,
        hybrid_report=hybrid_report,
        reranker_report=reranker_report,
    )
    _validate_retrieval_parity(controlled, hybrid_config=hybrid_config)
    probes = _validate_routing_boundaries(controlled)

    print(
        json.dumps(
            {
                "status": "M12_CONTROLLED_RETRIEVAL_VALID",
                "config_version": controlled.config_version,
                "config_fingerprint": controlled.fingerprint,
                "corpus_fingerprint": corpus.fingerprint,
                "embedding_runtime_fingerprint": (
                    embedding_config.runtime_fingerprint
                ),
                "index_name": index_report.index_name,
                "index_alias": index_report.alias_name,
                "hybrid_report_fingerprint": hybrid_report.fingerprint,
                "reranker_report_fingerprint": reranker_report.fingerprint,
                "reranker_decision": reranker_report.decision.status,
                "retrieval_parameters_match_m10": True,
                "routing_probes": probes,
                "answer_generation_enabled": False,
                "reranker_execution_allowed": False,
                "agent_tools_enabled": False,
                "multimodal_enabled": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _validate_upstream_identities(
    controlled: ControlledRetrievalConfig,
    *,
    corpus: TemporalCorpusManifest,
    batch_report: TemporalCorpusBatchReport,
    embedding_config: QwenFoundationEmbeddingConfig,
    index_config: IndexConfig,
    index_report: FoundationIndexReport,
    hybrid_report: HybridRetrievalFoundationReport,
    reranker_report: RerankerSelectionReport,
) -> None:
    upstream = controlled.upstream
    if (
        upstream.corpus_id != corpus.corpus_id
        or upstream.corpus_version != corpus.corpus_version
        or upstream.corpus_fingerprint != corpus.fingerprint
        or upstream.batch_report_version != batch_report.report_version
        or upstream.batch_report_fingerprint != batch_report.fingerprint
        or upstream.embedding_config_version
        != embedding_config.config_version
        or upstream.embedding_config_fingerprint
        != embedding_config.fingerprint
        or upstream.embedding_runtime_fingerprint
        != embedding_config.runtime_fingerprint
        or upstream.index_config_version != index_config.config_version
        or upstream.index_config_fingerprint != index_config.fingerprint
        or upstream.index_identity != index_report.index_identity
        or upstream.index_name != index_report.index_name
        or upstream.index_alias != index_report.alias_name
        or upstream.hybrid_report_version != hybrid_report.report_version
        or upstream.hybrid_report_fingerprint != hybrid_report.fingerprint
        or upstream.hybrid_run_id != hybrid_report.run_id
        or upstream.reranker_report_version
        != reranker_report.report_version
        or upstream.reranker_report_fingerprint
        != reranker_report.fingerprint
        or upstream.reranker_run_id != reranker_report.run_id
        or upstream.reranker_decision != reranker_report.decision.status
        or hybrid_report.decision.recommended_strategy != "rrf"
        or reranker_report.decision.selected_candidate_id is not None
    ):
        raise ValueError("M12 Config conflicts with frozen M7-M11 identities.")


def _validate_retrieval_parity(
    controlled: ControlledRetrievalConfig,
    *,
    hybrid_config: HybridRetrievalConfig,
) -> None:
    retrieval = controlled.retrieval
    if (
        controlled.query_policy.normalization
        != hybrid_config.query_normalization
        or retrieval.bm25_fields != hybrid_config.bm25.fields
        or retrieval.bm25_top_k != hybrid_config.bm25.top_k
        or retrieval.bm25_score_precision_decimals
        != hybrid_config.bm25.score_precision_decimals
        or retrieval.dense_vector_field
        != hybrid_config.dense.vector_field
        or retrieval.dense_dimensions != hybrid_config.dense.dimensions
        or retrieval.dense_top_k != hybrid_config.dense.top_k
        or retrieval.dense_num_candidates
        != hybrid_config.dense.num_candidates
        or retrieval.dense_score_precision_decimals
        != hybrid_config.dense.score_precision_decimals
        or retrieval.rrf_rank_constant != hybrid_config.rrf.rank_constant
        or retrieval.rrf_bm25_weight != hybrid_config.rrf.bm25_weight
        or retrieval.rrf_dense_weight != hybrid_config.rrf.dense_weight
        or retrieval.rrf_top_k != hybrid_config.rrf.top_k
        or retrieval.rrf_score_precision_decimals
        != hybrid_config.rrf.score_precision_decimals
        or retrieval.tie_breaker != hybrid_config.rrf.tie_breaker
    ):
        raise ValueError("M12 retrieval parameters drifted from frozen M10.")


def _validate_routing_boundaries(
    controlled: ControlledRetrievalConfig,
) -> list[dict[str, object]]:
    probes = (
        (
            "text",
            "What repurchase authorization did Apple disclose?",
            "EXECUTE",
            "text_rag",
            "AAPL",
            None,
        ),
        (
            "temporal",
            "截至 2025-05-02, Apple 披露的股票回购进展是什么?",
            "EXECUTE",
            "temporal_rag",
            "AAPL",
            date(2025, 5, 2),
        ),
        (
            "clarification",
            "What was the latest repurchase authorization?",
            "CLARIFICATION_REQUIRED",
            "text_rag",
            None,
            None,
        ),
        (
            "refusal",
            "Should I buy Apple? Give me a price target.",
            "REFUSED",
            "text_rag",
            None,
            None,
        ),
        (
            "agentic",
            "Calculate abnormal return for Apple around the filing.",
            "ROUTE_DEFERRED",
            "agentic_mixed",
            "AAPL",
            None,
        ),
        (
            "multimodal",
            "Show the NVIDIA chart for the repurchase program.",
            "ROUTE_DEFERRED",
            "multimodal",
            "NVDA",
            None,
        ),
    )
    results: list[dict[str, object]] = []
    for (
        label,
        raw_query,
        expected_status,
        expected_route,
        expected_company,
        expected_as_of,
    ) in probes:
        resolution = route_controlled_query(
            ControlledQueryInput(
                raw_query=raw_query,
                reference_date=REFERENCE_DATE,
            ),
            config=controlled,
        )
        if (
            resolution.status != expected_status
            or resolution.route != expected_route
            or resolution.company_code != expected_company
            or resolution.temporal.as_of != expected_as_of
        ):
            raise ValueError(f"M12 routing probe {label!r} drifted.")
        results.append(
            {
                "probe": label,
                "status": resolution.status,
                "route": resolution.route,
                "company_code": resolution.company_code,
                "as_of": (
                    resolution.temporal.as_of.isoformat()
                    if resolution.temporal.as_of is not None
                    else None
                ),
            }
        )
    return results


if __name__ == "__main__":
    main()
