"""Validate and project committed temporal corpus foundation artifacts."""

from collections import Counter
from pathlib import Path
from typing import Literal, cast

from alphalens_core.documents import DocumentManifest, DocumentManifestCatalog
from alphalens_core.temporal import (
    TemporalBatchDocumentResult,
    TemporalCorpusError,
    TemporalCorpusIntegrityError,
    load_temporal_batch_report,
    load_temporal_corpus,
    validate_temporal_batch_report,
    validate_temporal_corpus_manifests,
)
from alphalens_eval import (
    GoldDatasetError,
    GoldDatasetIntegrityError,
    load_gold_dataset,
    validate_dataset_temporal_corpus,
)

from alphalens_api.corpora.schemas import (
    TemporalCapabilityBoundaryDetail,
    TemporalCompanyTimelineDetail,
    TemporalCorpusFoundationDetail,
    TemporalCorpusIdentityDetail,
    TemporalDatasetDetail,
    TemporalDocumentTimelineDetail,
    TemporalEventTimelineDetail,
    TemporalLabelCountDetail,
    TemporalPipelineDetail,
    TemporalRelationTimelineDetail,
)


class TemporalCorpusFoundationIntegrityError(RuntimeError):
    """Raised when corpus, batch, Dataset, or Manifest identities drift."""


