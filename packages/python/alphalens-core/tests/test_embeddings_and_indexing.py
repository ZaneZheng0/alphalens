import json
from pathlib import Path

import pytest
from alphalens_core.embeddings import (
    EmbeddingConfigError,
    EmbeddingRecord,
    EmbeddingSet,
    EmbeddingSetMetrics,
    EmbeddingSetStoreIntegrityError,
    LocalEmbeddingSetStore,
    build_embedding_set_object_key,
    canonical_embedding_set_bytes,
    embedding_set_sha256,
    load_embedding_candidate_registry,
    load_embedding_config,
    parse_embedding_set_bytes,
)
from alphalens_core.indexing import (
    ElasticsearchSearchIndexBackend,
    IndexInspection,
    IndexManifest,
    SearchIndexIntegrityError,
    SearchQueryFilters,
    build_elasticsearch_index_definition,
    build_index_identity,
    build_physical_index_name,
    canonical_index_manifest_bytes,
    chunk_id_set_sha256,
    evaluate_index_inspection,
    expected_index_mapping_meta,
    index_manifest_sha256,
    load_index_config,
    parse_index_manifest_bytes,
)

DOCUMENT_ID = "document_embedding_fixture"
CHUNK_ID = f"chunk_{'1' * 32}"
PARENT_ID = f"parent_{'2' * 32}"
SOURCE_SHA256 = "a" * 64
DOCUMENT_IR_SHA256 = "b" * 64
CHUNK_SET_SHA256 = "c" * 64


def test_embedding_candidate_and_fixture_configs_are_gated_and_fingerprinted() -> None:
    repository_root = Path(__file__).resolve().parents[4]

    registry = load_embedding_candidate_registry(
        repository_root / "configs" / "embedding" / "candidates-v1.json"
    )
    config = load_embedding_config(
        repository_root
        / "configs"
        / "embedding"
        / "deterministic-fixture-v1.json"
    )

    assert registry.selection_status == "PENDING_HARD_NEGATIVE_EVAL"
    assert registry.selected_candidate_id is None
    assert registry.gold_dataset_available is True
    assert registry.gold_dataset_status == "FOUNDATION_DEVELOPMENT_ONLY"
    assert registry.selection_eligible is False
    assert registry.production_candidate_evaluation_completed is False
    assert (
        registry.gold_dataset_fingerprint
        == "66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0"
    )
    assert [candidate.model_id for candidate in registry.candidates] == [
        "BAAI/bge-m3",
        "Qwen/Qwen3-Embedding-0.6B",
    ]
    assert all(candidate.production_approved is False for candidate in registry.candidates)
    assert (
        registry.fingerprint
        == "751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10"
    )
    assert config.provider == "deterministic_fixture"
    assert config.dimensions == 1024
    assert config.production_model is False
    assert config.semantic_quality_evaluated is False
    assert (
        config.fingerprint
        == "902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1"
    )


def test_candidate_registry_rejects_premature_model_selection(tmp_path: Path) -> None:
    repository_root = Path(__file__).resolve().parents[4]
    payload = json.loads(
        (
            repository_root
            / "configs"
            / "embedding"
            / "candidates-v1.json"
        ).read_text(encoding="utf-8")
    )
    payload["selected_candidate_id"] = "bge-m3"
    path = tmp_path / "invalid-candidates.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(EmbeddingConfigError):
        load_embedding_candidate_registry(path)


def test_embedding_set_is_canonical_and_local_store_is_immutable(
    tmp_path: Path,
) -> None:
    config = _embedding_config()
    first_payload = canonical_embedding_set_bytes(_embedding_set(axis=0))
    conflicting_payload = canonical_embedding_set_bytes(_embedding_set(axis=1))
    object_key = build_embedding_set_object_key(
        DOCUMENT_ID,
        CHUNK_SET_SHA256,
        config.fingerprint,
    )
    store = LocalEmbeddingSetStore(tmp_path / "objects")

    first = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=DOCUMENT_ID,
        chunk_set_sha256=CHUNK_SET_SHA256,
        embedding_config_fingerprint=config.fingerprint,
    )
    second = store.put_bytes(
        object_key=object_key,
        payload=first_payload,
        document_id=DOCUMENT_ID,
        chunk_set_sha256=CHUNK_SET_SHA256,
        embedding_config_fingerprint=config.fingerprint,
    )

    assert first.created is True
    assert second.created is False
    assert store.read_bytes(object_key) == first_payload
    assert canonical_embedding_set_bytes(parse_embedding_set_bytes(first_payload)) == first_payload
    assert embedding_set_sha256(first_payload) == first.stored_embedding_set.embedding_set_sha256

    with pytest.raises(EmbeddingSetStoreIntegrityError, match="conflict"):
        store.put_bytes(
            object_key=object_key,
            payload=conflicting_payload,
            document_id=DOCUMENT_ID,
            chunk_set_sha256=CHUNK_SET_SHA256,
            embedding_config_fingerprint=config.fingerprint,
        )


