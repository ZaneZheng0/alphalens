"""Versioned temporal corpus, event, and document-relation contracts."""

from alphalens_core.temporal.catalog import TemporalCorpusCatalog
from alphalens_core.temporal.models import (
    CorporateEvent,
    CorpusDocument,
    DocumentRelation,
    TemporalBatchDocumentResult,
    TemporalCorpusBatchReport,
    TemporalCorpusError,
    TemporalCorpusIntegrityError,
    TemporalCorpusManifest,
    TemporalCorpusValidation,
    canonical_temporal_batch_report_bytes,
    canonical_temporal_corpus_bytes,
    load_temporal_batch_report,
    load_temporal_corpus,
    parse_temporal_batch_report_bytes,
    parse_temporal_corpus_bytes,
    validate_temporal_batch_report,
    validate_temporal_corpus_manifests,
)

__all__ = [
    "CorporateEvent",
    "CorpusDocument",
    "DocumentRelation",
    "TemporalBatchDocumentResult",
    "TemporalCorpusBatchReport",
    "TemporalCorpusCatalog",
    "TemporalCorpusError",
    "TemporalCorpusIntegrityError",
    "TemporalCorpusManifest",
    "TemporalCorpusValidation",
    "canonical_temporal_batch_report_bytes",
    "canonical_temporal_corpus_bytes",
    "load_temporal_batch_report",
    "load_temporal_corpus",
    "parse_temporal_batch_report_bytes",
    "parse_temporal_corpus_bytes",
    "validate_temporal_batch_report",
    "validate_temporal_corpus_manifests",
]
