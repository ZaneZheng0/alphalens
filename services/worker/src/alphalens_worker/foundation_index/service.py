"""Promote the M8 Qwen winner into one verified corpus-wide index."""

import hashlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, cast

import numpy as np
from alphalens_core.chunks import (
    ChunkSet,
    ChunkSetIntegrityError,
    ChunkSetStore,
    ChunkSetStoreError,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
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
from alphalens_core.temporal import (
    CorpusDocument,
    TemporalBatchDocumentResult,
    TemporalCorpusBatchReport,
    TemporalCorpusCatalog,
    TemporalCorpusManifest,
    load_temporal_batch_report,
    validate_temporal_batch_report,
)
from alphalens_eval import (
    EmbeddingSelectionCandidateConfig,
    FoundationEmbeddingCorpusManifest,
    FoundationIndexReport,
    FoundationVectorArtifact,
    QwenFoundationEmbeddingConfig,
    build_foundation_index_identity,
    canonical_foundation_embedding_manifest_bytes,
    canonical_foundation_index_report_bytes,
    expected_foundation_index_mapping_meta,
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
from pydantic import BaseModel, ConfigDict

from alphalens_worker.model_eval.cache import (
    DocumentVectorCache,
    DocumentVectorCacheResult,
)
from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    ModelRuntimeIntegrityError,
    build_candidate_runtime_directory,
    parse_candidate_runtime_manifest_bytes,
    validate_candidate_runtime_manifest_identity,
    verify_runtime_files,
)


class FoundationIndexBuildError(RuntimeError):
    """Raised when the selected-model index cannot be trusted."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class FoundationIndexPaths:
    """All file-owned inputs and compact report outputs."""

    selection_config_path: Path
    selection_report_path: Path
    foundation_embedding_config_path: Path
    corpus_directory: Path
    corpus_file_name: str
    batch_report_path: Path
    runtime_root: Path
    vector_cache_root: Path
    embedding_manifest_path: Path
    index_report_path: Path


class FoundationIndexBuildResult(BaseModel):
    """Machine-readable result for the bounded M9 command."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["FOUNDATION_INDEX_PUBLISHED"]
    physical_index_status: Literal["CREATED", "ALREADY_PRESENT"]
    alias_status: Literal["SWITCHED", "ALREADY_CURRENT"]
    embedding_manifest_status: Literal["STORED", "ALREADY_PRESENT"]
    index_report_status: Literal["STORED", "ALREADY_PRESENT"]
    selected_candidate_id: Literal["qwen3-embedding-0.6b"]
    source_document_count: int
    indexed_child_count: int
    embedding_manifest_fingerprint: str
    index_report_fingerprint: str
    index_identity: str
    index_name: str
    alias_name: str
    engine_version: str
    product_retrieval_available: Literal[False] = False
    production_approved: Literal[False] = False
    retrieval_quality_claimable: Literal[False] = False


@dataclass(frozen=True)
class _ResolvedFoundationDocument:
    corpus_document: CorpusDocument
    batch_document: TemporalBatchDocumentResult
    source_manifest: DocumentManifest
    chunk_set: ChunkSet
    vector_cache: DocumentVectorCacheResult


class FoundationIndexService:
    """Verify selected Qwen vectors, build one corpus index, and publish its alias."""

    def __init__(
        self,
        *,
        paths: FoundationIndexPaths,
        manifest_catalog: DocumentManifestCatalog,
        chunk_set_store: ChunkSetStore,
        index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._paths = paths
        self._manifest_catalog = manifest_catalog
        self._chunk_set_store = chunk_set_store
        self._index_config = index_config
        self._search_backend = search_backend
        if (
            index_config.config_version
            != "elasticsearch-filings-foundation-v1"
            or index_config.alias_name
            != "alphalens_filings_foundation_current"
        ):
            raise FoundationIndexBuildError(
                "index_config_identity_conflict",
                "M9 requires the committed filings foundation index config.",
            )

    def publish(self, *, published_on: date) -> FoundationIndexBuildResult:
        """Publish or re-verify the exact selected-Qwen foundation index."""

        (
            foundation_config,
            corpus,
            batch_report,
            candidate,
            runtime_manifest,
        ) = self._load_owner_identities()
        documents = self._resolve_documents(
            foundation_config=foundation_config,
            corpus=corpus,
            batch_report=batch_report,
            candidate=candidate,
            runtime_manifest=runtime_manifest,
        )
        embedding_manifest, embedding_status = self._materialize_embedding_manifest(
            published_on=published_on,
            foundation_config=foundation_config,
            corpus=corpus,
            batch_report_fingerprint=batch_report.fingerprint,
            documents=documents,
        )
        validate_foundation_embedding_manifest(
            embedding_manifest,
            embedding_config=foundation_config,
            corpus=corpus,
            batch_report=batch_report,
        )

        expected_chunk_ids = tuple(
            child.chunk_id
            for document in documents
            for child in document.chunk_set.children
        )
        if len(expected_chunk_ids) != len(set(expected_chunk_ids)):
            raise FoundationIndexBuildError(
                "duplicate_chunk_id",
                "The frozen corpus contains duplicate Child IDs.",
            )
        complete_chunk_id_set_hash = chunk_id_set_sha256(expected_chunk_ids)
        index_identity = build_foundation_index_identity(
            corpus_fingerprint=corpus.fingerprint,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            embedding_config_fingerprint=foundation_config.fingerprint,
            index_config_fingerprint=self._index_config.fingerprint,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
        )
        index_name = build_physical_index_name(
            self._index_config,
            index_identity,
        )
        mapping_meta = expected_foundation_index_mapping_meta(
            report_selection=foundation_config.selection,
            corpus=foundation_config.corpus,
            embedding_config=foundation_config,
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
            physical_status: Literal["CREATED", "ALREADY_PRESENT"] = (
                "ALREADY_PRESENT"
            )
        else:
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
                raise FoundationIndexBuildError(
                    "created_index_identity_conflict",
                    "New corpus index does not match the expected empty identity.",
                )
            for document in documents:
                self._search_backend.bulk_index(
                    index_name=index_name,
                    documents=self._build_index_documents(
                        document,
                        foundation_config=foundation_config,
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
        if (
            not verification.structurally_verified
            or not verification.alias_target_verified
        ):
            raise FoundationIndexBuildError(
                "index_publication_verification_failed",
                "Published foundation index or alias conflicts with expected identity.",
            )

        report, report_status = self._materialize_index_report(
            published_on=published_on,
            foundation_config=foundation_config,
            embedding_manifest=embedding_manifest,
            runtime=runtime,
            index_identity=index_identity,
            index_name=index_name,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
        )
        return FoundationIndexBuildResult(
            status="FOUNDATION_INDEX_PUBLISHED",
            physical_index_status=physical_status,
            alias_status=(
                "ALREADY_CURRENT" if alias_was_current else "SWITCHED"
            ),
            embedding_manifest_status=embedding_status,
            index_report_status=report_status,
            selected_candidate_id="qwen3-embedding-0.6b",
            source_document_count=embedding_manifest.document_count,
            indexed_child_count=embedding_manifest.child_count,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            index_report_fingerprint=report.fingerprint,
            index_identity=index_identity,
            index_name=index_name,
            alias_name=self._index_config.alias_name,
            engine_version=runtime.version,
        )

    def _load_owner_identities(self) -> tuple[
        QwenFoundationEmbeddingConfig,
        TemporalCorpusManifest,
        TemporalCorpusBatchReport,
        EmbeddingSelectionCandidateConfig,
        CandidateRuntimeManifest,
    ]:
        selection_config = load_embedding_selection_config(
            self._paths.selection_config_path
        )
        selection_report = load_embedding_selection_report(
            self._paths.selection_report_path
        )
        validate_embedding_selection_report_config(
            selection_report,
            selection_config,
        )
        foundation_config = load_foundation_embedding_config(
            self._paths.foundation_embedding_config_path
        )
        validate_foundation_embedding_config(
            foundation_config,
            selection_config=selection_config,
            selection_report=selection_report,
        )
        corpus = TemporalCorpusCatalog(
            self._paths.corpus_directory
        ).load_corpus(self._paths.corpus_file_name)
        batch_report = load_temporal_batch_report(
            self._paths.batch_report_path
        )
        validate_temporal_batch_report(batch_report, corpus=corpus)
        if (
            foundation_config.corpus.corpus_id != corpus.corpus_id
            or foundation_config.corpus.corpus_version != corpus.corpus_version
            or foundation_config.corpus.corpus_fingerprint != corpus.fingerprint
        ):
            raise FoundationIndexBuildError(
                "corpus_identity_conflict",
                "M9 configuration conflicts with the frozen M7 corpus.",
            )

        candidate = next(
            candidate
            for candidate in selection_config.candidates
            if candidate.candidate_id == foundation_config.candidate_id
        )
        runtime_directory = build_candidate_runtime_directory(
            self._paths.runtime_root,
            config=selection_config,
            candidate=candidate,
        )
        runtime_manifest_path = runtime_directory / "runtime-manifest.json"
        if not runtime_manifest_path.is_file():
            raise FoundationIndexBuildError(
                "runtime_manifest_missing",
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
            raise FoundationIndexBuildError(
                "runtime_identity_conflict",
                "Selected Qwen runtime files could not be verified.",
            ) from error
        if runtime_manifest.fingerprint != foundation_config.runtime_fingerprint:
            raise FoundationIndexBuildError(
                "runtime_fingerprint_conflict",
                "Selected Qwen runtime fingerprint conflicts with M9 config.",
            )
        return (
            foundation_config,
            corpus,
            batch_report,
            candidate,
            runtime_manifest,
        )

    def _resolve_documents(
        self,
        *,
        foundation_config: QwenFoundationEmbeddingConfig,
        corpus: TemporalCorpusManifest,
        batch_report: TemporalCorpusBatchReport,
        candidate: EmbeddingSelectionCandidateConfig,
        runtime_manifest: CandidateRuntimeManifest,
    ) -> tuple[_ResolvedFoundationDocument, ...]:
        batch_documents = {
            document.document_id: document
            for document in batch_report.documents
        }
        cache = DocumentVectorCache(self._paths.vector_cache_root)
        resolved: list[_ResolvedFoundationDocument] = []
        for corpus_document in corpus.documents:
            batch_document = batch_documents.get(corpus_document.document_id)
            if batch_document is None:
                raise FoundationIndexBuildError(
                    "batch_document_missing",
                    f"M7 batch report is missing {corpus_document.document_id}.",
                )
            source_manifest = self._manifest_catalog.load_manifest(
                corpus_document.manifest_file_name
            )
            source_document = source_manifest.document
            if (
                source_document.document_id != corpus_document.document_id
                or source_document.company_code != corpus_document.company_code
                or source_document.published_date != batch_document.published_date
                or batch_document.company_code != corpus_document.company_code
                or batch_document.split != corpus_document.split
            ):
                raise FoundationIndexBuildError(
                    "source_manifest_identity_conflict",
                    f"Source Manifest conflicts for {corpus_document.document_id}.",
                )
            if corpus_document.split == "adversarial":
                raise FoundationIndexBuildError(
                    "adversarial_document_unexpected",
                    "M7 foundation corpus cannot contain adversarial documents.",
                )

            chunk_key = build_chunk_set_object_key(
                corpus_document.document_id,
                batch_document.document_ir_hash,
                batch_document.chunk_config_fingerprint,
            )
            try:
                stored = self._chunk_set_store.stat(chunk_key)
                if stored is None:
                    raise FoundationIndexBuildError(
                        "chunk_set_missing",
                        f"ChunkSet is missing for {corpus_document.document_id}.",
                    )
                payload = self._chunk_set_store.read_bytes(chunk_key)
                chunk_set = parse_chunk_set_bytes(payload)
            except (ChunkSetIntegrityError, ChunkSetStoreError) as error:
                raise FoundationIndexBuildError(
                    "chunk_set_integrity_error",
                    f"ChunkSet could not be verified for {corpus_document.document_id}.",
                ) from error
            if (
                hashlib.sha256(payload).hexdigest()
                != batch_document.chunk_set_hash
                or stored.chunk_set_sha256 != batch_document.chunk_set_hash
                or chunk_set.document_id != corpus_document.document_id
                or chunk_set.source_hash != batch_document.source_hash
                or chunk_set.document_ir_hash != batch_document.document_ir_hash
                or chunk_set.chunk_config_fingerprint
                != batch_document.chunk_config_fingerprint
                or len(chunk_set.children) != batch_document.child_count
            ):
                raise FoundationIndexBuildError(
                    "chunk_set_identity_conflict",
                    f"ChunkSet identity conflicts for {corpus_document.document_id}.",
                )
            chunk_ids = tuple(child.chunk_id for child in chunk_set.children)
            try:
                vector_cache = cache.load_existing(
                    candidate=candidate,
                    runtime_manifest=runtime_manifest,
                    document_id=corpus_document.document_id,
                    chunk_set_hash=batch_document.chunk_set_hash,
                    chunk_config_fingerprint=(
                        batch_document.chunk_config_fingerprint
                    ),
                    chunk_ids=chunk_ids,
                )
            except ModelRuntimeIntegrityError as error:
                raise FoundationIndexBuildError(
                    "vector_artifact_integrity_error",
                    f"Selected Qwen vectors could not be verified for "
                    f"{corpus_document.document_id}.",
                ) from error
            if (
                vector_cache.manifest.runtime_fingerprint
                != foundation_config.runtime_fingerprint
                or vector_cache.manifest.vector_count
                != len(chunk_set.children)
            ):
                raise FoundationIndexBuildError(
                    "vector_artifact_identity_conflict",
                    f"Selected Qwen vector identity conflicts for "
                    f"{corpus_document.document_id}.",
                )
            resolved.append(
                _ResolvedFoundationDocument(
                    corpus_document=corpus_document,
                    batch_document=batch_document,
                    source_manifest=source_manifest,
                    chunk_set=chunk_set,
                    vector_cache=vector_cache,
                )
            )
        return tuple(resolved)

    def _materialize_embedding_manifest(
        self,
        *,
        published_on: date,
        foundation_config: QwenFoundationEmbeddingConfig,
        corpus: TemporalCorpusManifest,
        batch_report_fingerprint: str,
        documents: tuple[_ResolvedFoundationDocument, ...],
    ) -> tuple[
        FoundationEmbeddingCorpusManifest,
        Literal["STORED", "ALREADY_PRESENT"],
    ]:
        path = self._paths.embedding_manifest_path.expanduser().resolve()
        existing = (
            load_foundation_embedding_manifest(path)
            if path.is_file()
            else None
        )
        generated_on = existing.generated_on if existing else published_on
        manifest = FoundationEmbeddingCorpusManifest(
            schema_version="1.0",
            manifest_id="qwen_embedding_corpus_foundation",
            manifest_version="qwen_embedding_corpus_foundation_v1",
            generated_on=generated_on,
            selection=foundation_config.selection,
            corpus=foundation_config.corpus,
            batch_report_fingerprint=batch_report_fingerprint,
            embedding_config_version=foundation_config.config_version,
            embedding_config_fingerprint=foundation_config.fingerprint,
            candidate_id=foundation_config.candidate_id,
            runtime_fingerprint=foundation_config.runtime_fingerprint,
            artifacts=tuple(
                FoundationVectorArtifact(
                    ordinal=index,
                    manifest_file_name=(
                        document.corpus_document.manifest_file_name
                    ),
                    document_id=document.corpus_document.document_id,
                    company_code=document.corpus_document.company_code,
                    split=cast(
                        Literal["development", "held_out"],
                        document.corpus_document.split,
                    ),
                    published_date=document.batch_document.published_date,
                    source_hash=document.batch_document.source_hash,
                    document_ir_hash=document.batch_document.document_ir_hash,
                    chunk_set_hash=document.batch_document.chunk_set_hash,
                    chunk_config_fingerprint=(
                        document.batch_document.chunk_config_fingerprint
                    ),
                    cache_manifest_fingerprint=(
                        document.vector_cache.manifest.fingerprint
                    ),
                    vector_file_sha256=(
                        document.vector_cache.manifest.vector_file_sha256
                    ),
                    vector_file_size_bytes=(
                        document.vector_cache.manifest.vector_file_size_bytes
                    ),
                    ordered_chunk_ids_sha256=(
                        document.vector_cache.manifest.chunk_ids_sha256
                    ),
                    vector_count=document.vector_cache.manifest.vector_count,
                    dimensions=1024,
                    maximum_token_count=(
                        document.vector_cache.manifest.maximum_token_count
                    ),
                    truncated_input_count=0,
                    normalized_vectors=True,
                )
                for index, document in enumerate(documents)
            ),
            company_count=corpus.company_count,
            document_count=len(documents),
            child_count=sum(
                len(document.chunk_set.children) for document in documents
            ),
            all_vector_artifacts_verified=True,
            selected_for_indexing=True,
            production_approved=False,
            retrieval_quality_claimable=False,
            product_retrieval_available=False,
            limitations=(
                "The vector artifacts use the selected dynamic-QInt8 ONNX CPU "
                "runtime from M8 and are not a production approval.",
                "This manifest enables index construction only; product retrieval, "
                "hybrid fusion, reranking, and answer generation remain unavailable.",
            ),
        )
        payload = canonical_foundation_embedding_manifest_bytes(manifest)
        if existing is not None:
            if existing != manifest or path.read_bytes() != payload:
                raise FoundationIndexBuildError(
                    "embedding_manifest_conflict",
                    "Existing foundation embedding Manifest conflicts with verified vectors.",
                )
            return existing, "ALREADY_PRESENT"
        self._write_immutable(path, payload)
        return manifest, "STORED"

    def _materialize_index_report(
        self,
        *,
        published_on: date,
        foundation_config: QwenFoundationEmbeddingConfig,
        embedding_manifest: FoundationEmbeddingCorpusManifest,
        runtime: SearchRuntimeInfo,
        index_identity: str,
        index_name: str,
        complete_chunk_id_set_hash: str,
    ) -> tuple[FoundationIndexReport, Literal["STORED", "ALREADY_PRESENT"]]:
        path = self._paths.index_report_path.expanduser().resolve()
        existing = load_foundation_index_report(path) if path.is_file() else None
        report = FoundationIndexReport(
            schema_version="1.0",
            report_id="qwen_corpus_index_foundation",
            report_version="qwen_corpus_index_foundation_v1",
            published_on=existing.published_on if existing else published_on,
            status="FOUNDATION_INDEX_PUBLISHED",
            selection=foundation_config.selection,
            corpus=foundation_config.corpus,
            embedding_config_version=foundation_config.config_version,
            embedding_config_fingerprint=foundation_config.fingerprint,
            embedding_manifest_version=embedding_manifest.manifest_version,
            embedding_manifest_fingerprint=embedding_manifest.fingerprint,
            index_config_version="elasticsearch-filings-foundation-v1",
            index_config_fingerprint=self._index_config.fingerprint,
            index_identity=index_identity,
            index_name=index_name,
            alias_name="alphalens_filings_foundation_current",
            engine="elasticsearch",
            engine_version=runtime.version,
            required_plugins=self._index_config.required_plugins,
            company_count=embedding_manifest.company_count,
            source_document_count=embedding_manifest.document_count,
            indexed_child_count=embedding_manifest.child_count,
            complete_chunk_id_set_hash=complete_chunk_id_set_hash,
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
            limitations=(
                "The selected Qwen vectors are indexed, but no product query API "
                "or Hybrid Retrieval path is enabled in M9.",
                "M8 held-out results are one company-level selection observation "
                "and are not an unbiased final test or production SLA.",
            ),
        )
        validate_foundation_index_report(
            report,
            embedding_config=foundation_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
        )
        payload = canonical_foundation_index_report_bytes(report)
        if existing is not None:
            if existing != report or path.read_bytes() != payload:
                raise FoundationIndexBuildError(
                    "index_report_conflict",
                    "Existing foundation index report conflicts with live publication.",
                )
            return existing, "ALREADY_PRESENT"
        self._write_immutable(path, payload)
        return report, "STORED"

    def _build_index_documents(
        self,
        document: _ResolvedFoundationDocument,
        *,
        foundation_config: QwenFoundationEmbeddingConfig,
    ) -> tuple[IndexDocument, ...]:
        source = document.source_manifest.document
        vectors = document.vector_cache.vectors
        if vectors.shape != (len(document.chunk_set.children), 1024):
            raise FoundationIndexBuildError(
                "vector_shape_conflict",
                f"Selected Qwen vectors have the wrong shape for {source.document_id}.",
            )
        result: list[IndexDocument] = []
        for index, child in enumerate(document.chunk_set.children):
            vector = np.asarray(vectors[index], dtype=np.float32)
            result.append(
                IndexDocument(
                    chunk_id=child.chunk_id,
                    parent_chunk_id=child.parent_chunk_id,
                    document_id=source.document_id,
                    company_code=source.company_code,
                    document_type=source.document_type,
                    published_date=source.published_date.isoformat(),
                    section_path=child.section_path,
                    page_number=child.page_number,
                    content=child.content,
                    contextualized_content=(
                        f"{child.context_prefix}\n{child.content}"
                    ),
                    content_hash=child.content_hash,
                    contextualized_content_hash=(
                        child.contextualized_content_hash
                    ),
                    source_block_ids=child.source_block_ids,
                    chunk_set_hash=document.batch_document.chunk_set_hash,
                    embedding_config_fingerprint=foundation_config.fingerprint,
                    index_config_fingerprint=self._index_config.fingerprint,
                    dense_vector=tuple(float(value) for value in vector),
                )
            )
        return tuple(result)

    def _verify_search_runtime(self) -> SearchRuntimeInfo:
        runtime = self._search_backend.runtime_info()
        if (
            runtime.engine != self._index_config.engine
            or runtime.major_version
            != self._index_config.supported_server_major
        ):
            raise FoundationIndexBuildError(
                "search_runtime_conflict",
                "Elasticsearch runtime does not match the committed index config.",
            )
        missing = sorted(
            set(self._index_config.required_plugins)
            - set(runtime.installed_plugins)
        )
        if missing:
            raise FoundationIndexBuildError(
                "search_plugin_missing",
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
            raise FoundationIndexBuildError(
                "physical_index_integrity_conflict",
                "Physical foundation index mapping, count, or Child IDs conflict.",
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
                raise FoundationIndexBuildError(
                    "immutable_report_conflict",
                    f"Immutable report already exists with different bytes: {path}.",
                ) from None