def test_index_config_builds_strict_smartcn_dense_vector_mapping() -> None:
    config = _index_config()
    embedding_config = _embedding_config()
    identity = build_index_identity(
        chunk_set_hash=CHUNK_SET_SHA256,
        embedding_set_hash="d" * 64,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=config.fingerprint,
    )
    index_name = build_physical_index_name(config, identity)
    mapping_meta = expected_index_mapping_meta(
        index_identity=identity,
        chunk_set_hash=CHUNK_SET_SHA256,
        embedding_set_hash="d" * 64,
        embedding_config_version=embedding_config.config_version,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config=config,
        chunk_ids=(CHUNK_ID,),
    )
    settings, mappings = build_elasticsearch_index_definition(
        config=config,
        mapping_meta=mapping_meta,
    )
    properties = mappings["properties"]

    assert (
        config.fingerprint
        == "ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae"
    )
    assert index_name == f"alphalens_documents_v001_{identity[:12]}"
    assert settings == {"number_of_shards": 1, "number_of_replicas": 0}
    assert mappings["dynamic"] == "strict"
    assert isinstance(properties, dict)
    assert properties["content"]["analyzer"] == "smartcn"
    assert properties["contextualized_content"]["search_analyzer"] == "smartcn"
    assert properties["dense_vector"] == {
        "type": "dense_vector",
        "dims": 1024,
        "index": True,
        "similarity": "cosine",
        "index_options": {
            "type": "hnsw",
            "m": 16,
            "ef_construction": 100,
        },
    }


def test_index_inspection_and_manifest_require_complete_identity() -> None:
    config = _index_config()
    embedding_config = _embedding_config()
    embedding_set_hash = "d" * 64
    identity = build_index_identity(
        chunk_set_hash=CHUNK_SET_SHA256,
        embedding_set_hash=embedding_set_hash,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_fingerprint=config.fingerprint,
    )
    index_name = build_physical_index_name(config, identity)
    mapping_meta = expected_index_mapping_meta(
        index_identity=identity,
        chunk_set_hash=CHUNK_SET_SHA256,
        embedding_set_hash=embedding_set_hash,
        embedding_config_version=embedding_config.config_version,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config=config,
        chunk_ids=(CHUNK_ID,),
    )
    inspection = IndexInspection(
        index_name=index_name,
        index_exists=True,
        alias_targets=(index_name,),
        document_count=1,
        mapping_meta=mapping_meta,
        found_chunk_ids=(CHUNK_ID,),
    )
    verification = evaluate_index_inspection(
        inspection,
        expected_mapping_meta=mapping_meta,
        expected_chunk_ids=(CHUNK_ID,),
        alias_name=config.alias_name,
    )

    assert verification.structurally_verified is True
    assert verification.alias_target_verified is True

    manifest = IndexManifest(
        schema_version="1.0",
        index_identity=identity,
        index_name=index_name,
        alias_name=config.alias_name,
        engine="elasticsearch",
        engine_version="8.19.0",
        required_plugins=config.required_plugins,
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_SHA256,
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_set_hash=CHUNK_SET_SHA256,
        chunk_config_fingerprint="e" * 64,
        embedding_set_hash=embedding_set_hash,
        embedding_config_version=embedding_config.config_version,
        embedding_config_fingerprint=embedding_config.fingerprint,
        index_config_version=config.config_version,
        index_config_fingerprint=config.fingerprint,
        chunk_id_set_hash=chunk_id_set_sha256((CHUNK_ID,)),
        expected_document_count=1,
        indexed_document_count=1,
        plugin_verified=True,
        mapping_meta_verified=True,
        document_count_verified=True,
        complete_chunk_id_set_verified=True,
        exact_id_smoke_verified=True,
        alias_target_verified=True,
        production_model=False,
        semantic_quality_evaluated=False,
        retrieval_performed=False,
        retrieval_quality_evaluated=False,
    )
    payload = canonical_index_manifest_bytes(manifest)

    assert parse_index_manifest_bytes(payload) == manifest
    assert index_manifest_sha256(payload) == index_manifest_sha256(
        canonical_index_manifest_bytes(parse_index_manifest_bytes(payload))
    )


