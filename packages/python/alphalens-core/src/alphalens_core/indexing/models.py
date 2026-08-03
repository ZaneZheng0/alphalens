"""Versioned search-index configuration, identity, and audit contracts."""

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from alphalens_core.chunks import CHILD_CHUNK_ID_PATTERN, PARENT_CHUNK_ID_PATTERN
from alphalens_core.documents.models import DOCUMENT_ID_PATTERN, SHA256_PATTERN

INDEX_CONFIG_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{1,79}$"
INDEX_NAME_PATTERN = r"^[a-z0-9][a-z0-9_-]{1,254}$"
INDEX_IDENTITY_PATTERN = SHA256_PATTERN

type MappingScalar = str | bool | int


class IndexConfigError(ValueError):
    """Raised when committed index configuration cannot be trusted."""


class IndexManifestIntegrityError(ValueError):
    """Raised when serialized IndexManifest violates its canonical contract."""


class SearchIndexError(RuntimeError):
    """Base class for search-index backend failures."""


class SearchIndexUnavailableError(SearchIndexError):
    """Raised when the configured search engine cannot be reached."""


class SearchIndexIntegrityError(SearchIndexError):
    """Raised when runtime index state conflicts with expected identity."""


class IndexModel(BaseModel):
    """Base model for immutable index-domain values."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class DenseVectorIndexConfig(IndexModel):
    """Exact Elasticsearch dense-vector mapping contract."""

    field_name: Literal["dense_vector"]
    dimensions: Literal[1024]
    similarity: Literal["cosine"]
    index: Literal[True]
    index_options_type: Literal["hnsw"]
    m: int = Field(ge=4, le=128)
    ef_construction: int = Field(ge=16, le=1_024)


class IndexPublicationChecks(IndexModel):
    """Structural checks required before alias publication."""

    require_mapping_meta_match: Literal[True]
    require_document_count_match: Literal[True]
    require_complete_chunk_id_set: Literal[True]
    require_exact_id_smoke: Literal[True]


class IndexConfig(IndexModel):
    """Complete versioned Elasticsearch index configuration."""

    schema_version: Literal["1.0"]
    config_version: str = Field(pattern=INDEX_CONFIG_ID_PATTERN)
    engine: Literal["elasticsearch"]
    supported_server_major: Literal[8]
    required_plugins: tuple[str, ...] = Field(min_length=1)
    index_prefix: str = Field(pattern=INDEX_NAME_PATTERN)
    index_schema_version: str = Field(pattern=r"^v[0-9]{3}$")
    alias_name: str = Field(pattern=INDEX_NAME_PATTERN)
    number_of_shards: int = Field(ge=1, le=16)
    number_of_replicas: int = Field(ge=0, le=16)
    dynamic_mapping: Literal["strict"]
    text_analyzer: Literal["smartcn"]
    search_analyzer: Literal["smartcn"]
    dense_vector: DenseVectorIndexConfig
    bulk_batch_size: int = Field(ge=1, le=1_000)
    request_timeout_seconds: int = Field(ge=1, le=600)
    publication_checks: IndexPublicationChecks
    retrieval_quality_evaluated: Literal[False]

    @model_validator(mode="after")
    def validate_index_config(self) -> "IndexConfig":
        if len(self.required_plugins) != len(set(self.required_plugins)):
            raise ValueError("required Elasticsearch plugins must be unique")
        if "analysis-smartcn" not in self.required_plugins:
            raise ValueError("analysis-smartcn must be an explicitly required plugin")
        if self.alias_name.startswith(f"{self.index_prefix}_{self.index_schema_version}_"):
            raise ValueError("alias name must not look like a physical index name")
        return self

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(canonical_index_config_bytes(self)).hexdigest()


class SearchRuntimeInfo(IndexModel):
    """Verified search-engine identity and installed plugins."""

    engine: Literal["elasticsearch"]
    version: str = Field(min_length=1, max_length=40)
    major_version: int = Field(ge=1)
    installed_plugins: tuple[str, ...]


class SearchQueryFilters(IndexModel):
    """Hard filters applied identically to every retrieval lane."""

    company_codes: tuple[str, ...] = Field(min_length=1)
    document_ids: tuple[str, ...] = ()
    document_types: tuple[str, ...] = ()
    published_from: str | None = Field(
        default=None,
        pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
    )
    published_to: str | None = Field(
        default=None,
        pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$",
    )

    @model_validator(mode="after")
    def validate_filters(self) -> "SearchQueryFilters":
        if self.company_codes != tuple(
            code.strip().upper() for code in self.company_codes
        ):
            raise ValueError("search company codes must be uppercase and trimmed")
        for label, values in (
            ("company codes", self.company_codes),
            ("document IDs", self.document_ids),
            ("document types", self.document_types),
        ):
            if len(values) != len(set(values)):
                raise ValueError(f"search {label} must be unique")
        if (
            self.published_from
            and self.published_to
            and self.published_from > self.published_to
        ):
            raise ValueError(
                "search published_from cannot be after published_to"
            )
        return self


class SearchHit(IndexModel):
    """One strict Elasticsearch hit without the stored dense vector."""

    score: float
    chunk_id: str = Field(pattern=CHILD_CHUNK_ID_PATTERN)
    parent_chunk_id: str = Field(pattern=PARENT_CHUNK_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    document_type: str = Field(min_length=1, max_length=64)
    published_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    section_path: tuple[str, ...] = Field(min_length=1)
    page_number: int = Field(ge=1)
    content: str = Field(min_length=1)
    contextualized_content: str = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    contextualized_content_hash: str = Field(pattern=SHA256_PATTERN)
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_hit(self) -> "SearchHit":
        if not math.isfinite(self.score):
            raise ValueError("search hit score must be finite")
        if self.company_code != self.company_code.strip().upper():
            raise ValueError("search hit company_code must be uppercase")
        if (
            self.contextualized_content != self.content
            and not self.contextualized_content.endswith(f"\n{self.content}")
        ):
            raise ValueError(
                "search hit contextualized content must end with exact content"
            )
        return self


class SearchResultPage(IndexModel):
    """One provider-neutral ranked page plus engine timing."""

    took_milliseconds: int = Field(ge=0)
    timed_out: Literal[False]
    hits: tuple[SearchHit, ...]

    @model_validator(mode="after")
    def validate_page(self) -> "SearchResultPage":
        chunk_ids = [hit.chunk_id for hit in self.hits]
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("search result page cannot contain duplicate Child IDs")
        expected = sorted(
            self.hits,
            key=lambda hit: (-hit.score, hit.chunk_id),
        )
        if list(self.hits) != expected:
            raise ValueError(
                "search hits must use deterministic score and Child-ID ordering"
            )
        return self


class IndexDocument(IndexModel):
    """One strict Child retrieval record written to Elasticsearch."""

    chunk_id: str = Field(pattern=CHILD_CHUNK_ID_PATTERN)
    parent_chunk_id: str = Field(pattern=PARENT_CHUNK_ID_PATTERN)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    company_code: str = Field(min_length=1, max_length=32)
    document_type: str = Field(min_length=1, max_length=64)
    published_date: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    section_path: tuple[str, ...] = Field(min_length=1)
    page_number: int = Field(ge=1)
    content: str = Field(min_length=1)
    contextualized_content: str = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)
    contextualized_content_hash: str = Field(pattern=SHA256_PATTERN)
    source_block_ids: tuple[str, ...] = Field(min_length=1)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dense_vector: tuple[float, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_index_document(self) -> "IndexDocument":
        if len(self.dense_vector) != 1024:
            raise ValueError("index dense_vector must contain exactly 1,024 dimensions")
        if self.contextualized_content != self.content and not self.contextualized_content.endswith(
            f"\n{self.content}"
        ):
            raise ValueError("contextualized content must end with exact Child content")
        return self


class IndexInspection(IndexModel):
    """Read-only runtime state used for publication and API audit."""

    index_name: str = Field(pattern=INDEX_NAME_PATTERN)
    index_exists: bool
    alias_targets: tuple[str, ...]
    document_count: int | None = Field(default=None, ge=0)
    mapping_meta: dict[str, MappingScalar] | None = None
    found_chunk_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_inspection(self) -> "IndexInspection":
        if not self.index_exists:
            if self.document_count is not None or self.mapping_meta is not None:
                raise ValueError("missing index cannot expose count or mapping metadata")
            if self.found_chunk_ids:
                raise ValueError("missing index cannot expose found Chunk IDs")
        return self


class IndexVerification(IndexModel):
    """Deterministic comparison of runtime state with expected index identity."""

    mapping_meta_verified: bool
    document_count_verified: bool
    complete_chunk_id_set_verified: bool
    exact_id_smoke_verified: bool
    alias_target_verified: bool

    @property
    def structurally_verified(self) -> bool:
        return (
            self.mapping_meta_verified
            and self.document_count_verified
            and self.complete_chunk_id_set_verified
            and self.exact_id_smoke_verified
        )


class IndexManifest(IndexModel):
    """Verified immutable identity of one published physical index."""

    schema_version: Literal["1.0"]
    index_identity: str = Field(pattern=INDEX_IDENTITY_PATTERN)
    index_name: str = Field(pattern=INDEX_NAME_PATTERN)
    alias_name: str = Field(pattern=INDEX_NAME_PATTERN)
    engine: Literal["elasticsearch"]
    engine_version: str = Field(min_length=1, max_length=40)
    required_plugins: tuple[str, ...] = Field(min_length=1)
    document_id: str = Field(pattern=DOCUMENT_ID_PATTERN)
    source_hash: str = Field(pattern=SHA256_PATTERN)
    document_ir_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_set_hash: str = Field(pattern=SHA256_PATTERN)
    chunk_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    embedding_set_hash: str = Field(pattern=SHA256_PATTERN)
    embedding_config_version: str = Field(pattern=INDEX_CONFIG_ID_PATTERN)
    embedding_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    index_config_version: str = Field(pattern=INDEX_CONFIG_ID_PATTERN)
    index_config_fingerprint: str = Field(pattern=SHA256_PATTERN)
    chunk_id_set_hash: str = Field(pattern=SHA256_PATTERN)
    expected_document_count: int = Field(ge=1)
    indexed_document_count: int = Field(ge=1)
    plugin_verified: Literal[True]
    mapping_meta_verified: Literal[True]
    document_count_verified: Literal[True]
    complete_chunk_id_set_verified: Literal[True]
    exact_id_smoke_verified: Literal[True]
    alias_target_verified: Literal[True]
    production_model: Literal[False]
    semantic_quality_evaluated: Literal[False]
    retrieval_performed: Literal[False]
    retrieval_quality_evaluated: Literal[False]

    @model_validator(mode="after")
    def validate_manifest(self) -> "IndexManifest":
        if self.expected_document_count != self.indexed_document_count:
            raise ValueError("published index count must match expected count")
        return self


class SearchIndexBackend(Protocol):
    """Provider-neutral behavior required by Worker and index audit API."""

    def runtime_info(self) -> SearchRuntimeInfo:
        """Return verified server version and installed plugin names."""

        ...

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        """Create one new immutable physical index."""

        ...

    def bulk_index(
        self,
        *,
        index_name: str,
        documents: Sequence[IndexDocument],
        batch_size: int,
    ) -> None:
        """Write strict documents with Chunk IDs as Elasticsearch `_id` values."""

        ...

    def refresh(self, index_name: str) -> None:
        """Refresh one physical index before structural verification."""

        ...

    def inspect(
        self,
        *,
        index_name: str,
        alias_name: str,
        expected_chunk_ids: Sequence[str],
    ) -> IndexInspection:
        """Inspect index existence, mapping metadata, count, IDs, and alias targets."""

        ...

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        """Atomically point one alias at exactly one physical index."""

        ...

    def search_bm25(
        self,
        *,
        index_name: str,
        query: str,
        filters: SearchQueryFilters,
        fields: Sequence[str],
        top_k: int,
    ) -> SearchResultPage:
        """Run one filtered lexical search without returning dense vectors."""

        ...

    def search_dense(
        self,
        *,
        index_name: str,
        query_vector: Sequence[float],
        filters: SearchQueryFilters,
        vector_field: str,
        top_k: int,
        num_candidates: int,
    ) -> SearchResultPage:
        """Run one filtered HNSW search without returning dense vectors."""

        ...


def load_index_config(path: Path) -> IndexConfig:
    """Load one server-configured IndexConfig as strict UTF-8 JSON."""

    resolved_path = path.expanduser().resolve()
    if not resolved_path.is_file():
        raise IndexConfigError(f"Index config {resolved_path} does not exist.")
    try:
        payload = json.loads(resolved_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise IndexConfigError(
            f"Index config {resolved_path} is not valid UTF-8 JSON."
        ) from error
    try:
        return IndexConfig.model_validate(payload)
    except ValidationError as error:
        raise IndexConfigError(
            f"Index config {resolved_path} does not satisfy schema 1.0."
        ) from error


def canonical_index_config_bytes(config: IndexConfig) -> bytes:
    """Serialize the complete IndexConfig for full-content fingerprinting."""

    return _canonical_json_bytes(config)


def canonical_index_manifest_bytes(manifest: IndexManifest) -> bytes:
    """Serialize a verified index manifest into stable UTF-8 bytes."""

    return _canonical_json_bytes(manifest)


def parse_index_manifest_bytes(payload: bytes) -> IndexManifest:
    """Validate UTF-8, schema, and canonical serialization."""

    try:
        decoded = payload.decode("utf-8")
    except UnicodeDecodeError as error:
        raise IndexManifestIntegrityError("IndexManifest is not valid UTF-8.") from error
    try:
        manifest = IndexManifest.model_validate_json(decoded)
    except ValidationError as error:
        raise IndexManifestIntegrityError(
            "IndexManifest does not satisfy schema 1.0."
        ) from error
    if canonical_index_manifest_bytes(manifest) != payload:
        raise IndexManifestIntegrityError(
            "IndexManifest bytes are valid JSON but are not canonical."
        )
    return manifest


def index_manifest_sha256(payload: bytes) -> str:
    """Return the byte-level identity of canonical IndexManifest JSON."""

    return hashlib.sha256(payload).hexdigest()


def build_index_identity(
    *,
    chunk_set_hash: str,
    embedding_set_hash: str,
    embedding_config_fingerprint: str,
    index_config_fingerprint: str,
) -> str:
    """Build a full immutable index identity from upstream artifacts/configs."""

    payload = {
        "chunk_set_hash": chunk_set_hash,
        "embedding_config_fingerprint": embedding_config_fingerprint,
        "embedding_set_hash": embedding_set_hash,
        "index_config_fingerprint": index_config_fingerprint,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def build_physical_index_name(config: IndexConfig, index_identity: str) -> str:
    """Build an immutable physical name with a compact identity suffix."""

    if re.fullmatch(INDEX_IDENTITY_PATTERN, index_identity) is None:
        raise ValueError("index identity must be a lowercase SHA-256 hex digest")
    name = (
        f"{config.index_prefix}_{config.index_schema_version}_"
        f"{index_identity[:12]}"
    )
    if re.fullmatch(INDEX_NAME_PATTERN, name) is None:
        raise ValueError("derived physical index name is invalid")
    return name


def chunk_id_set_sha256(chunk_ids: Sequence[str]) -> str:
    """Hash the sorted complete Child ID set independently of input ordering."""

    unique = sorted(set(chunk_ids))
    if len(unique) != len(chunk_ids):
        raise ValueError("Chunk ID set cannot contain duplicates")
    if any(re.fullmatch(CHILD_CHUNK_ID_PATTERN, chunk_id) is None for chunk_id in unique):
        raise ValueError("Chunk ID set contains an invalid ID")
    payload = "\n".join(unique) + "\n"
    return hashlib.sha256(payload.encode()).hexdigest()


def expected_index_mapping_meta(
    *,
    index_identity: str,
    chunk_set_hash: str,
    embedding_set_hash: str,
    embedding_config_version: str,
    embedding_config_fingerprint: str,
    index_config: IndexConfig,
    chunk_ids: Sequence[str],
) -> dict[str, MappingScalar]:
    """Build the exact AlphaLens identity stored in Elasticsearch mapping `_meta`."""

    return {
        "alphalens_schema_version": "1.0",
        "index_identity": index_identity,
        "chunk_set_hash": chunk_set_hash,
        "embedding_set_hash": embedding_set_hash,
        "embedding_config_version": embedding_config_version,
        "embedding_config_fingerprint": embedding_config_fingerprint,
        "index_config_version": index_config.config_version,
        "index_config_fingerprint": index_config.fingerprint,
        "chunk_id_set_hash": chunk_id_set_sha256(chunk_ids),
        "production_model": False,
        "semantic_quality_evaluated": False,
        "retrieval_performed": False,
        "retrieval_quality_evaluated": False,
    }


def evaluate_index_inspection(
    inspection: IndexInspection,
    *,
    expected_mapping_meta: Mapping[str, MappingScalar],
    expected_chunk_ids: Sequence[str],
    alias_name: str,
) -> IndexVerification:
    """Compare an inspection with the complete expected structural identity."""

    expected_ids = tuple(sorted(expected_chunk_ids))
    found_ids = tuple(sorted(inspection.found_chunk_ids))
    count_verified = (
        inspection.index_exists
        and inspection.document_count == len(expected_ids)
    )
    complete_ids_verified = (
        inspection.index_exists
        and found_ids == expected_ids
        and count_verified
    )
    return IndexVerification(
        mapping_meta_verified=(
            inspection.index_exists
            and inspection.mapping_meta == dict(expected_mapping_meta)
        ),
        document_count_verified=count_verified,
        complete_chunk_id_set_verified=complete_ids_verified,
        exact_id_smoke_verified=complete_ids_verified and bool(expected_ids),
        alias_target_verified=(
            alias_name != ""
            and inspection.alias_targets == (inspection.index_name,)
        ),
    )


def build_elasticsearch_index_definition(
    *,
    config: IndexConfig,
    mapping_meta: Mapping[str, MappingScalar],
) -> tuple[dict[str, object], dict[str, object]]:
    """Build deterministic Elasticsearch settings and strict mappings."""

    settings: dict[str, object] = {
        "number_of_shards": config.number_of_shards,
        "number_of_replicas": config.number_of_replicas,
    }
    mappings: dict[str, object] = {
        "dynamic": config.dynamic_mapping,
        "_meta": dict(mapping_meta),
        "properties": {
            "chunk_id": {"type": "keyword"},
            "parent_chunk_id": {"type": "keyword"},
            "document_id": {"type": "keyword"},
            "company_code": {"type": "keyword"},
            "document_type": {"type": "keyword"},
            "published_date": {"type": "date", "format": "strict_date"},
            "section_path": {"type": "keyword"},
            "page_number": {"type": "integer"},
            "content": {
                "type": "text",
                "analyzer": config.text_analyzer,
                "search_analyzer": config.search_analyzer,
            },
            "contextualized_content": {
                "type": "text",
                "analyzer": config.text_analyzer,
                "search_analyzer": config.search_analyzer,
            },
            "content_hash": {"type": "keyword"},
            "contextualized_content_hash": {"type": "keyword"},
            "source_block_ids": {"type": "keyword"},
            "chunk_set_hash": {"type": "keyword"},
            "embedding_config_fingerprint": {"type": "keyword"},
            "index_config_fingerprint": {"type": "keyword"},
            config.dense_vector.field_name: {
                "type": "dense_vector",
                "dims": config.dense_vector.dimensions,
                "index": config.dense_vector.index,
                "similarity": config.dense_vector.similarity,
                "index_options": {
                    "type": config.dense_vector.index_options_type,
                    "m": config.dense_vector.m,
                    "ef_construction": config.dense_vector.ef_construction,
                },
            },
        },
    }
    return settings, mappings


def _canonical_json_bytes(model: BaseModel) -> bytes:
    payload = json.dumps(
        model.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return f"{payload}\n".encode()
