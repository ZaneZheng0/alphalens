from pathlib import Path

import numpy as np
import pytest
from alphalens_eval.embedding_selection import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionError,
    EmbeddingSelectionIntegrityError,
    load_embedding_selection_config,
)
from alphalens_worker.model_eval import (
    CandidateRuntimeManifest,
    DocumentVectorCache,
    EmbeddingSelectionConfigCatalog,
    ModelRuntimeIntegrityError,
)
from alphalens_worker.model_eval.models import (
    RuntimeFileIdentity,
    canonical_document_vector_cache_manifest_bytes,
    parse_document_vector_cache_manifest_bytes,
)

CHUNK_SET_HASH = "e" * 64
CHUNK_CONFIG_FINGERPRINT = "f" * 64
DOCUMENT_ID = "document_vector_cache_fixture"
CHUNK_IDS = (
    "child_aaaaaaaaaaaaaaaaaaaaaaaa",
    "child_bbbbbbbbbbbbbbbbbbbbbbbb",
)
TEXTS = ("first contextualized child", "second contextualized child")


def test_config_catalog_accepts_only_canonical_filename_owned_config(
    tmp_path: Path,
) -> None:
    source = _repository_root() / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
    directory = tmp_path / "configs"
    directory.mkdir()
    target = directory / source.name
    target.write_bytes(source.read_bytes())
    catalog = EmbeddingSelectionConfigCatalog(directory)

    config = catalog.load_config(source.name)

    assert config.fingerprint == _config().fingerprint
    with pytest.raises(EmbeddingSelectionError):
        catalog.load_config("../embedding-model-selection-onnx-int8-v1.json")
    with pytest.raises(EmbeddingSelectionError):
        catalog.load_config("not-json.txt")

    target.write_text("{}", encoding="utf-8")
    with pytest.raises(EmbeddingSelectionIntegrityError):
        catalog.load_config(source.name)