def test_elasticsearch_adapter_exposes_filtered_bm25_and_dense_hits() -> None:
    client = _FakeSearchClient()
    backend = object.__new__(ElasticsearchSearchIndexBackend)
    backend._client = client
    filters = SearchQueryFilters(
        company_codes=("AAPL",),
        document_types=("10-K",),
        published_to="2024-12-31",
    )

    bm25 = backend.search_bm25(
        index_name="alphalens_filings_foundation_current",
        query="share repurchase authorization",
        filters=filters,
        fields=("contextualized_content^2", "content"),
        top_k=30,
    )
    dense = backend.search_dense(
        index_name="alphalens_filings_foundation_current",
        query_vector=(1.0,) + (0.0,) * 1_023,
        filters=filters,
        vector_field="dense_vector",
        top_k=30,
        num_candidates=100,
    )

    assert bm25.took_milliseconds == 7
    assert dense.hits[0].chunk_id == CHUNK_ID
    bm25_request = client.requests[0]
    dense_request = client.requests[1]
    assert bm25_request["query"]["bool"]["filter"] == [
        {"terms": {"company_code": ["AAPL"]}},
        {"terms": {"document_type": ["10-K"]}},
        {"range": {"published_date": {"lte": "2024-12-31"}}},
    ]
    assert dense_request["knn"]["k"] == 30
    assert dense_request["knn"]["num_candidates"] == 100
    assert dense_request["source_excludes"] == ("dense_vector",)


def test_elasticsearch_adapter_fails_closed_on_timed_out_search() -> None:
    client = _FakeSearchClient(timed_out=True)
    backend = object.__new__(ElasticsearchSearchIndexBackend)
    backend._client = client

    with pytest.raises(SearchIndexIntegrityError, match="timed out"):
        backend.search_bm25(
            index_name="alphalens_filings_foundation_current",
            query="share repurchase",
            filters=SearchQueryFilters(company_codes=("AAPL",)),
            fields=("contextualized_content^2", "content"),
            top_k=30,
        )


def _embedding_config():
    repository_root = Path(__file__).resolve().parents[4]
    return load_embedding_config(
        repository_root
        / "configs"
        / "embedding"
        / "deterministic-fixture-v1.json"
    )


def _index_config():
    repository_root = Path(__file__).resolve().parents[4]
    return load_index_config(
        repository_root / "configs" / "indexing" / "elasticsearch-v1.json"
    )


def _embedding_set(*, axis: int) -> EmbeddingSet:
    config = _embedding_config()
    vector = tuple(1.0 if index == axis else 0.0 for index in range(1024))
    return EmbeddingSet(
        schema_version="1.0",
        document_id=DOCUMENT_ID,
        source_hash=SOURCE_SHA256,
        document_ir_hash=DOCUMENT_IR_SHA256,
        chunk_set_hash=CHUNK_SET_SHA256,
        chunk_config_fingerprint="e" * 64,
        embedding_config_version=config.config_version,
        embedding_config_fingerprint=config.fingerprint,
        provider=config.provider,
        model_id=config.model_id,
        model_revision=config.model_revision,
        dimensions=config.dimensions,
        distance_metric=config.distance_metric,
        normalized=True,
        input_field=config.input_field,
        production_model=False,
        semantic_quality_evaluated=False,
        retrieval_performed=False,
        embeddings=(
            EmbeddingRecord(
                ordinal=0,
                chunk_id=CHUNK_ID,
                parent_chunk_id=PARENT_ID,
                content_hash="f" * 64,
                contextualized_content_hash="1" * 64,
                vector=vector,
            ),
        ),
        metrics=EmbeddingSetMetrics(
            child_count=1,
            vector_count=1,
            dimensions=1024,
            zero_vector_count=0,
            duplicate_vector_count=0,
            minimum_l2_norm=1,
            maximum_l2_norm=1,
            normalized_vectors=True,
            semantic_quality_evaluated=False,
        ),
    )


class _FakeApiResponse:
    def __init__(self, body: dict[str, object]) -> None:
        self.body = body


class _FakeSearchClient:
    def __init__(self, *, timed_out: bool = False) -> None:
        self.timed_out = timed_out
        self.requests: list[dict[str, object]] = []

    def search(self, **kwargs: object) -> _FakeApiResponse:
        self.requests.append(dict(kwargs))
        return _FakeApiResponse(
            {
                "took": 7,
                "timed_out": self.timed_out,
                "hits": {
                    "hits": [
                        {
                            "_id": CHUNK_ID,
                            "_score": 3.5,
                            "_source": {
                                "chunk_id": CHUNK_ID,
                                "parent_chunk_id": PARENT_ID,
                                "document_id": DOCUMENT_ID,
                                "company_code": "AAPL",
                                "document_type": "10-K",
                                "published_date": "2024-11-01",
                                "section_path": ["Share repurchase"],
                                "page_number": 22,
                                "content": "Authorized up to $110 billion.",
                                "contextualized_content": (
                                    "Company: Apple\n"
                                    "Authorized up to $110 billion."
                                ),
                                "content_hash": "e" * 64,
                                "contextualized_content_hash": "f" * 64,
                                "source_block_ids": (
                                    "block_document_embedding_fixture_"
                                    "p0022_b0027",
                                ),
                                "chunk_set_hash": CHUNK_SET_SHA256,
                                "embedding_config_fingerprint": "1" * 64,
                                "index_config_fingerprint": "2" * 64,
                            },
                        }
                    ]
                },
            }
        )