class TemporalCorpusFoundationService:
    """Expose M7 only after all committed identities cross-validate."""

    def __init__(
        self,
        *,
        corpus_path: Path,
        batch_report_path: Path,
        dataset_path: Path,
        manifest_catalog: DocumentManifestCatalog,
    ) -> None:
        self._corpus_path = corpus_path
        self._batch_report_path = batch_report_path
        self._dataset_path = dataset_path
        self._manifest_catalog = manifest_catalog

    def get_foundation(self) -> TemporalCorpusFoundationDetail:
        """Return the compact verified M7 audit projection."""

        try:
            corpus = load_temporal_corpus(self._corpus_path)
            report = load_temporal_batch_report(self._batch_report_path)
            dataset = load_gold_dataset(self._dataset_path)
            validate_temporal_batch_report(report, corpus=corpus)
            temporal_dataset_validation = validate_dataset_temporal_corpus(
                dataset,
                corpus=corpus,
            )
            validate_temporal_corpus_manifests(
                corpus,
                catalog=self._manifest_catalog,
                relation_evidence_block_ids={
                    block_id
                    for document in report.documents
                    for block_id in document.relation_evidence_block_ids
                },
            )
        except (
            GoldDatasetError,
            GoldDatasetIntegrityError,
            TemporalCorpusError,
            TemporalCorpusIntegrityError,
        ) as error:
            raise TemporalCorpusFoundationIntegrityError(
                "Temporal corpus foundation artifacts cannot be verified."
            ) from error

        report_by_document = {
            document.document_id: document for document in report.documents
        }
        dataset_source_by_document = {
            source.document_id: source
            for source in dataset.source_documents
        }
        for document_id, batch_document in report_by_document.items():
            source = dataset_source_by_document[document_id]
            if (
                source.company_code != batch_document.company_code
                or source.source_hash != batch_document.source_hash
                or source.document_ir_hash
                != batch_document.document_ir_hash
                or source.parser_fingerprint
                != batch_document.parser_fingerprint
                or source.chunk_set_hash != batch_document.chunk_set_hash
                or source.chunk_config_fingerprint
                != batch_document.chunk_config_fingerprint
            ):
                raise TemporalCorpusFoundationIntegrityError(
                    f"Temporal Dataset source conflicts for {document_id!r}."
                )

        manifests = {
            document.document_id: self._manifest_catalog.load_manifest(
                document.manifest_file_name
            )
            for document in corpus.documents
        }
        for document_id, manifest in manifests.items():
            batch_document = report_by_document[document_id]
            source = manifest.document.source
            if (
                batch_document.published_date
                != manifest.document.published_date
                or batch_document.source_hash != source.expected_sha256
                or batch_document.source_size_bytes
                != source.expected_size_bytes
            ):
                raise TemporalCorpusFoundationIntegrityError(
                    f"Temporal batch source conflicts for {document_id!r}."
                )
        timelines: list[TemporalCompanyTimelineDetail] = []
        for company_code in sorted(
            {document.company_code for document in corpus.documents}
        ):
            company_documents = tuple(
                document
                for document in corpus.documents
                if document.company_code == company_code
            )
            first_manifest = manifests[company_documents[0].document_id]
            split = cast(
                Literal["development", "held_out"],
                company_documents[0].split,
            )
            events = tuple(
                event
                for event in corpus.events
                if event.company_code == company_code
            )
            event_ids = {event.event_id for event in events}
            relations = tuple(
                relation
                for relation in corpus.relations
                if relation.event_id in event_ids
            )
            timelines.append(
                TemporalCompanyTimelineDetail(
                    company_code=company_code,
                    company_name=first_manifest.document.company_name,
                    split=split,
                    documents=tuple(
                        _document_detail(
                            document_id=document.document_id,
                            manifest=manifests[document.document_id],
                            batch_document=report_by_document[
                                document.document_id
                            ],
                            split=split,
                        )
                        for document in company_documents
                    ),
                    events=tuple(
                        TemporalEventTimelineDetail(
                            event_id=event.event_id,
                            event_type=event.event_type,
                            event_date=event.event_date,
                            status=event.status,
                            title=event.title,
                            document_ids=event.document_ids,
                        )
                        for event in events
                    ),
                    relations=tuple(
                        TemporalRelationTimelineDetail(
                            relation_id=relation.relation_id,
                            event_id=relation.event_id,
                            relation_type="PROGRESSES",
                            source_document_id=(
                                relation.source_document_id
                            ),
                            target_document_id=(
                                relation.target_document_id
                            ),
                            effective_at=relation.effective_at,
                            evidence_block_id=relation.evidence_block_id,
                            rationale=relation.rationale,
                        )
                        for relation in relations
                    ),
                )
            )

        language_counts = Counter(case.language for case in dataset.cases)
        return TemporalCorpusFoundationDetail(
            status="TEMPORAL_CORPUS_READY",
            corpus=TemporalCorpusIdentityDetail(
                corpus_id=corpus.corpus_id,
                corpus_version=corpus.corpus_version,
                fingerprint=corpus.fingerprint,
                frozen_on=corpus.frozen_on,
                split_policy=corpus.split_policy,
                company_count=corpus.company_count,
                document_count=corpus.document_count,
                event_count=corpus.event_count,
                relation_count=corpus.relation_count,
                development_document_count=sum(
                    document.split == "development"
                    for document in corpus.documents
                ),
                held_out_document_count=sum(
                    document.split == "held_out"
                    for document in corpus.documents
                ),
            ),
            pipeline=TemporalPipelineDetail(
                report_id=report.report_id,
                report_version=report.report_version,
                fingerprint=report.fingerprint,
                verified_on=report.verified_on,
                parser_config_version=report.parser_config_version,
                parser_fingerprint=report.parser_fingerprint,
                chunk_config_version=report.chunk_config_version,
                chunk_config_fingerprint=(
                    report.chunk_config_fingerprint
                ),
                source_artifacts_verified=True,
                document_ir_artifacts_verified=True,
                chunk_set_artifacts_verified=True,
                relation_evidence_blocks_verified=True,
            ),
            dataset=TemporalDatasetDetail(
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                fingerprint=dataset.fingerprint,
                scope="multi_document_temporal_corpus",
                split_policy="company_event_chain_isolated_v1",
                source_document_count=(
                    temporal_dataset_validation.source_document_count
                ),
                case_count=dataset.case_count,
                evidence_count=sum(
                    len(case.required_evidence) for case in dataset.cases
                ),
                hard_negative_count=dataset.hard_negative_count,
                development_case_count=(
                    temporal_dataset_validation.development_case_count
                ),
                held_out_case_count=(
                    temporal_dataset_validation.held_out_case_count
                ),
                language_counts=tuple(
                    TemporalLabelCountDetail(label=label, count=count)
                    for label, count in sorted(language_counts.items())
                ),
                stable_evidence_labels=True,
                production_candidate_selection_eligible=False,
            ),
            timelines=tuple(timelines),
            capability_boundary=TemporalCapabilityBoundaryDetail(
                temporal_corpus_ready=True,
                temporal_rag_available=False,
                product_retrieval_available=False,
                production_embedding_selected=False,
                answer_generation_available=False,
                model_selection_status=report.model_selection_status,
                adversarial_split_status=report.adversarial_split_status,
            ),
            limitations=tuple(
                dict.fromkeys((*corpus.limitations, *dataset.limitations))
            ),
        )


def _document_detail(
    *,
    document_id: str,
    manifest: DocumentManifest,
    batch_document: TemporalBatchDocumentResult,
    split: Literal["development", "held_out"],
) -> TemporalDocumentTimelineDetail:
    document = manifest.document
    return TemporalDocumentTimelineDetail(
        document_id=document_id,
        title=document.title,
        document_type=document.document_type,
        report_period=document.report_period,
        published_date=document.published_date,
        split=split,
        source_hash=f"sha256:{batch_document.source_hash}",
        source_artifact_status=batch_document.source_artifact_status,
        parse_artifact_status=batch_document.parse_artifact_status,
        parse_status=batch_document.parse_status,
        chunk_artifact_status=batch_document.chunk_artifact_status,
        page_count=batch_document.page_count,
        text_block_count=batch_document.text_block_count,
        parent_count=batch_document.parent_count,
        child_count=batch_document.child_count,
        relation_evidence_block_ids=(
            batch_document.relation_evidence_block_ids
        ),
    )
