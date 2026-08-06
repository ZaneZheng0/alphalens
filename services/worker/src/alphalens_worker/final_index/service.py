"""Build the M21 selected-Qwen vectors and isolated final-corpus index."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from alphalens_core.chunks import (
    ChunkSet,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.final_corpus import (
    FinalCorpusDocument,
    FinalCorpusIntegrityError,
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import (
    IndexConfig,
    IndexDocument,
    IndexInspection,
    SearchIndexBackend,
    SearchRuntimeInfo,
    build_elasticsearch_index_definition,
    build_physical_index_name,
    chunk_id_set_sha256,
    evaluate_index_inspection,
)
from alphalens_eval import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionCandidateConfig,
    FinalEmbeddingCorpusManifest,
    FinalIndexReport,
    FinalQwenEmbeddingConfig,
    FinalVectorArtifact,
    QwenFoundationEmbeddingConfig,
    build_final_index_identity,
    canonical_final_embedding_manifest_bytes,
    canonical_final_index_report_bytes,
    expected_final_index_mapping_meta,
    load_embedding_selection_config,
    load_embedding_selection_report,
    load_final_embedding_config,
    load_final_embedding_manifest,
    load_final_index_report,
    load_foundation_embedding_config,
    validate_embedding_selection_report_config,
    validate_final_embedding_config,
    validate_final_embedding_manifest,
    validate_final_index_report,
    validate_foundation_embedding_config,
)
from pydantic import BaseModel, ConfigDict

from alphalens_worker.model_eval.cache import (
    DocumentVectorCache,
    DocumentVectorCacheResult,
)
from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    ModelRuntimeIntegrityError,
    build_candidate_runtime_directory,
    build_document_vector_cache_directory,
    parse_candidate_runtime_manifest_bytes,
    validate_candidate_runtime_manifest_identity,
    verify_runtime_files,
)
from alphalens_worker.model_eval.runtime import OnnxEmbeddingRuntime


class FinalIndexBuildError(RuntimeError):
    """Raised when M21 vector or Elasticsearch identities cannot be trusted."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def load_final_chunk_set(*, raw_root: Path, document: FinalCorpusDocument) -> ChunkSet:
    """Load and verify one M21 ChunkSet from its source-owned final-corpus path."""

    if document.source.source_kind == "sec_inline_xbrl_html":
        path = (
            raw_root
            / "final-corpus-v1"
            / "documents"
            / document.document_id
            / "chunk-set"
            / f"{document.chunk_set_sha256}.json"
        )
        expected_source_hash = document.viewer_pdf.pdf_sha256
    else:
        path = raw_root / build_chunk_set_object_key(
            document.document_id,
            document.document_ir_sha256,
            document.chunk_config_fingerprint,
        )
        expected_source_hash = document.source.source_sha256
    if not path.is_file():
        raise FinalIndexBuildError(
            "final_index_chunk_set_missing",
            f"Final ChunkSet is missing for {document.document_id}.",
        )
    payload = path.read_bytes()
    try:
        chunk_set = parse_chunk_set_bytes(payload)
    except Exception as error:
        raise FinalIndexBuildError(
            "final_index_chunk_set_invalid",
            f"Final ChunkSet is invalid for {document.document_id}.",
        ) from error
    if (
        hashlib.sha256(payload).hexdigest() != document.chunk_set_sha256
        or chunk_set.document_id != document.document_id
        or chunk_set.source_hash != expected_source_hash
        or chunk_set.document_ir_hash != document.document_ir_sha256
        or chunk_set.chunk_config_version != document.chunk_config_version
        or chunk_set.chunk_config_fingerprint != document.chunk_config_fingerprint
        or len(chunk_set.children) != document.child_count
    ):
        raise FinalIndexBuildError(
            "final_index_chunk_set_identity_conflict",
            f"Final ChunkSet identity conflicts for {document.document_id}.",
        )
    return chunk_set


@dataclass(frozen=True)
class FinalIndexPaths:
    selection_config_path: Path
    selection_report_path: Path
    foundation_embedding_config_path: Path
    final_embedding_config_path: Path
    final_corpus_path: Path
    raw_root: Path
    runtime_root: Path
    foundation_vector_cache_root: Path
    vector_cache_root: Path
    embedding_manifest_path: Path
    index_report_path: Path


class FinalIndexBuildResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["FINAL_INDEX_PUBLISHED", "FINAL_INDEX_VERIFIED"]
    physical_index_status: Literal["CREATED", "ALREADY_PRESENT"]
    alias_status: Literal["SWITCHED", "ALREADY_CURRENT"]
    embedding_manifest_status: Literal["STORED", "ALREADY_PRESENT"]
    index_report_status: Literal["STORED", "ALREADY_PRESENT"]
    selected_candidate_id: Literal["qwen3-embedding-0.6b"]
    source_document_count: Literal[123]
    indexed_child_count: int
    embedding_manifest_fingerprint: str
    index_report_fingerprint: str
    index_identity: str
    index_name: str
    alias_name: Literal["alphalens_final_corpus_current"]
    engine_version: str
    runtime_agent_network_access: Literal[False] = False
    production_approved: Literal[False] = False
    retrieval_quality_claimable: Literal[False] = False


