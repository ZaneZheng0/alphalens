from datetime import date
from pathlib import Path

import pytest
from alphalens_core.indexing import (
    chunk_id_set_sha256,
    load_index_config,
)
from alphalens_eval import (
    FoundationEmbeddingCorpusManifest,
    FoundationIndexReport,
    FoundationVectorArtifact,
    IndexFoundationIntegrityError,
    build_foundation_index_identity,
    canonical_foundation_embedding_manifest_bytes,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_foundation_embedding_config,
    parse_foundation_embedding_manifest_bytes,
    validate_embedding_selection_report_config,
    validate_foundation_embedding_config,
    validate_foundation_index_report,
)


def test_foundation_embedding_config_is_bound_to_m8_winner() -> None:
    config = load_foundation_embedding_config(
        _root()
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    selection_config = load_embedding_selection_config(
        _root()
        / "configs"
        / "eval"
        / "embedding-model-selection-onnx-int8-v1.json"
    )
    report = load_embedding_selection_report(
        _root()
        / "data"
        / "eval"
        / "runs"
        / "embedding-model-selection-foundation-v1.json"
    )

    validate_embedding_selection_report_config(report, selection_config)
    validate_foundation_embedding_config(
        config,
        selection_config=selection_config,
        selection_report=report,
    )

    assert config.candidate_id == "qwen3-embedding-0.6b"
    assert config.runtime_fingerprint == (
        "cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67"
    )
    assert config.format_query("What changed?").startswith("Instruct:")
    assert config.production_approved is False
    assert config.product_retrieval_available is False


def test_foundation_embedding_config_rejects_selection_drift() -> None:
    config = load_foundation_embedding_config(
        _root()
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    selection_config = load_embedding_selection_config(
        _root()
        / "configs"
        / "eval"
        / "embedding-model-selection-onnx-int8-v1.json"
    )
    report = load_embedding_selection_report(
        _root()
        / "data"
        / "eval"
        / "runs"
        / "embedding-model-selection-foundation-v1.json"
    )
    drifted = config.model_copy(
        update={"runtime_fingerprint": "f" * 64}
    )

    with pytest.raises(IndexFoundationIntegrityError):
        validate_foundation_embedding_config(
            drifted,
            selection_config=selection_config,
            selection_report=report,
        )


def test_foundation_embedding_manifest_is_canonical_and_counted() -> None:
    manifest = _embedding_manifest()
    payload = canonical_foundation_embedding_manifest_bytes(manifest)

    parsed = parse_foundation_embedding_manifest_bytes(payload)

    assert parsed == manifest
    assert parsed.document_count == 2
    assert parsed.child_count == 5
    assert parsed.fingerprint == manifest.fingerprint


def test_foundation_index_report_is_fully_identity_bound() -> None:
    embedding_config = load_foundation_embedding_config(
        _root()
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    index_config = load_index_config(
        _root()
        / "configs"
        / "indexing"
        / "elasticsearch-filings-foundation-v1.json"
    )
    embedding_manifest = _embedding_manifest()
    child_set_hash = chunk_id_set_sha256(
        (
            f"chunk_{'1' * 32}",
            f"chunk_{'2' * 32}",
            f"chunk_{'3' * 32}",
            f"chunk_{'4' * 32}",
            f"chunk_{'5' * 32}",
        )
    )
    identity = build_foundation_index_identity(
        corpus_fingerprint=embedding_manifest.corpus.corpus_fingerprint,
        embedding_manifest_fingerprint=embedding_manifest.fingerprint,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=index_config.fingerprint,
        complete_chunk_id_set_hash=child_set_hash,
    )
    report = FoundationIndexReport(
        schema_version="1.0",
        report_id="qwen_corpus_index_foundation",
        report_version="qwen_corpus_index_foundation_v1",
        published_on=date(2026, 8, 3),
        status="FOUNDATION_INDEX_PUBLISHED",
        selection=embedding_config.selection,
        corpus=embedding_config.corpus,
        embedding_config_version=embedding_config.config_version,
        embedding_config_fingerprint=embedding_config.fingerprint,
        embedding_manifest_version=embedding_manifest.manifest_version,
        embedding_manifest_fingerprint=embedding_manifest.fingerprint,
        index_config_version="elasticsearch-filings-foundation-v1",
        index_config_fingerprint=index_config.fingerprint,
        index_identity=identity,
        index_name=f"alphalens_filings_v002_{identity[:12]}",
        alias_name="alphalens_filings_foundation_current",
        engine="elasticsearch",
        engine_version="8.19.0",
        required_plugins=("analysis-smartcn",),
        company_count=2,
        source_document_count=2,
        indexed_child_count=5,
        complete_chunk_id_set_hash=child_set_hash,
        plugin_verified=True,
        mapping_meta_verified=True,
        document_count_verified=True,
        complete_chunk_id_set_verified=True,
        exact_id_smoke_verified=True,
        alias_target_verified=True,
        selected_model_indexed=True,
        product_retrieval_available=False,
        production_approved=False,
        retrieval_quality_claimable=False,
        reranker_evaluated=False,
        limitations=("Product retrieval remains disabled.",),
    )

    validate_foundation_index_report(
        report,
        embedding_config=embedding_config,
        embedding_manifest=embedding_manifest,
        index_config=index_config,
    )

    with pytest.raises(IndexFoundationIntegrityError):
        validate_foundation_index_report(
            report.model_copy(update={"index_identity": "f" * 64}),
            embedding_config=embedding_config,
            embedding_manifest=embedding_manifest,
            index_config=index_config,
        )


def _embedding_manifest() -> FoundationEmbeddingCorpusManifest:
    config = load_foundation_embedding_config(
        _root()
        / "configs"
        / "embedding"
        / "qwen3-embedding-0.6b-foundation-v1.json"
    )
    artifacts = (
        FoundationVectorArtifact(
            ordinal=0,
            manifest_file_name="alpha.json",
            document_id="document_alpha",
            company_code="AAPL",
            split="development",
            published_date=date(2024, 11, 1),
            source_hash="1" * 64,
            document_ir_hash="2" * 64,
            chunk_set_hash="3" * 64,
            chunk_config_fingerprint="4" * 64,
            cache_manifest_fingerprint="5" * 64,
            vector_file_sha256="6" * 64,
            vector_file_size_bytes=12_416,
            ordered_chunk_ids_sha256="7" * 64,
            vector_count=2,
            dimensions=1024,
            maximum_token_count=200,
            truncated_input_count=0,
            normalized_vectors=True,
        ),
        FoundationVectorArtifact(
            ordinal=1,
            manifest_file_name="beta.json",
            document_id="document_beta",
            company_code="NVDA",
            split="held_out",
            published_date=date(2025, 5, 28),
            source_hash="8" * 64,
            document_ir_hash="9" * 64,
            chunk_set_hash="a" * 64,
            chunk_config_fingerprint="b" * 64,
            cache_manifest_fingerprint="c" * 64,
            vector_file_sha256="d" * 64,
            vector_file_size_bytes=16_512,
            ordered_chunk_ids_sha256="e" * 64,
            vector_count=3,
            dimensions=1024,
            maximum_token_count=300,
            truncated_input_count=0,
            normalized_vectors=True,
        ),
    )
    return FoundationEmbeddingCorpusManifest(
        schema_version="1.0",
        manifest_id="qwen_embedding_corpus_foundation",
        manifest_version="qwen_embedding_corpus_foundation_v1",
        generated_on=date(2026, 8, 3),
        selection=config.selection,
        corpus=config.corpus,
        batch_report_fingerprint="f" * 64,
        embedding_config_version=config.config_version,
        embedding_config_fingerprint=config.fingerprint,
        candidate_id=config.candidate_id,
        runtime_fingerprint=config.runtime_fingerprint,
        artifacts=artifacts,
        company_count=2,
        document_count=2,
        child_count=5,
        all_vector_artifacts_verified=True,
        selected_for_indexing=True,
        production_approved=False,
        retrieval_quality_claimable=False,
        product_retrieval_available=False,
        limitations=("Synthetic canonical test fixture.",),
    )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
