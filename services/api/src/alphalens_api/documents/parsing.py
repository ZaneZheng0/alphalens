"""Read compact parse state from canonical DocumentIR artifacts."""

from alphalens_core.documents import (
    DocumentIRIntegrityError,
    DocumentIRStore,
    DocumentIRStoreError,
    PdfParserConfig,
    build_document_ir_object_key,
    parse_document_ir_bytes,
)

from alphalens_api.documents.schemas import (
    DocumentParseDetail,
    ParserIdentityDetail,
)
from alphalens_api.documents.service import DocumentService


class DocumentParseIntegrityError(RuntimeError):
    """Raised when a stored artifact conflicts with source or parser identity."""


class DocumentParseService:
    """Project immutable DocumentIR into a compact public API contract."""

    def __init__(
        self,
        *,
        document_service: DocumentService,
        document_ir_store: DocumentIRStore,
        parser_config: PdfParserConfig,
    ) -> None:
        self._document_service = document_service
        self._document_ir_store = document_ir_store
        self._parser_config = parser_config

    def get_document_parse(self, document_id: str) -> DocumentParseDetail:
        """Return expected parser identity and matching artifact state."""

        document = self._document_service.get_document(document_id)
        manifest = self._document_service.get_manifest(document_id)
        source_sha256 = manifest.document.source.expected_sha256
        parser = ParserIdentityDetail(
            name=self._parser_config.parser_name,
            version=self._parser_config.parser_version,
            config_version=self._parser_config.config_version,
            fingerprint=self._parser_config.fingerprint,
        )
        if not document.content_available:
            return DocumentParseDetail(
                document_id=document_id,
                source_hash=f"sha256:{source_sha256}",
                source_available=False,
                artifact_available=False,
                status="NOT_STARTED",
                parser=parser,
                coordinate_system=self._parser_config.coordinate_system,
                semantic_accuracy_evaluated=False,
            )

        object_key = build_document_ir_object_key(
            document_id,
            source_sha256,
            self._parser_config.fingerprint,
        )
        try:
            stored = self._document_ir_store.stat(object_key)
        except DocumentIRStoreError as error:
            raise DocumentParseIntegrityError(
                "DocumentIR metadata could not be verified."
            ) from error
        if stored is None:
            return DocumentParseDetail(
                document_id=document_id,
                source_hash=f"sha256:{source_sha256}",
                source_available=True,
                artifact_available=False,
                status="NOT_STARTED",
                parser=parser,
                coordinate_system=self._parser_config.coordinate_system,
                semantic_accuracy_evaluated=False,
            )

        try:
            document_ir = parse_document_ir_bytes(
                self._document_ir_store.read_bytes(object_key)
            )
        except (DocumentIRIntegrityError, DocumentIRStoreError) as error:
            raise DocumentParseIntegrityError(
                "DocumentIR bytes could not be verified."
            ) from error
        if (
            document_ir.document_id != document_id
            or document_ir.source_hash != source_sha256
            or document_ir.parser_name != self._parser_config.parser_name
            or document_ir.parser_version != self._parser_config.parser_version
            or document_ir.parser_config_version
            != self._parser_config.config_version
            or document_ir.parser_fingerprint != self._parser_config.fingerprint
            or document_ir.coordinate_system
            != self._parser_config.coordinate_system
            or document_ir.quality_weights
            != self._parser_config.quality_weights
        ):
            raise DocumentParseIntegrityError(
                "Stored DocumentIR conflicts with source or parser identity."
            )

        metrics = document_ir.quality_metrics
        return DocumentParseDetail(
            document_id=document_id,
            source_hash=f"sha256:{source_sha256}",
            source_available=True,
            artifact_available=True,
            status=document_ir.parse_status,
            parser=parser,
            coordinate_system=self._parser_config.coordinate_system,
            document_ir_hash=f"sha256:{stored.document_ir_sha256}",
            page_count=document_ir.preflight.page_count,
            text_block_count=metrics.text_block_count,
            image_block_count=metrics.image_block_count,
            low_text_page_count=metrics.low_text_page_count,
            failed_page_count=metrics.failed_page_count,
            invalid_bbox_count=metrics.invalid_bbox_count,
            parse_quality=document_ir.parse_quality,
            semantic_accuracy_evaluated=False,
        )
