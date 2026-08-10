"""Validate committed M9 compact artifacts without requiring live Elasticsearch."""

import json
from pathlib import Path

from alphalens_core.indexing import (
    build_physical_index_name,
    load_index_config,
)
from alphalens_core.temporal import (
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    load_foundation_embedding_manifest,
    load_foundation_index_report,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_embedding_manifest,
    validate_foundation_index_report,
)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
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
    expected_name = build_physical_index_name(
        index_config,
        index_report.index_identity,
    )
    if expected_name != index_report.index_name:
        raise ValueError("M9 physical index name drifted from its identity.")

    print(
        json.dumps(
            {
                "status": "VERIFIED",
                "candidate_id": embedding_config.candidate_id,
                "embedding_config_fingerprint": (
                    embedding_config.fingerprint
                ),
                "embedding_manifest_fingerprint": (
                    embedding_manifest.fingerprint
                ),
                "index_report_fingerprint": index_report.fingerprint,
                "index_identity": index_report.index_identity,
                "index_name": index_report.index_name,
                "alias_name": index_report.alias_name,
                "source_document_count": (
                    embedding_manifest.document_count
                ),
                "indexed_child_count": embedding_manifest.child_count,
                "product_retrieval_available": False,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
