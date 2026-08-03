"""Load and cache the immutable M7 Parent/Child corpus for online retrieval."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Protocol

from alphalens_core.chunks import (
    ChildChunk,
    ChunkSetStore,
    ParentChunk,
    build_chunk_set_object_key,
    parse_chunk_set_bytes,
)
from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.retrieval import (
    ControlledRetrievalConfig,
    RetrievalDocumentMetadata,
)
from alphalens_core.temporal import (
    TemporalCorpusBatchReport,
    TemporalCorpusManifest,
    TemporalDocumentDescriptor,
    TemporalRelationEvidenceLocator,
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
)


class OnlineCorpusError(RuntimeError):
    """Raised when M7 corpus artifacts cannot be used by M12."""


@dataclass(frozen=True)
class OnlineCorpusSnapshot:
    corpus: TemporalCorpusManifest
    batch_report: TemporalCorpusBatchReport
    documents: Mapping[str, RetrievalDocumentMetadata]
    children: Mapping[str, ChildChunk]
    parents: Mapping[str, ParentChunk]
    chunk_set_hashes: Mapping[str, str]
    temporal_documents: Mapping[str, TemporalDocumentDescriptor]
    relation_evidence: Mapping[str, TemporalRelationEvidenceLocator]

    def eligible_document_ids(
        self,
        *,
        company_code: str,
        document_types: tuple[str, ...],
        published_from: date | None,
        published_to: date | None,
        latest_only: bool,
    ) -> tuple[str, ...]:
        documents = [
            document
            for document in self.documents.values()
            if document.company_code == company_code
            and (
                not document_types
                or document.document_type in document_types
            )
            and (
                published_from is None
                or document.published_date >= published_from
            )
            and (
                published_to is None
                or document.published_date <= published_to
            )
        ]
        documents.sort(
            key=lambda item: (
                item.published_date,
                item.document_id,
            )
        )
        if latest_only and documents:
            return (documents[-1].document_id,)
        return tuple(item.document_id for item in documents)


class OnlineCorpusProvider(Protocol):
    def load(self) -> OnlineCorpusSnapshot: ...


class ArtifactOnlineCorpusProvider:
    """Cross-validate Manifests, Batch Report, and all stored ChunkSets once."""

    def __init__(
        self,
        *,
        config: ControlledRetrievalConfig,
        corpus_path: Path,
        batch_report_path: Path,
        manifest_catalog: DocumentManifestCatalog,
        chunk_set_store: ChunkSetStore,
    ) -> None:
        self._config = config
        self._corpus_path = corpus_path
        self._batch_report_path = batch_report_path
        self._manifest_catalog = manifest_catalog
        self._chunk_set_store = chunk_set_store
        self._snapshot: OnlineCorpusSnapshot | None = None
        self._lock = Lock()

    def load(self) -> OnlineCorpusSnapshot:
        snapshot = self._snapshot
        if snapshot is None:
            with self._lock:
                snapshot = self._snapshot
                if snapshot is None:
                    snapshot = self._load()
                    self._snapshot = snapshot
        return snapshot

    def _load(self) -> OnlineCorpusSnapshot:
        try:
            corpus = load_temporal_corpus(self._corpus_path)
            batch = load_temporal_batch_report(self._batch_report_path)
            validate_temporal_batch_report(batch, corpus=corpus)
        except Exception as error:
            raise OnlineCorpusError(
                "The M7 Corpus or Batch Report could not be verified."
            ) from error
        upstream = self._config.upstream
        if (
            corpus.corpus_id != upstream.corpus_id
            or corpus.corpus_version != upstream.corpus_version
            or corpus.fingerprint != upstream.corpus_fingerprint
            or batch.report_version != upstream.batch_report_version
            or batch.fingerprint != upstream.batch_report_fingerprint
        ):
            raise OnlineCorpusError(
                "The M7 Corpus identity drifted from the M12 Config."
            )

        batch_by_id = {
            document.document_id: document for document in batch.documents
        }
        documents: dict[str, RetrievalDocumentMetadata] = {}
        children: dict[str, ChildChunk] = {}
        child_document_ids: dict[str, str] = {}
        parents: dict[str, ParentChunk] = {}
        chunk_set_hashes: dict[str, str] = {}
        for corpus_document in corpus.documents:
            batch_document = batch_by_id.get(corpus_document.document_id)
            if batch_document is None:
                raise OnlineCorpusError(
                    f"Batch Report lacks {corpus_document.document_id!r}."
                )
            try:
                manifest = self._manifest_catalog.load_manifest(
                    corpus_document.manifest_file_name
                )
                object_key = build_chunk_set_object_key(
                    corpus_document.document_id,
                    batch_document.document_ir_hash,
                    batch_document.chunk_config_fingerprint,
                )
                payload = self._chunk_set_store.read_bytes(object_key)
                chunk_set = parse_chunk_set_bytes(payload)
            except Exception as error:
                raise OnlineCorpusError(
                    "A required Manifest or ChunkSet is unavailable for "
                    f"{corpus_document.document_id!r}."
                ) from error
            payload_hash = hashlib.sha256(payload).hexdigest()
            source = manifest.document
            if (
                source.document_id != corpus_document.document_id
                or source.company_code != corpus_document.company_code
                or source.published_date != batch_document.published_date
                or source.source.expected_sha256
                != batch_document.source_hash
                or payload_hash != batch_document.chunk_set_hash
                or chunk_set.document_id != corpus_document.document_id
                or chunk_set.source_hash != batch_document.source_hash
                or chunk_set.document_ir_hash
                != batch_document.document_ir_hash
                or chunk_set.chunk_config_fingerprint
                != batch_document.chunk_config_fingerprint
                or len(chunk_set.parents) != batch_document.parent_count
                or len(chunk_set.children) != batch_document.child_count
            ):
                raise OnlineCorpusError(
                    "Manifest, Batch Report, and ChunkSet identities conflict "
                    f"for {corpus_document.document_id!r}."
                )
            documents[source.document_id] = RetrievalDocumentMetadata(
                document_id=source.document_id,
                company_code=source.company_code,
                company_name=source.company_name,
                title=source.title,
                document_type=source.document_type,
                report_period=source.report_period,
                published_date=source.published_date,
                source_hash=source.source.expected_sha256,
            )
            chunk_set_hashes[source.document_id] = payload_hash
            for parent in chunk_set.parents:
                if parent.parent_chunk_id in parents:
                    raise OnlineCorpusError(
                        f"Duplicate Parent ID {parent.parent_chunk_id!r}."
                    )
                parents[parent.parent_chunk_id] = parent
            for child in chunk_set.children:
                if child.chunk_id in children:
                    raise OnlineCorpusError(
                        f"Duplicate Child ID {child.chunk_id!r}."
                    )
                children[child.chunk_id] = child
                child_document_ids[child.chunk_id] = source.document_id

        if set(documents) != {
            document.document_id for document in corpus.documents
        }:
            raise OnlineCorpusError(
                "Loaded online corpus does not contain every M7 document."
            )
        temporal_documents = {
            document.document_id: TemporalDocumentDescriptor(
                document_id=document.document_id,
                company_code=document.company_code,
                document_type=document.document_type,
                report_period=document.report_period,
                published_date=document.published_date,
            )
            for document in documents.values()
        }
        relation_evidence = _build_relation_evidence(
            corpus,
            children=children,
            child_document_ids=child_document_ids,
        )
        return OnlineCorpusSnapshot(
            corpus=corpus,
            batch_report=batch,
            documents=documents,
            children=children,
            parents=parents,
            chunk_set_hashes=chunk_set_hashes,
            temporal_documents=temporal_documents,
            relation_evidence=relation_evidence,
        )


def _build_relation_evidence(
    corpus: TemporalCorpusManifest,
    *,
    children: Mapping[str, ChildChunk],
    child_document_ids: Mapping[str, str],
) -> Mapping[str, TemporalRelationEvidenceLocator]:
    locators: dict[str, TemporalRelationEvidenceLocator] = {}
    for relation in corpus.relations:
        matches = tuple(
            child
            for child in children.values()
            if child_document_ids.get(child.chunk_id)
            == relation.source_document_id
            and relation.evidence_block_id in child.source_block_ids
        )
        if not matches:
            raise OnlineCorpusError(
                "A relation Evidence Block is not covered by an immutable "
                f"Child: {relation.evidence_block_id!r}."
            )
        pages = {
            span.page_number
            for child in matches
            for span in child.source_spans
            if span.block_id == relation.evidence_block_id
        }
        if len(pages) != 1:
            raise OnlineCorpusError(
                "A relation Evidence Block does not resolve to one source page: "
                f"{relation.evidence_block_id!r}."
            )
        ordered = tuple(
            child.chunk_id
            for child in sorted(
                matches,
                key=lambda item: (
                    item.page_number,
                    item.ordinal,
                    item.chunk_id,
                ),
            )
        )
        locators[relation.evidence_block_id] = (
            TemporalRelationEvidenceLocator(
                block_id=relation.evidence_block_id,
                page_number=next(iter(pages)),
                chunk_ids=ordered,
            )
        )
    return locators