def test_vector_cache_is_strict_idempotent_and_canonical(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    runtime_manifest = _runtime_manifest(config, candidate_index=0)
    cache = DocumentVectorCache(tmp_path / "vectors")
    calls = 0

    def encoder(texts: tuple[str, ...]):
        nonlocal calls
        calls += 1
        assert texts == TEXTS
        return _unit_vectors(len(texts)), (8, 12)

    first = cache.load_or_create(
        candidate=candidate,
        runtime_manifest=runtime_manifest,
        document_id=DOCUMENT_ID,
        chunk_set_hash=CHUNK_SET_HASH,
        chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
        chunk_ids=CHUNK_IDS,
        texts=TEXTS,
        encoder=encoder,
    )
    second = cache.load_or_create(
        candidate=candidate,
        runtime_manifest=runtime_manifest,
        document_id=DOCUMENT_ID,
        chunk_set_hash=CHUNK_SET_HASH,
        chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
        chunk_ids=CHUNK_IDS,
        texts=TEXTS,
        encoder=encoder,
    )
    manifest_payload = (first.cache_directory / "cache-manifest.json").read_bytes()
    manifest = parse_document_vector_cache_manifest_bytes(manifest_payload)

    assert calls == 1
    assert first.status == "STORED"
    assert second.status == "ALREADY_PRESENT"
    assert first.manifest == second.manifest
    assert first.manifest.maximum_token_count == 12
    assert first.manifest.truncated_input_count == 0
    assert canonical_document_vector_cache_manifest_bytes(manifest) == (manifest_payload)
    assert second.vectors.flags.writeable is False
    np.testing.assert_array_equal(first.vectors, second.vectors)


def test_vector_cache_can_require_an_existing_artifact(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    runtime_manifest = _runtime_manifest(config, candidate_index=0)
    cache = DocumentVectorCache(tmp_path / "vectors")

    with pytest.raises(ModelRuntimeIntegrityError):
        cache.load_existing(
            candidate=candidate,
            runtime_manifest=runtime_manifest,
            document_id=DOCUMENT_ID,
            chunk_set_hash=CHUNK_SET_HASH,
            chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
            chunk_ids=CHUNK_IDS,
        )

    created = cache.load_or_create(
        candidate=candidate,
        runtime_manifest=runtime_manifest,
        document_id=DOCUMENT_ID,
        chunk_set_hash=CHUNK_SET_HASH,
        chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
        chunk_ids=CHUNK_IDS,
        texts=TEXTS,
        encoder=lambda texts: (_unit_vectors(len(texts)), (8, 12)),
    )
    loaded = cache.load_existing(
        candidate=candidate,
        runtime_manifest=runtime_manifest,
        document_id=DOCUMENT_ID,
        chunk_set_hash=CHUNK_SET_HASH,
        chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
        chunk_ids=CHUNK_IDS,
    )

    assert created.status == "STORED"
    assert loaded.status == "ALREADY_PRESENT"
    assert loaded.manifest == created.manifest
    np.testing.assert_array_equal(loaded.vectors, created.vectors)


def test_vector_cache_rejects_vector_bytes_and_chunk_order_drift(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    runtime_manifest = _runtime_manifest(config, candidate_index=0)
    cache = DocumentVectorCache(tmp_path / "vectors")
    result = cache.load_or_create(
        candidate=candidate,
        runtime_manifest=runtime_manifest,
        document_id=DOCUMENT_ID,
        chunk_set_hash=CHUNK_SET_HASH,
        chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
        chunk_ids=CHUNK_IDS,
        texts=TEXTS,
        encoder=lambda texts: (_unit_vectors(len(texts)), (8, 12)),
    )

    with pytest.raises(ModelRuntimeIntegrityError):
        cache.load_or_create(
            candidate=candidate,
            runtime_manifest=runtime_manifest,
            document_id=DOCUMENT_ID,
            chunk_set_hash=CHUNK_SET_HASH,
            chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
            chunk_ids=tuple(reversed(CHUNK_IDS)),
            texts=tuple(reversed(TEXTS)),
            encoder=lambda texts: (_unit_vectors(len(texts)), (8, 12)),
        )

    vector_path = result.cache_directory / "vectors.npy"
    payload = bytearray(vector_path.read_bytes())
    payload[-1] ^= 0x01
    vector_path.write_bytes(payload)
    with pytest.raises(ModelRuntimeIntegrityError):
        cache.load_or_create(
            candidate=candidate,
            runtime_manifest=runtime_manifest,
            document_id=DOCUMENT_ID,
            chunk_set_hash=CHUNK_SET_HASH,
            chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
            chunk_ids=CHUNK_IDS,
            texts=TEXTS,
            encoder=lambda texts: (_unit_vectors(len(texts)), (8, 12)),
        )


@pytest.mark.parametrize(
    "encoder",
    [
        lambda texts: (
            np.zeros((len(texts), 1024), dtype=np.float32),
            (8, 12),
        ),
        lambda texts: (
            _unit_vectors(len(texts)).astype(np.float64),
            (8, 12),
        ),
        lambda texts: (
            _unit_vectors(len(texts)),
            (8, 1025),
        ),
    ],
)
def test_vector_cache_rejects_invalid_generated_artifacts(
    tmp_path: Path,
    encoder,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    cache = DocumentVectorCache(tmp_path / "vectors")

    with pytest.raises(ModelRuntimeIntegrityError):
        cache.load_or_create(
            candidate=candidate,
            runtime_manifest=_runtime_manifest(config, candidate_index=0),
            document_id=DOCUMENT_ID,
            chunk_set_hash=CHUNK_SET_HASH,
            chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
            chunk_ids=CHUNK_IDS,
            texts=TEXTS,
            encoder=encoder,
        )


def test_vector_cache_rejects_unsafe_document_identity(
    tmp_path: Path,
) -> None:
    config = _config()
    candidate = config.candidates[0]
    cache = DocumentVectorCache(tmp_path / "vectors")

    with pytest.raises(ModelRuntimeIntegrityError):
        cache.load_or_create(
            candidate=candidate,
            runtime_manifest=_runtime_manifest(config, candidate_index=0),
            document_id="../../escape",
            chunk_set_hash=CHUNK_SET_HASH,
            chunk_config_fingerprint=CHUNK_CONFIG_FINGERPRINT,
            chunk_ids=CHUNK_IDS,
            texts=TEXTS,
            encoder=lambda texts: (_unit_vectors(len(texts)), (8, 12)),
        )


def _unit_vectors(count: int) -> np.ndarray:
    vectors = np.ones((count, 1024), dtype=np.float32)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def _runtime_manifest(
    config: EmbeddingModelSelectionConfig,
    *,
    candidate_index: int,
) -> CandidateRuntimeManifest:
    candidate = config.candidates[candidate_index]
    return CandidateRuntimeManifest(
        schema_version="1.0",
        runtime_version="embedding-selection-runtime-v1",
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        candidate_id=candidate.candidate_id,
        candidate_config_fingerprint=candidate.fingerprint,
        model_id=candidate.model_id,
        model_revision=candidate.model_revision,
        tokenizer_revision=candidate.tokenizer_revision,
        source_format=candidate.source_format,
        pooling=candidate.pooling,
        backend=config.runtime.backend,
        execution_provider=config.runtime.execution_provider,
        quantization=config.runtime.quantization,
        target_isa_profile=config.runtime.target_isa_profile,
        dependencies=config.dependencies,
        files=(
            RuntimeFileIdentity(
                relative_path="onnx/model.onnx",
                sha256="a" * 64,
                size_bytes=1,
            ),
            RuntimeFileIdentity(
                relative_path="onnx/model.onnx.data",
                sha256="b" * 64,
                size_bytes=1,
            ),
            RuntimeFileIdentity(
                relative_path="tokenizer.json",
                sha256="c" * 64,
                size_bytes=1,
            ),
            RuntimeFileIdentity(
                relative_path="tokenizer_config.json",
                sha256="d" * 64,
                size_bytes=1,
            ),
        ),
        model_snapshot_verified=True,
        tokenizer_snapshot_verified=True,
        dependency_versions_verified=True,
        avx2_verified=True,
        quantized_runtime_verified=True,
        dynamic_quantize_linear_node_count=1,
        matmul_integer_node_count=1,
    )


def _config() -> EmbeddingModelSelectionConfig:
    return load_embedding_selection_config(
        _repository_root() / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
    )


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]
