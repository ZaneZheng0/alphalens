from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Literal, cast

import pytest
from alphalens_core.indexing import build_physical_index_name, load_index_config
from alphalens_eval import load_foundation_embedding_config
from alphalens_eval.final_index import (
    FinalEmbeddingCorpusManifest,
    FinalIndexIntegrityError,
    FinalIndexReport,
    FinalVectorArtifact,
    build_final_index_identity,
    canonical_final_embedding_manifest_bytes,
    canonical_final_index_report_bytes,
    load_final_embedding_config,
    parse_final_embedding_manifest_bytes,
    parse_final_index_report_bytes,
    validate_final_embedding_config,
)
from pydantic import ValidationError


def test_final_embedding_config_reuses_exact_selected_qwen_runtime() -> None:
    root = _root()
    foundation = load_foundation_embedding_config(
        root / "configs" / "embedding" / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    final = load_final_embedding_config(
        root / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
    )

    validate_final_embedding_config(final, foundation_config=foundation)
    assert final.foundation_config_fingerprint == foundation.fingerprint
    assert final.runtime_fingerprint == foundation.runtime_fingerprint
    assert final.production_approved is False


def test_final_embedding_manifest_and_index_report_are_canonical() -> None:
    root = _root()
    config = load_final_embedding_config(
        root / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
    )
    manifest = _manifest(config.fingerprint, config.foundation_config_fingerprint)
    manifest_payload = canonical_final_embedding_manifest_bytes(manifest)
    assert parse_final_embedding_manifest_bytes(manifest_payload) == manifest
    index_config = load_index_config(
        root / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"
    )
    chunk_id_set_hash = "c" * 64
    identity = build_final_index_identity(
        corpus_fingerprint=manifest.corpus_fingerprint,
        embedding_manifest_fingerprint=manifest.fingerprint,
        embedding_config_fingerprint=config.fingerprint,
        index_config_fingerprint=index_config.fingerprint,
        complete_chunk_id_set_hash=chunk_id_set_hash,
    )
    report = FinalIndexReport(
        schema_version="1.0",
        report_id="qwen_final_corpus_index",
        report_version="qwen_final_corpus_index_v1",
        published_on=date(2026, 8, 5),
        status="FINAL_INDEX_PUBLISHED",
        corpus_id=manifest.corpus_id,
        corpus_version=manifest.corpus_version,
        corpus_fingerprint=manifest.corpus_fingerprint,
        embedding_config_version=config.config_version,
        embedding_config_fingerprint=config.fingerprint,
        embedding_manifest_version=manifest.manifest_version,
        embedding_manifest_fingerprint=manifest.fingerprint,
        index_config_version="elasticsearch-final-corpus-v1",
        index_config_fingerprint=index_config.fingerprint,
        index_identity=identity,
        index_name=build_physical_index_name(index_config, identity),
        alias_name="alphalens_final_corpus_current",
        engine="elasticsearch",
        engine_version="8.19.0",
        required_plugins=("analysis-smartcn",),
        company_count=11,
        source_document_count=123,
        indexed_child_count=manifest.child_count,
        complete_chunk_id_set_hash=chunk_id_set_hash,
        plugin_verified=True,
        mapping_meta_verified=True,
        document_count_verified=True,
        complete_chunk_id_set_verified=True,
        exact_id_smoke_verified=True,
        alias_target_verified=True,
        selected_model_indexed=True,
        runtime_agent_network_access=False,
        production_approved=False,
        retrieval_quality_claimable=False,
        limitations=("Synthetic M21 index contract fixture.",),
    )
    payload = canonical_final_index_report_bytes(report)
    assert parse_final_index_report_bytes(payload) == report

    with pytest.raises(FinalIndexIntegrityError, match="not canonical"):
        parse_final_index_report_bytes(payload.replace(b'":', b'": '))


def test_final_embedding_manifest_rejects_split_drift() -> None:
    root = _root()
    config = load_final_embedding_config(
        root / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
    )
    manifest = _manifest(config.fingerprint, config.foundation_config_fingerprint)
    first = manifest.artifacts[0].model_copy(update={"split": "held_out"})

    with pytest.raises(ValidationError, match="split counts have drifted"):
        FinalEmbeddingCorpusManifest.model_validate(
            manifest.model_copy(update={"artifacts": (first, *manifest.artifacts[1:])}).model_dump(
                mode="python"
            )
        )


def _manifest(
    config_fingerprint: str,
    foundation_config_fingerprint: str,
) -> FinalEmbeddingCorpusManifest:
    artifacts = _artifacts()
    return FinalEmbeddingCorpusManifest(
        schema_version="1.0",
        manifest_id="qwen_embedding_final_corpus",
        manifest_version="qwen_embedding_final_corpus_v1",
        generated_on=date(2026, 8, 5),
        corpus_id="alphalens_final_corpus",
        corpus_version="alphalens_final_corpus_v1",
        corpus_fingerprint="b" * 64,
        embedding_config_version="qwen3-embedding-0.6b-final-corpus-v1",
        embedding_config_fingerprint=config_fingerprint,
        foundation_config_fingerprint=foundation_config_fingerprint,
        candidate_id="qwen3-embedding-0.6b",
        runtime_fingerprint="c" * 64,
        artifacts=artifacts,
        company_count=11,
        document_count=123,
        child_count=sum(value.vector_count for value in artifacts),
        maximum_source_token_count=max(
            value.source_maximum_token_count for value in artifacts
        ),
        maximum_window_token_count=max(value.maximum_token_count for value in artifacts),
        overflow_input_count=sum(value.overflow_input_count for value in artifacts),
        encoded_window_count=sum(value.encoded_window_count for value in artifacts),
        long_input_policy="context_prefix_repeated_token_window_mean_pool_v1",
        silent_truncation_allowed=False,
        all_vector_artifacts_verified=True,
        selected_for_indexing=True,
        production_approved=False,
        retrieval_quality_claimable=False,
        limitations=("Synthetic M21 vector contract fixture.",),
    )


def _artifacts() -> tuple[FinalVectorArtifact, ...]:
    split_company_counts: tuple[
        tuple[
            Literal["development", "held_out", "final_test", "adversarial"],
            tuple[str, ...],
            int,
        ],
        ...,
    ] = (
        ("development", ("AAPL", "MSFT", "JPM", "WMT", "KO"), 60),
        ("held_out", ("NVDA", "GS", "COST"), 36),
        ("final_test", ("GOOGL", "BAC"), 24),
        ("adversarial", ("TRU",), 3),
    )
    artifacts: list[FinalVectorArtifact] = []
    for split, companies, count in split_company_counts:
        for local_index in range(count):
            ordinal = len(artifacts)
            company = companies[local_index % len(companies)]
            artifacts.append(
                FinalVectorArtifact(
                    ordinal=ordinal,
                    document_id=f"document_final_{ordinal:03d}",
                    company_code=company,
                    split=split,
                    published_date=date(2022, 1, 1) + timedelta(days=ordinal),
                    chunk_source_hash=f"{ordinal + 1:064x}",
                    document_ir_hash=f"{ordinal + 201:064x}",
                    chunk_set_hash=f"{ordinal + 401:064x}",
                    chunk_config_fingerprint="d" * 64,
                    cache_manifest_fingerprint=f"{ordinal + 601:064x}",
                    vector_file_sha256=f"{ordinal + 801:064x}",
                    vector_file_size_bytes=8192,
                    ordered_chunk_ids_sha256=f"{ordinal + 1001:064x}",
                    vector_count=2,
                    dimensions=1024,
                    maximum_token_count=512,
                    source_maximum_token_count=512,
                    overflow_input_count=0,
                    encoded_window_count=2,
                    long_input_policy=(
                        "context_prefix_repeated_token_window_mean_pool_v1"
                    ),
                    truncated_input_count=0,
                    normalized_vectors=True,
                )
            )
    return cast(tuple[FinalVectorArtifact, ...], tuple(artifacts))


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
