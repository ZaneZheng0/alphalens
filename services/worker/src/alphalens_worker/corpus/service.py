"""Run one deterministic acquisition → parse → chunk temporal corpus batch."""

import hashlib

from alphalens_core.chunks import ChunkConfig
from alphalens_core.documents import (
    DocumentIRStore,
    DocumentManifest,
    DocumentManifestCatalog,
    PdfParserConfig,
    parse_document_ir_bytes,
)
from alphalens_core.temporal import (
    TemporalBatchDocumentResult,
    TemporalCorpusBatchReport,
    TemporalCorpusManifest,
    validate_temporal_corpus_manifests,
)

from alphalens_worker.chunking.service import DocumentChunkingService
from alphalens_worker.ingestion.service import DocumentIngestionService
from alphalens_worker.parsing.service import DocumentParsingService


class TemporalCorpusBatchError(RuntimeError):
    """Attribute a bounded corpus failure to one document and stage."""

    def __init__(
        self,
        *,
        code: str,
        stage: str,
        message: str,
        document_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.stage = stage
        self.document_id = document_id
        self.message = message


class TemporalCorpusBatchService:
    """Execute all source-owned stages in canonical corpus order."""

    def __init__(
        self,
        *,
        manifest_catalog: DocumentManifestCatalog,
        document_ir_store: DocumentIRStore,
        ingestion_service: DocumentIngestionService,
        parsing_service: DocumentParsingService,
        chunking_service: DocumentChunkingService,
        parser_config: PdfParserConfig,
        chunk_config: ChunkConfig,
    ) -> None:
        self._manifest_catalog = manifest_catalog
        self._document_ir_store = document_ir_store
        self._ingestion_service = ingestion_service
        self._parsing_service = parsing_service
        self._chunking_service = chunking_service
        self._parser_config = parser_config
        self._chunk_config = chunk_config

    def run(
        self,
        corpus: TemporalCorpusManifest,
    ) -> TemporalCorpusBatchReport:
        """Run all documents once and return a canonical verified snapshot."""

        if self._chunk_config.config_version != corpus.chunk_config_version:
            raise TemporalCorpusBatchError(
                code="chunk_config_version_conflict",
                stage="preflight",
                message=(
                    "Configured temporal ChunkConfig does not match the "
                    "frozen corpus."
                ),
            )

        manifests = self._preflight_manifests(corpus)
        relation_evidence_by_document: dict[str, tuple[str, ...]] = {
            document.document_id: tuple(
                relation.evidence_block_id
                for relation in corpus.relations
                if relation.source_document_id == document.document_id
            )
            for document in corpus.documents
        }
        results: list[TemporalBatchDocumentResult] = []
        verified_evidence_block_ids: set[str] = set()

        for corpus_document in corpus.documents:
            document_id = corpus_document.document_id
            manifest = manifests[document_id]
            try:
                ingestion = self._ingestion_service.acquire(
                    corpus_document.manifest_file_name
                )
            except Exception as error:
                raise TemporalCorpusBatchError(
                    code="source_acquisition_failed",
                    stage="acquire",
                    document_id=document_id,
                    message=str(error),
                ) from error

            try:
                parsing = self._parsing_service.parse(
                    corpus_document.manifest_file_name
                )
            except Exception as error:
                raise TemporalCorpusBatchError(
                    code="document_parse_failed",
                    stage="parse",
                    document_id=document_id,
                    message=str(error),
                ) from error

            try:
                chunking = self._chunking_service.chunk(
                    corpus_document.manifest_file_name
                )
            except Exception as error:
                raise TemporalCorpusBatchError(
                    code="document_chunk_failed",
                    stage="chunk",
                    document_id=document_id,
                    message=str(error),
                ) from error

            expected_evidence = relation_evidence_by_document[document_id]
            try:
                document_ir_payload = self._document_ir_store.read_bytes(
                    parsing.object_key
                )
                document_ir = parse_document_ir_bytes(document_ir_payload)
            except Exception as error:
                raise TemporalCorpusBatchError(
                    code="document_ir_verification_failed",
                    stage="evidence",
                    document_id=document_id,
                    message=str(error),
                ) from error
            document_ir_hash = hashlib.sha256(
                document_ir_payload
            ).hexdigest()
            if (
                document_ir.document_id != document_id
                or document_ir.source_hash
                != manifest.document.source.expected_sha256
                or document_ir.parser_fingerprint
                != self._parser_config.fingerprint
                or document_ir_hash
                != _strip_sha256_prefix(parsing.document_ir_hash)
            ):
                raise TemporalCorpusBatchError(
                    code="document_ir_identity_conflict",
                    stage="evidence",
                    document_id=document_id,
                    message=(
                        "Canonical DocumentIR conflicts with the batch "
                        "source or Parser identity."
                    ),
                )
            available_text_blocks = {
                block.block_id
                for page in document_ir.pages
                for block in page.blocks
                if block.block_type == "text" and block.text
            }
            missing_evidence = set(expected_evidence).difference(
                available_text_blocks
            )
            if missing_evidence:
                missing = ", ".join(sorted(missing_evidence))
                raise TemporalCorpusBatchError(
                    code="relation_evidence_block_missing",
                    stage="evidence",
                    document_id=document_id,
                    message=f"Relation Evidence Blocks are missing: {missing}.",
                )
            verified_evidence_block_ids.update(expected_evidence)

            results.append(
                TemporalBatchDocumentResult(
                    manifest_file_name=corpus_document.manifest_file_name,
                    document_id=document_id,
                    company_code=corpus_document.company_code,
                    split=corpus_document.split,
                    published_date=manifest.document.published_date,
                    source_artifact_status=ingestion.status,
                    parse_artifact_status=parsing.artifact_status,
                    parse_status=parsing.parse_status,
                    chunk_artifact_status=chunking.artifact_status,
                    source_hash=_strip_sha256_prefix(ingestion.source_hash),
                    source_size_bytes=ingestion.size_bytes,
                    document_ir_hash=document_ir_hash,
                    parser_fingerprint=parsing.parser_fingerprint,
                    page_count=parsing.page_count,
                    text_block_count=parsing.text_block_count,
                    parse_quality=parsing.parse_quality,
                    chunk_set_hash=_strip_sha256_prefix(
                        chunking.chunk_set_hash
                    ),
                    chunk_config_fingerprint=(
                        chunking.chunk_config_fingerprint
                    ),
                    parent_count=chunking.parent_count,
                    child_count=chunking.child_count,
                    represented_source_character_ratio=(
                        chunking.represented_source_character_ratio
                    ),
                    relation_evidence_block_ids=expected_evidence,
                )
            )

        validate_temporal_corpus_manifests(
            corpus,
            catalog=self._manifest_catalog,
            relation_evidence_block_ids=verified_evidence_block_ids,
        )
        return TemporalCorpusBatchReport(
            schema_version="1.0",
            report_id="temporal_repurchase_foundation_batch",
            report_version="temporal_repurchase_foundation_batch_v1",
            corpus_id=corpus.corpus_id,
            corpus_version=corpus.corpus_version,
            corpus_fingerprint=corpus.fingerprint,
            verified_on=corpus.frozen_on,
            parser_config_version=self._parser_config.config_version,
            parser_fingerprint=self._parser_config.fingerprint,
            chunk_config_version=corpus.chunk_config_version,
            chunk_config_fingerprint=self._chunk_config.fingerprint,
            documents=tuple(results),
            document_count=len(results),
            source_artifacts_verified=True,
            document_ir_artifacts_verified=True,
            chunk_set_artifacts_verified=True,
            relation_evidence_blocks_verified=True,
            model_selection_status="MODEL_SELECTION_NOT_RUN",
            adversarial_split_status="ADVERSARIAL_SPLIT_DEFERRED",
            limitations=corpus.limitations,
        )

    def _preflight_manifests(
        self,
        corpus: TemporalCorpusManifest,
    ) -> dict[str, DocumentManifest]:
        manifests: dict[str, DocumentManifest] = {}
        for corpus_document in corpus.documents:
            try:
                manifest = self._manifest_catalog.load_manifest(
                    corpus_document.manifest_file_name
                )
            except Exception as error:
                raise TemporalCorpusBatchError(
                    code="source_manifest_unavailable",
                    stage="preflight",
                    document_id=corpus_document.document_id,
                    message=str(error),
                ) from error
            if (
                manifest.document.document_id != corpus_document.document_id
                or manifest.document.company_code
                != corpus_document.company_code
            ):
                raise TemporalCorpusBatchError(
                    code="source_manifest_identity_conflict",
                    stage="preflight",
                    document_id=corpus_document.document_id,
                    message=(
                        "Corpus document identity conflicts with its source "
                        "Manifest."
                    ),
                )
            manifests[corpus_document.document_id] = manifest

        expected_order = tuple(
            document.document_id
            for document in sorted(
                corpus.documents,
                key=lambda document: (
                    document.company_code,
                    manifests[document.document_id].document.published_date,
                    document.document_id,
                ),
            )
        )
        if tuple(document.document_id for document in corpus.documents) != (
            expected_order
        ):
            raise TemporalCorpusBatchError(
                code="non_canonical_document_order",
                stage="preflight",
                message=(
                    "Temporal corpus documents are not in canonical "
                    "company/date order."
                ),
            )
        return manifests


def _strip_sha256_prefix(value: str) -> str:
    prefix = "sha256:"
    if not value.startswith(prefix) or len(value) != len(prefix) + 64:
        raise ValueError("Artifact hash must use the sha256:<digest> format.")
    return value.removeprefix(prefix)