class FinalEmbeddingBuildResult(BaseModel):
    """Bounded embedding-only publication used by explicit M23 operations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["FINAL_EMBEDDINGS_PUBLISHED", "FINAL_EMBEDDINGS_VERIFIED"]
    embedding_manifest_status: Literal["STORED", "ALREADY_PRESENT"]
    selected_candidate_id: Literal["qwen3-embedding-0.6b"]
    source_document_count: Literal[123]
    embedded_child_count: int
    embedding_manifest_fingerprint: str
    runtime_agent_network_access: Literal[False] = False
    production_approved: Literal[False] = False


@dataclass(frozen=True)
class _ResolvedFinalDocument:
    document: FinalCorpusDocument
    chunk_set: ChunkSet
    vector_cache: DocumentVectorCacheResult
    embedding_observation: _FinalEmbeddingObservation


@dataclass(frozen=True)
class _FinalEmbeddingObservation:
    source_maximum_token_count: int
    maximum_window_token_count: int
    overflow_input_count: int
    encoded_window_count: int


@dataclass(frozen=True)
class _EmbeddingWindowPlan:
    input_texts: tuple[str, ...]
    source_token_counts: tuple[int, ...]
    window_texts: tuple[str, ...]
    window_owner_indices: tuple[int, ...]
    window_token_counts: tuple[int, ...]
    windows_per_input: tuple[int, ...]

    @property
    def observation(self) -> _FinalEmbeddingObservation:
        return _FinalEmbeddingObservation(
            source_maximum_token_count=max(self.source_token_counts),
            maximum_window_token_count=max(self.window_token_counts),
            overflow_input_count=sum(value > 1 for value in self.windows_per_input),
            encoded_window_count=len(self.window_texts),
        )


class _EmbeddingRuntime(Protocol):
    def encode(
        self,
        texts: Sequence[str],
    ) -> tuple[np.ndarray, tuple[int, ...]]: ...


def build_final_embedding_window_plan(
    inputs: Sequence[tuple[str, str]],
    *,
    token_counter: Callable[[Sequence[str]], tuple[int, ...]],
    maximum_sequence_length: int,
    overlap_tokens: int,
    maximum_windows_per_input: int,
) -> _EmbeddingWindowPlan:
    """Create complete token-bounded windows without silently discarding text."""

    if not inputs:
        raise ModelRuntimeIntegrityError("Final embedding inputs cannot be empty.")
    if maximum_sequence_length < 2 or overlap_tokens < 0:
        raise ModelRuntimeIntegrityError("Final embedding window bounds are invalid.")
    if maximum_windows_per_input < 1:
        raise ModelRuntimeIntegrityError("Final embedding window count must be positive.")
    input_texts = tuple(f"{prefix}\n{content}" for prefix, content in inputs)
    source_token_counts = token_counter(input_texts)
    if len(source_token_counts) != len(input_texts) or min(source_token_counts) < 1:
        raise ModelRuntimeIntegrityError(
            "Final embedding source token counts conflict with ordered inputs."
        )

    window_texts: list[str] = []
    window_owner_indices: list[int] = []
    windows_per_input: list[int] = []
    for owner_index, ((prefix, content), source_count) in enumerate(
        zip(inputs, source_token_counts, strict=True)
    ):
        if not prefix or not content:
            raise ModelRuntimeIntegrityError(
                "Final embedding prefix and content must both be non-empty."
            )
        if source_count <= maximum_sequence_length:
            windows = (content,)
        else:
            windows = _split_contextualized_content(
                prefix=prefix,
                content=content,
                token_counter=token_counter,
                maximum_sequence_length=maximum_sequence_length,
                overlap_tokens=overlap_tokens,
                maximum_windows=maximum_windows_per_input,
            )
        windows_per_input.append(len(windows))
        for window in windows:
            window_texts.append(f"{prefix}\n{window}")
            window_owner_indices.append(owner_index)

    window_token_counts = token_counter(tuple(window_texts))
    if (
        len(window_token_counts) != len(window_texts)
        or min(window_token_counts) < 1
        or max(window_token_counts) > maximum_sequence_length
    ):
        raise ModelRuntimeIntegrityError(
            "Final embedding windows violate the frozen sequence length."
        )
    return _EmbeddingWindowPlan(
        input_texts=input_texts,
        source_token_counts=source_token_counts,
        window_texts=tuple(window_texts),
        window_owner_indices=tuple(window_owner_indices),
        window_token_counts=window_token_counts,
        windows_per_input=tuple(windows_per_input),
    )


def encode_final_embedding_window_plan(
    runtime: _EmbeddingRuntime,
    plan: _EmbeddingWindowPlan,
) -> tuple[np.ndarray, tuple[int, ...]]:
    """Encode every bounded window and reduce each Child to one normalized vector."""

    window_vectors, actual_counts = runtime.encode(plan.window_texts)
    if actual_counts != plan.window_token_counts:
        raise ModelRuntimeIntegrityError(
            "Final embedding window token counts changed between planning and encoding."
        )
    output = np.empty(
        (len(plan.input_texts), window_vectors.shape[1]),
        dtype=np.float32,
    )
    maximum_counts: list[int] = []
    cursor = 0
    for owner_index, window_count in enumerate(plan.windows_per_input):
        stop = cursor + window_count
        owner_indices = plan.window_owner_indices[cursor:stop]
        if owner_indices != (owner_index,) * window_count:
            raise ModelRuntimeIntegrityError(
                "Final embedding window ownership is not contiguous."
            )
        vectors = np.asarray(window_vectors[cursor:stop], dtype=np.float32)
        if window_count == 1:
            pooled = vectors[0]
        else:
            pooled = np.mean(vectors, axis=0, dtype=np.float32)
            norm = float(np.linalg.norm(pooled))
            if not np.isfinite(norm) or norm == 0:
                raise ModelRuntimeIntegrityError(
                    "Final embedding window pooling produced an invalid norm."
                )
            pooled = pooled / norm
        output[owner_index] = pooled
        maximum_counts.append(max(plan.window_token_counts[cursor:stop]))
        cursor = stop
    if cursor != len(plan.window_texts):
        raise ModelRuntimeIntegrityError("Final embedding windows were not fully reduced.")
    return output, tuple(maximum_counts)


def _split_contextualized_content(
    *,
    prefix: str,
    content: str,
    token_counter: Callable[[Sequence[str]], tuple[int, ...]],
    maximum_sequence_length: int,
    overlap_tokens: int,
    maximum_windows: int,
) -> tuple[str, ...]:
    if token_counter((f"{prefix}\n",))[0] >= maximum_sequence_length:
        raise ModelRuntimeIntegrityError(
            "Final embedding context prefix alone exceeds the frozen sequence length."
        )
    windows: list[str] = []
    start = 0
    while start < len(content):
        end = _maximum_fitting_end(
            prefix=prefix,
            content=content,
            start=start,
            token_counter=token_counter,
            maximum_sequence_length=maximum_sequence_length,
        )
        if end < len(content):
            end = _preferred_text_boundary(content, start=start, maximum_end=end)
        if end <= start:
            raise ModelRuntimeIntegrityError(
                "Final embedding window planner could not make forward progress."
            )
        window = content[start:end]
        if token_counter((f"{prefix}\n{window}",))[0] > maximum_sequence_length:
            raise ModelRuntimeIntegrityError(
                "Final embedding boundary selection exceeded the sequence length."
            )
        windows.append(window)
        if len(windows) > maximum_windows:
            raise ModelRuntimeIntegrityError(
                "Final embedding input requires more than the configured window bound."
            )
        if end == len(content):
            break
        overlap_start = _overlap_start_by_tokens(
            content,
            start=start,
            end=end,
            token_counter=token_counter,
            overlap_tokens=overlap_tokens,
        )
        start = overlap_start if start < overlap_start < end else end
    return tuple(windows)


def _maximum_fitting_end(
    *,
    prefix: str,
    content: str,
    start: int,
    token_counter: Callable[[Sequence[str]], tuple[int, ...]],
    maximum_sequence_length: int,
) -> int:
    low = start + 1
    high = len(content)
    best = start
    while low <= high:
        middle = (low + high) // 2
        count = token_counter((f"{prefix}\n{content[start:middle]}",))[0]
        if count <= maximum_sequence_length:
            best = middle
            low = middle + 1
        else:
            high = middle - 1
    return best


def _preferred_text_boundary(content: str, *, start: int, maximum_end: int) -> int:
    minimum_end = start + max(1, (maximum_end - start) * 3 // 5)
    for marker in ("\n\n", "\n", ". ", "; ", ", ", " "):
        position = content.rfind(marker, minimum_end, maximum_end)
        if position >= minimum_end:
            return position + len(marker)
    return maximum_end


def _overlap_start_by_tokens(
    content: str,
    *,
    start: int,
    end: int,
    token_counter: Callable[[Sequence[str]], tuple[int, ...]],
    overlap_tokens: int,
) -> int:
    if overlap_tokens == 0:
        return end
    low = start + 1
    high = end
    best = end
    while low <= high:
        middle = (low + high) // 2
        count = token_counter((content[middle:end],))[0]
        if count <= overlap_tokens:
            best = middle
            high = middle - 1
        else:
            low = middle + 1
    return best


@dataclass(frozen=True)
class _OwnerIdentities:
    selection_config: EmbeddingModelSelectionConfig
    candidate: EmbeddingSelectionCandidateConfig
    runtime_directory: Path
    runtime_manifest: CandidateRuntimeManifest
    foundation_config: QwenFoundationEmbeddingConfig
    final_config: FinalQwenEmbeddingConfig
    corpus: FinalCorpusManifest


class FinalIndexService:
    """Create resumable selected-Qwen caches and one immutable M21 index."""

    def __init__(
        self,
        *,
        paths: FinalIndexPaths,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._paths = paths
        self._index_config = index_config
        self._search_backend = search_backend
        if (
            index_config.config_version != "elasticsearch-final-corpus-v1"
            or index_config.alias_name != "alphalens_final_corpus_current"
            or index_config.index_prefix != "alphalens_final"
        ):
            raise FinalIndexBuildError(
                "final_index_config_identity_conflict",
                "M21 requires the committed isolated final-corpus index Config.",
            )

    def publish(self, *, published_on: date, write: bool) -> FinalIndexBuildResult:
        owners = self._load_owner_identities()
        if published_on != owners.corpus.frozen_on:
            raise FinalIndexBuildError(
                "final_index_date_conflict",
                "M21 index report date must equal the frozen final-corpus date.",
            )
        documents = self._resolve_documents(owners=owners, write=write)
        embedding_manifest, embedding_status = self._materialize_embedding_manifest(
            published_on=published_on,
            owners=owners,
            documents=documents,
            write=write,
        )
        expected_chunk_ids = tuple(
            child.chunk_id for document in documents for child in document.chunk_set.children
        )
        if len(expected_chunk_ids) != len(set(expected_chunk_ids)):
            raise FinalIndexBuildError(
                "final_index_duplicate_chunk_id",
                "M21 final corpus contains duplicate Child IDs.",
            )
        complete_chunk_id_set_hash = chunk_id_set_sha256(expected_chunk_ids)
        index_identity = build_final_index_identity(
            corpus_fingerprint=owners.corpus.fingerprint,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            embedding_config_fingerprint=owners.final_config.fingerprint,
            index_config_fingerprint=self._index_config.fingerprint,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
        )
        index_name = build_physical_index_name(self._index_config, index_identity)
        mapping_meta = expected_final_index_mapping_meta(
            corpus=owners.corpus,
            embedding_config=owners.final_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
            index_identity=index_identity,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
        )
        runtime = self._verify_search_runtime()
        initial = self._search_backend.inspect(
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            expected_chunk_ids=expected_chunk_ids,
        )
        if initial.index_exists:
            self._require_index_integrity(
                initial,
                mapping_meta=mapping_meta,
                expected_chunk_ids=expected_chunk_ids,
            )
            physical_status: Literal["CREATED", "ALREADY_PRESENT"] = "ALREADY_PRESENT"
        else:
            if not write:
                raise FinalIndexBuildError(
                    "final_index_write_required",
                    "Run the explicit M21 final-index build before offline verification.",
                )
            settings, mappings = build_elasticsearch_index_definition(
                config=self._index_config,
                mapping_meta=mapping_meta,
            )
            self._search_backend.create_index(
                index_name=index_name,
                settings=settings,
                mappings=mappings,
            )
            empty = self._search_backend.inspect(
                index_name=index_name,
                alias_name=self._index_config.alias_name,
                expected_chunk_ids=(),
            )
            if (
                not empty.index_exists
                or empty.mapping_meta != mapping_meta
                or empty.document_count != 0
            ):
                raise FinalIndexBuildError(
                    "final_index_empty_identity_conflict",
                    "New final-corpus index does not match its expected empty identity.",
                )
            for document in documents:
                self._search_backend.bulk_index(
                    index_name=index_name,
                    documents=self._build_index_documents(
                        document,
                        embedding_config=owners.final_config,
                    ),
                    batch_size=self._index_config.bulk_batch_size,
                )
            self._search_backend.refresh(index_name)
            populated = self._search_backend.inspect(
                index_name=index_name,
                alias_name=self._index_config.alias_name,
                expected_chunk_ids=expected_chunk_ids,
            )
            self._require_index_integrity(
                populated,
                mapping_meta=mapping_meta,
                expected_chunk_ids=expected_chunk_ids,
            )
            physical_status = "CREATED"

        alias_was_current = initial.alias_targets == (index_name,)
        if not alias_was_current:
            if not write:
                raise FinalIndexBuildError(
                    "final_index_alias_write_required",
                    "Final-corpus Alias is not current; explicit publication is required.",
                )
            self._search_backend.switch_alias(
                alias_name=self._index_config.alias_name,
                index_name=index_name,
            )
        final = self._search_backend.inspect(
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            expected_chunk_ids=expected_chunk_ids,
        )
        verification = evaluate_index_inspection(
            final,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=self._index_config.alias_name,
        )
        if not verification.structurally_verified or not verification.alias_target_verified:
            raise FinalIndexBuildError(
                "final_index_publication_verification_failed",
                "Published M21 final index or Alias conflicts with expected identity.",
            )
        report, report_status = self._materialize_index_report(
            published_on=published_on,
            owners=owners,
            embedding_manifest=embedding_manifest,
            runtime=runtime,
            index_identity=index_identity,
            index_name=index_name,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
            write=write,
        )
        return FinalIndexBuildResult(
            status="FINAL_INDEX_PUBLISHED" if write else "FINAL_INDEX_VERIFIED",
            physical_index_status=physical_status,
            alias_status="ALREADY_CURRENT" if alias_was_current else "SWITCHED",
            embedding_manifest_status=embedding_status,
            index_report_status=report_status,
            selected_candidate_id="qwen3-embedding-0.6b",
            source_document_count=123,
            indexed_child_count=embedding_manifest.child_count,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            index_report_fingerprint=report.fingerprint,
            index_identity=index_identity,
            index_name=index_name,
            alias_name="alphalens_final_corpus_current",
            engine_version=runtime.version,
        )

    def ensure_embeddings(
        self,
        *,
        published_on: date,
        write: bool,
    ) -> FinalEmbeddingBuildResult:
        """Create or verify all immutable final-corpus vector caches without indexing."""

        owners = self._load_owner_identities()
        if published_on != owners.corpus.frozen_on:
            raise FinalIndexBuildError(
                "final_embedding_date_conflict",
                "M21 embedding Manifest date must equal the frozen corpus date.",
            )
        documents = self._resolve_documents(owners=owners, write=write)
        manifest, status = self._materialize_embedding_manifest(
            published_on=published_on,
            owners=owners,
            documents=documents,
            write=write,
        )
        return FinalEmbeddingBuildResult(
            status=(
                "FINAL_EMBEDDINGS_PUBLISHED"
                if write
                else "FINAL_EMBEDDINGS_VERIFIED"
            ),
            embedding_manifest_status=status,
            selected_candidate_id="qwen3-embedding-0.6b",
            source_document_count=123,
            embedded_child_count=manifest.child_count,
            embedding_manifest_fingerprint=manifest.fingerprint,
        )

    def _load_owner_identities(self) -> _OwnerIdentities:
        selection_config = load_embedding_selection_config(self._paths.selection_config_path)
        selection_report = load_embedding_selection_report(self._paths.selection_report_path)
        validate_embedding_selection_report_config(selection_report, selection_config)
        foundation_config = load_foundation_embedding_config(
            self._paths.foundation_embedding_config_path
        )
        validate_foundation_embedding_config(
            foundation_config,
            selection_config=selection_config,
            selection_report=selection_report,
        )
        final_config = load_final_embedding_config(self._paths.final_embedding_config_path)
        validate_final_embedding_config(final_config, foundation_config=foundation_config)
        try:
            corpus = parse_final_corpus_manifest_bytes(
                self._paths.final_corpus_path.read_bytes()
            )
            validate_final_corpus_manifest(corpus)
        except (OSError, FinalCorpusIntegrityError) as error:
            raise FinalIndexBuildError(
                "final_index_corpus_identity_error",
                "M21 final-corpus Manifest is missing or cannot be verified.",
            ) from error
        candidate = next(
            value
            for value in selection_config.candidates
            if value.candidate_id == final_config.candidate_id
        )
        runtime_directory = build_candidate_runtime_directory(
            self._paths.runtime_root,
            config=selection_config,
            candidate=candidate,
        )
        runtime_manifest_path = runtime_directory / "runtime-manifest.json"
        if not runtime_manifest_path.is_file():
            raise FinalIndexBuildError(
                "final_index_runtime_manifest_missing",
                "Selected Qwen Runtime Manifest is missing.",
            )
        try:
            runtime_manifest = parse_candidate_runtime_manifest_bytes(
                runtime_manifest_path.read_bytes()
            )
            validate_candidate_runtime_manifest_identity(
                runtime_manifest,
                config=selection_config,
                candidate=candidate,
            )
            verify_runtime_files(runtime_directory, runtime_manifest)
        except (OSError, ModelRuntimeIntegrityError) as error:
            raise FinalIndexBuildError(
                "final_index_runtime_identity_conflict",
                "Selected Qwen runtime files could not be verified.",
            ) from error
        if runtime_manifest.fingerprint != final_config.runtime_fingerprint:
            raise FinalIndexBuildError(
                "final_index_runtime_fingerprint_conflict",
                "Selected Qwen runtime fingerprint conflicts with M21 Config.",
            )
        return _OwnerIdentities(
            selection_config=selection_config,
            candidate=candidate,
            runtime_directory=runtime_directory,
            runtime_manifest=runtime_manifest,
            foundation_config=foundation_config,
            final_config=final_config,
            corpus=corpus,
        )

    def _resolve_documents(
        self,
        *,
        owners: _OwnerIdentities,
        write: bool,
    ) -> tuple[_ResolvedFinalDocument, ...]:
        final_cache = DocumentVectorCache(self._paths.vector_cache_root)
        foundation_cache = DocumentVectorCache(self._paths.foundation_vector_cache_root)
        runtime: OnnxEmbeddingRuntime | None = None

        def get_runtime() -> OnnxEmbeddingRuntime:
            nonlocal runtime
            if runtime is None:
                runtime = OnnxEmbeddingRuntime(
                    config=owners.selection_config,
                    candidate=owners.candidate,
                    runtime_directory=owners.runtime_directory,
                )
            return runtime

        resolved: list[_ResolvedFinalDocument] = []
        for document in owners.corpus.documents:
            chunk_set = self._load_chunk_set(document)
            chunk_ids = tuple(value.chunk_id for value in chunk_set.children)
            embedding_inputs = tuple(
                (child.context_prefix, child.content) for child in chunk_set.children
            )
            plan = build_final_embedding_window_plan(
                embedding_inputs,
                token_counter=get_runtime().token_counts,
                maximum_sequence_length=owners.final_config.maximum_sequence_length,
                overlap_tokens=owners.final_config.token_window_overlap_tokens,
                maximum_windows_per_input=(
                    owners.final_config.maximum_windows_per_input
                ),
            )

            def encode_document(
                texts: Sequence[str],
                *,
                expected_plan: _EmbeddingWindowPlan = plan,
            ) -> tuple[np.ndarray, tuple[int, ...]]:
                if tuple(texts) != expected_plan.input_texts:
                    raise ModelRuntimeIntegrityError(
                        "Final embedding cache inputs changed after token preflight."
                    )
                return encode_final_embedding_window_plan(
                    get_runtime(),
                    expected_plan,
                )

            try:
                final_directory = build_document_vector_cache_directory(
                    self._paths.vector_cache_root,
                    candidate_config_fingerprint=owners.candidate.fingerprint,
                    runtime_fingerprint=owners.runtime_manifest.fingerprint,
                    document_id=document.document_id,
                    chunk_set_hash=document.chunk_set_sha256,
                )
                foundation_directory = build_document_vector_cache_directory(
                    self._paths.foundation_vector_cache_root,
                    candidate_config_fingerprint=owners.candidate.fingerprint,
                    runtime_fingerprint=owners.runtime_manifest.fingerprint,
                    document_id=document.document_id,
                    chunk_set_hash=document.chunk_set_sha256,
                )
                cache = final_cache
                if final_directory.is_dir():
                    vector_cache = final_cache.load_existing(
                        candidate=owners.candidate,
                        runtime_manifest=owners.runtime_manifest,
                        document_id=document.document_id,
                        chunk_set_hash=document.chunk_set_sha256,
                        chunk_config_fingerprint=document.chunk_config_fingerprint,
                        chunk_ids=chunk_ids,
                    )
                elif (
                    document.source.source_kind == "legacy_official_pdf"
                    and foundation_directory.is_dir()
                ):
                    vector_cache = foundation_cache.load_existing(
                        candidate=owners.candidate,
                        runtime_manifest=owners.runtime_manifest,
                        document_id=document.document_id,
                        chunk_set_hash=document.chunk_set_sha256,
                        chunk_config_fingerprint=document.chunk_config_fingerprint,
                        chunk_ids=chunk_ids,
                    )
                elif write:
                    vector_cache = cache.load_or_create(
                        candidate=owners.candidate,
                        runtime_manifest=owners.runtime_manifest,
                        document_id=document.document_id,
                        chunk_set_hash=document.chunk_set_sha256,
                        chunk_config_fingerprint=document.chunk_config_fingerprint,
                        chunk_ids=chunk_ids,
                        texts=tuple(
                            f"{child.context_prefix}\n{child.content}"
                            for child in chunk_set.children
                        ),
                        encoder=encode_document,
                    )
                else:
                    vector_cache = final_cache.load_existing(
                        candidate=owners.candidate,
                        runtime_manifest=owners.runtime_manifest,
                        document_id=document.document_id,
                        chunk_set_hash=document.chunk_set_sha256,
                        chunk_config_fingerprint=document.chunk_config_fingerprint,
                        chunk_ids=chunk_ids,
                    )
            except ModelRuntimeIntegrityError as error:
                raise FinalIndexBuildError(
                    "final_index_vector_artifact_error",
                    f"Selected Qwen vectors failed for {document.document_id}.",
                ) from error
            if (
                vector_cache.manifest.runtime_fingerprint
                != owners.final_config.runtime_fingerprint
                or vector_cache.manifest.vector_count != document.child_count
                or vector_cache.manifest.maximum_token_count
                != plan.observation.maximum_window_token_count
            ):
                raise FinalIndexBuildError(
                    "final_index_vector_identity_conflict",
                    f"Selected Qwen vector identity conflicts for {document.document_id}.",
                )
            resolved.append(
                _ResolvedFinalDocument(
                    document=document,
                    chunk_set=chunk_set,
                    vector_cache=vector_cache,
                    embedding_observation=plan.observation,
                )
            )
        return tuple(resolved)

    def _load_chunk_set(self, document: FinalCorpusDocument) -> ChunkSet:
        return load_final_chunk_set(raw_root=self._paths.raw_root, document=document)

    def _materialize_embedding_manifest(
        self,
        *,
        published_on: date,
        owners: _OwnerIdentities,
        documents: tuple[_ResolvedFinalDocument, ...],
        write: bool,
    ) -> tuple[FinalEmbeddingCorpusManifest, Literal["STORED", "ALREADY_PRESENT"]]:
        path = self._paths.embedding_manifest_path.expanduser().resolve()
        existing = load_final_embedding_manifest(path) if path.is_file() else None
        if existing is None and not write:
            raise FinalIndexBuildError(
                "final_embedding_manifest_write_required",
                "Run the explicit M21 vector build before offline verification.",
            )
        generated_on = existing.generated_on if existing else published_on
        manifest = FinalEmbeddingCorpusManifest(
            schema_version="1.0",
            manifest_id="qwen_embedding_final_corpus",
            manifest_version="qwen_embedding_final_corpus_v1",
            generated_on=generated_on,
            corpus_id=owners.corpus.corpus_id,
            corpus_version=owners.corpus.corpus_version,
            corpus_fingerprint=owners.corpus.fingerprint,
            embedding_config_version=owners.final_config.config_version,
            embedding_config_fingerprint=owners.final_config.fingerprint,
            foundation_config_fingerprint=owners.final_config.foundation_config_fingerprint,
            candidate_id=owners.final_config.candidate_id,
            runtime_fingerprint=owners.final_config.runtime_fingerprint,
            artifacts=tuple(
                FinalVectorArtifact(
                    ordinal=value.document.ordinal,
                    document_id=value.document.document_id,
                    company_code=value.document.company_code,
                    split=value.document.split,
                    published_date=value.document.filing_date,
                    chunk_source_hash=(
                        value.document.viewer_pdf.pdf_sha256
                        if value.document.source.source_kind == "sec_inline_xbrl_html"
                        else value.document.source.source_sha256
                    ),
                    document_ir_hash=value.document.document_ir_sha256,
                    chunk_set_hash=value.document.chunk_set_sha256,
                    chunk_config_fingerprint=value.document.chunk_config_fingerprint,
                    cache_manifest_fingerprint=value.vector_cache.manifest.fingerprint,
                    vector_file_sha256=value.vector_cache.manifest.vector_file_sha256,
                    vector_file_size_bytes=value.vector_cache.manifest.vector_file_size_bytes,
                    ordered_chunk_ids_sha256=value.vector_cache.manifest.chunk_ids_sha256,
                    vector_count=value.vector_cache.manifest.vector_count,
                    dimensions=1024,
                    maximum_token_count=value.vector_cache.manifest.maximum_token_count,
                    source_maximum_token_count=(
                        value.embedding_observation.source_maximum_token_count
                    ),
                    overflow_input_count=(
                        value.embedding_observation.overflow_input_count
                    ),
                    encoded_window_count=(
                        value.embedding_observation.encoded_window_count
                    ),
                    long_input_policy=owners.final_config.long_input_policy,
                    truncated_input_count=0,
                    normalized_vectors=True,
                )
                for value in documents
            ),
            company_count=11,
            document_count=123,
            child_count=sum(len(value.chunk_set.children) for value in documents),
            maximum_source_token_count=max(
                value.embedding_observation.source_maximum_token_count
                for value in documents
            ),
            maximum_window_token_count=max(
                value.embedding_observation.maximum_window_token_count
                for value in documents
            ),
            overflow_input_count=sum(
                value.embedding_observation.overflow_input_count for value in documents
            ),
            encoded_window_count=sum(
                value.embedding_observation.encoded_window_count for value in documents
            ),
            long_input_policy=owners.final_config.long_input_policy,
            silent_truncation_allowed=False,
            all_vector_artifacts_verified=True,
            selected_for_indexing=True,
            production_approved=False,
            retrieval_quality_claimable=False,
            limitations=(
                "The selected Qwen runtime is reused without changing the frozen M8/M9 "
                "identities; this Manifest binds it to the independent M21 corpus.",
                "Inputs above 1,024 exact tokenizer tokens use bounded overlapping windows "
                "with repeated context prefixes and normalized mean pooling; no token is "
                "silently discarded.",
                "M21 publishes vector/index identities only; unified quality and production "
                "approval remain M22-M23.",
            ),
        )
        validate_final_embedding_manifest(
            manifest,
            config=owners.final_config,
            corpus=owners.corpus,
        )
        payload = canonical_final_embedding_manifest_bytes(manifest)
        if existing is None:
            self._write_immutable(path, payload)
            return manifest, "STORED"
        if existing != manifest or path.read_bytes() != payload:
            raise FinalIndexBuildError(
                "final_embedding_manifest_conflict",
                "Existing final embedding Manifest conflicts with verified vector artifacts.",
            )
        return existing, "ALREADY_PRESENT"

    def _materialize_index_report(
        self,
        *,
        published_on: date,
        owners: _OwnerIdentities,
        embedding_manifest: FinalEmbeddingCorpusManifest,
        runtime: SearchRuntimeInfo,
        index_identity: str,
        index_name: str,
        complete_chunk_id_set_hash: str,
        write: bool,
    ) -> tuple[FinalIndexReport, Literal["STORED", "ALREADY_PRESENT"]]:
        path = self._paths.index_report_path.expanduser().resolve()
        existing = load_final_index_report(path) if path.is_file() else None
        if existing is None and not write:
            raise FinalIndexBuildError(
                "final_index_report_write_required",
                "Run the explicit M21 final-index publication before offline verification.",
            )
        report_date = existing.published_on if existing else published_on
        report = FinalIndexReport(
            schema_version="1.0",
            report_id="qwen_final_corpus_index",
            report_version="qwen_final_corpus_index_v1",
            published_on=report_date,
            status="FINAL_INDEX_PUBLISHED",
            corpus_id=owners.corpus.corpus_id,
            corpus_version=owners.corpus.corpus_version,
            corpus_fingerprint=owners.corpus.fingerprint,
            embedding_config_version=owners.final_config.config_version,
            embedding_config_fingerprint=owners.final_config.fingerprint,
            embedding_manifest_version=embedding_manifest.manifest_version,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            index_config_version="elasticsearch-final-corpus-v1",
            index_config_fingerprint=self._index_config.fingerprint,
            index_identity=index_identity,
            index_name=index_name,
            alias_name="alphalens_final_corpus_current",
            engine="elasticsearch",
            engine_version=runtime.version,
            required_plugins=self._index_config.required_plugins,
            company_count=11,
            source_document_count=123,
            indexed_child_count=embedding_manifest.child_count,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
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
            limitations=(
                "The final physical index is isolated from the frozen M9 foundation Alias.",
                "M21 does not claim unified final-test quality or production approval.",
            ),
        )
        validate_final_index_report(
            report,
            corpus=owners.corpus,
            embedding_config=owners.final_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
        )
        payload = canonical_final_index_report_bytes(report)
        if existing is None:
            self._write_immutable(path, payload)
            return report, "STORED"
        if existing != report or path.read_bytes() != payload:
            raise FinalIndexBuildError(
                "final_index_report_conflict",
                "Existing final index Report conflicts with live verified state.",
            )
        return existing, "ALREADY_PRESENT"

    def _build_index_documents(
        self,
        document: _ResolvedFinalDocument,
        *,
        embedding_config: FinalQwenEmbeddingConfig,
    ) -> tuple[IndexDocument, ...]:
        vectors = document.vector_cache.vectors
        if vectors.shape != (len(document.chunk_set.children), 1024):
            raise FinalIndexBuildError(
                "final_index_vector_shape_conflict",
                f"Selected Qwen vectors have the wrong shape for {document.document.document_id}.",
            )
        result: list[IndexDocument] = []
        for index, child in enumerate(document.chunk_set.children):
            vector = np.asarray(vectors[index], dtype=np.float32)
            result.append(
                IndexDocument(
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    document_id=document.document.document_id,
                    company_code=document.document.company_code,
                    document_type=document.document.document_type,
                    published_date=document.document.filing_date.isoformat(),
                    section_path=child.section_path,
                    page_number=child.page_number,
                    content=child.content,
                    contextualized_content=f"{child.context_prefix}\n{child.content}",
                    content_hash=child.content_hash,
                    contextualized_content_hash=child.contextualized_content_hash,
                    source_block_ids=child.source_block_ids,
                    chunk_set_hash=document.document.chunk_set_sha256,
                    embedding_config_fingerprint=embedding_config.fingerprint,
                    index_config_fingerprint=self._index_config.fingerprint,
                    dense_vector=tuple(float(value) for value in vector),
                )
            )
        return tuple(result)

    def _verify_search_runtime(self) -> SearchRuntimeInfo:
        runtime = self._search_backend.runtime_info()
        if (
            runtime.engine != self._index_config.engine
            or runtime.major_version != self._index_config.supported_server_major
        ):
            raise FinalIndexBuildError(
                "final_index_search_runtime_conflict",
                "Elasticsearch runtime conflicts with the final index Config.",
            )
        missing = sorted(
            set(self._index_config.required_plugins) - set(runtime.installed_plugins)
        )
        if missing:
            raise FinalIndexBuildError(
                "final_index_search_plugin_missing",
                f"Required Elasticsearch plugins are missing: {', '.join(missing)}.",
            )
        return runtime

    def _require_index_integrity(
        self,
        inspection: IndexInspection,
        *,
        mapping_meta: dict[str, str | bool | int],
        expected_chunk_ids: tuple[str, ...],
    ) -> None:
        verification = evaluate_index_inspection(
            inspection,
            expected_mapping_meta=mapping_meta,
            expected_chunk_ids=expected_chunk_ids,
            alias_name=self._index_config.alias_name,
        )
        if not verification.structurally_verified:
            raise FinalIndexBuildError(
                "final_index_physical_integrity_conflict",
                "Physical final index Mapping, count, or Child IDs conflict.",
            )

    @staticmethod
    def _write_immutable(path: Path, payload: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("xb") as output:
                output.write(payload)
                output.flush()
        except FileExistsError:
            if path.read_bytes() != payload:
                raise FinalIndexBuildError(
                    "final_index_immutable_report_conflict",
                    f"Immutable final index artifact conflicts at {path}.",
                ) from None
