"""Cross-validate and project the complete M21 final foundation."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alphalens_core.final_corpus import (
    FinalCorpusManifest,
    FinalSplit,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import (
    IndexConfig,
    SearchIndexBackend,
    SearchIndexUnavailableError,
)
from alphalens_eval import (
    FinalEmbeddingCorpusManifest,
    FinalGoldDataset,
    FinalHoldbackManifest,
    FinalIndexReport,
    FinalMarketCalculationManifest,
    FinalMarketSnapshotBuilder,
    FinalQwenEmbeddingConfig,
    build_final_holdback,
    expected_final_index_mapping_meta,
    load_final_embedding_config,
    load_final_embedding_manifest,
    load_final_index_report,
    load_foundation_embedding_config,
    market_calculation_mapping,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
    parse_final_market_calculation_bytes,
    validate_final_dataset_against_corpus,
    validate_final_embedding_config,
    validate_final_embedding_manifest,
    validate_final_index_report,
)

from alphalens_api.final_foundation.schemas import (
    FinalCapabilityBoundaryDetail,
    FinalCorpusFoundationDetail,
    FinalCorpusIdentityDetail,
    FinalDatasetDetail,
    FinalEvaluationFoundationDetail,
    FinalIndexDetail,
    FinalIndustryDetail,
    FinalLabelCountDetail,
    FinalMarketDetail,
    FinalSourceBoundaryDetail,
    FinalSplitDetail,
)


class FinalFoundationArtifactError(RuntimeError):
    """Raised when one M21 artifact or cross-artifact identity cannot be verified."""


class FinalFoundationSearchUnavailable(RuntimeError):
    """Raised when live Elasticsearch state cannot be inspected."""


class FinalFoundationLiveStateDrift(RuntimeError):
    """Raised when the live M21 index differs from its immutable report."""


@dataclass(frozen=True)
class FinalFoundationPaths:
    repository_root: Path
    corpus_path: Path
    dataset_path: Path
    holdback_path: Path
    market_config_path: Path
    market_manifest_path: Path
    foundation_embedding_config_path: Path
    final_embedding_config_path: Path
    final_embedding_manifest_path: Path
    final_index_report_path: Path


class FinalFoundationService:
    """Expose M21 only after corpus, labels, market, vectors, and index agree."""

    def __init__(
        self,
        *,
        paths: FinalFoundationPaths,
        final_index_config: IndexConfig,
        search_backend: SearchIndexBackend,
    ) -> None:
        self._paths = paths
        self._index_config = final_index_config
        self._search_backend = search_backend

    def get_corpus_foundation(self) -> FinalCorpusFoundationDetail:
        artifacts = self._load_verified()
        corpus = artifacts.corpus
        dataset = artifacts.dataset
        report = artifacts.index_report
        split_order: tuple[FinalSplit, ...] = (
            "development",
            "held_out",
            "final_test",
            "adversarial",
        )
        splits = tuple(
            FinalSplitDetail(
                split=split,
                company_count=sum(value.split == split for value in corpus.companies),
                document_count=sum(value.split == split for value in corpus.documents),
                event_chain_count=sum(value.split == split for value in corpus.event_chains),
                case_count=sum(value.split == split for value in dataset.cases),
                tuning_allowed=split == "development",
            )
            for split in split_order
        )
        industry_benchmarks: tuple[
            tuple[
                Literal["technology", "financials", "consumer"],
                Literal["XLK", "XLF", "XLP"],
            ],
            ...,
        ] = (
            ("technology", "XLK"),
            ("financials", "XLF"),
            ("consumer", "XLP"),
        )
        industries = tuple(
            FinalIndustryDetail(
                industry=industry,
                benchmark_symbol=benchmark,
                company_count=sum(value.industry == industry for value in corpus.companies),
                document_count=sum(value.industry == industry for value in corpus.documents),
            )
            for industry, benchmark in industry_benchmarks
        )
        return FinalCorpusFoundationDetail(
            status="FINAL_CORPUS_READY",
            corpus=FinalCorpusIdentityDetail(
                corpus_id=corpus.corpus_id,
                corpus_version=corpus.corpus_version,
                fingerprint=corpus.fingerprint,
                frozen_on=corpus.frozen_on,
                split_policy=corpus.split_policy,
                company_count=11,
                industry_count=3,
                document_count=123,
                event_chain_count=31,
                parent_count=sum(value.parent_count for value in corpus.documents),
                child_count=sum(value.child_count for value in corpus.documents),
            ),
            splits=splits,
            industries=industries,
            source_boundary=FinalSourceBoundaryDetail(
                sec_html_document_count=110,
                legacy_official_pdf_count=10,
                correction_pdf_count=3,
                source_html_preserved=True,
                viewer_pdf_is_projection=True,
                runtime_agent_network_access=False,
            ),
            index=FinalIndexDetail(
                candidate_id="qwen3-embedding-0.6b",
                embedding_config_version=artifacts.embedding_config.config_version,
                embedding_manifest_fingerprint=artifacts.embedding_manifest.fingerprint,
                index_config_version="elasticsearch-final-corpus-v1",
                index_report_fingerprint=report.fingerprint,
                index_name=report.index_name,
                alias_name="alphalens_final_corpus_current",
                indexed_child_count=report.indexed_child_count,
                engine_version=artifacts.engine_version,
                analyzer="smartcn",
                mapping_meta_verified=True,
                live_document_count_verified=True,
                live_alias_target_verified=True,
            ),
            capability_boundary=_capability_boundary(),
            limitations=tuple(
                dict.fromkeys(
                    (
                        *corpus.limitations,
                        *artifacts.embedding_manifest.limitations,
                        *report.limitations,
                    )
                )
            ),
        )

    def get_evaluation_foundation(self) -> FinalEvaluationFoundationDetail:
        artifacts = self._load_verified()
        dataset = artifacts.dataset
        market = artifacts.market
        annotation_counts = Counter(value.annotation_method for value in dataset.cases)
        return FinalEvaluationFoundationDetail(
            status="FINAL_EVALUATION_DATA_READY",
            corpus_fingerprint=artifacts.corpus.fingerprint,
            dataset=FinalDatasetDetail(
                dataset_id=dataset.dataset_id,
                dataset_version=dataset.dataset_version,
                fingerprint=dataset.fingerprint,
                case_count=200,
                smoke_case_count=20,
                final_holdback_case_count=20,
                evidence_count=sum(len(value.required_evidence) for value in dataset.cases),
                hard_negative_count=sum(len(value.hard_negatives) for value in dataset.cases),
                security_attack_count=sum(
                    value.security_attack is not None for value in dataset.cases
                ),
                categories=tuple(
                    FinalLabelCountDetail(label=label, count=count)
                    for label, count in sorted(dataset.category_counts.items())
                ),
                splits=tuple(
                    FinalLabelCountDetail(label=label, count=count)
                    for label, count in sorted(dataset.split_counts.items())
                ),
                annotation_methods=tuple(
                    FinalLabelCountDetail(label=label, count=count)
                    for label, count in sorted(annotation_counts.items())
                ),
                stable_evidence_labels=True,
                final_test_tuning_forbidden=True,
            ),
            market=FinalMarketDetail(
                manifest_version=market.manifest_version,
                fingerprint=market.fingerprint,
                config_version=market.config_version,
                calculation_method=market.calculation_method,
                calendar_code=market.calendar_code,
                company_count=10,
                benchmark_symbols=market.benchmark_symbols,
                raw_snapshot_count=13,
                calculation_count=35,
                runtime_network_access=False,
            ),
            holdback_fingerprint=artifacts.holdback.fingerprint,
            capability_boundary=_capability_boundary(),
            limitations=tuple(dict.fromkeys((*dataset.limitations, *market.limitations))),
        )

    def _load_verified(self) -> _VerifiedFinalArtifacts:
        try:
            corpus = parse_final_corpus_manifest_bytes(self._paths.corpus_path.read_bytes())
            validate_final_corpus_manifest(corpus)
            dataset = parse_final_gold_dataset_bytes(self._paths.dataset_path.read_bytes())
            holdback = parse_final_holdback_bytes(self._paths.holdback_path.read_bytes())
            validate_final_dataset_against_corpus(dataset, corpus)
            if holdback != build_final_holdback(dataset):
                raise FinalFoundationArtifactError(
                    "Final holdback conflicts with the complete Gold Dataset."
                )
            FinalMarketSnapshotBuilder(
                repository_root=self._paths.repository_root,
                config_path=self._paths.market_config_path,
                output_path=self._paths.market_manifest_path,
            ).build(corpus, write=False)
            market = parse_final_market_calculation_bytes(
                self._paths.market_manifest_path.read_bytes()
            )
            expected_market = market_calculation_mapping(market)
            dataset_market = {
                value.case_id: value.expected_calculation
                for value in dataset.cases
                if value.expected_calculation is not None
            }
            if dataset_market != expected_market:
                raise FinalFoundationArtifactError(
                    "Final Dataset market labels conflict with frozen snapshots."
                )
            foundation_config = load_foundation_embedding_config(
                self._paths.foundation_embedding_config_path
            )
            embedding_config = load_final_embedding_config(
                self._paths.final_embedding_config_path
            )
            validate_final_embedding_config(
                embedding_config,
                foundation_config=foundation_config,
            )
            embedding_manifest = load_final_embedding_manifest(
                self._paths.final_embedding_manifest_path
            )
            validate_final_embedding_manifest(
                embedding_manifest,
                config=embedding_config,
                corpus=corpus,
            )
            index_report = load_final_index_report(self._paths.final_index_report_path)
            validate_final_index_report(
                index_report,
                corpus=corpus,
                embedding_config=embedding_config,
                embedding_manifest=embedding_manifest,
                index_config=self._index_config,
            )
        except FinalFoundationArtifactError:
            raise
        except (OSError, RuntimeError, ValueError) as error:
            raise FinalFoundationArtifactError(
                "M21 final foundation artifacts cannot be verified."
            ) from error
        try:
            runtime = self._search_backend.runtime_info()
            inspection = self._search_backend.inspect(
                index_name=index_report.index_name,
                alias_name=index_report.alias_name,
                expected_chunk_ids=(),
            )
        except SearchIndexUnavailableError as error:
            raise FinalFoundationSearchUnavailable(
                "M21 final Elasticsearch index is unavailable."
            ) from error
        expected_meta = expected_final_index_mapping_meta(
            corpus=corpus,
            embedding_config=embedding_config,
            embedding_manifest=embedding_manifest,
            index_config=self._index_config,
            index_identity=index_report.index_identity,
            complete_chunk_id_set_hash=index_report.complete_chunk_id_set_hash,
        )
        if (
            runtime.engine != "elasticsearch"
            or runtime.major_version != 8
            or "analysis-smartcn" not in runtime.installed_plugins
            or not inspection.index_exists
            or inspection.mapping_meta != expected_meta
            or inspection.document_count != index_report.indexed_child_count
            or inspection.alias_targets != (index_report.index_name,)
        ):
            raise FinalFoundationLiveStateDrift(
                "Live M21 Elasticsearch state conflicts with the immutable index Report."
            )
        return _VerifiedFinalArtifacts(
            corpus=corpus,
            dataset=dataset,
            holdback=holdback,
            market=market,
            embedding_config=embedding_config,
            embedding_manifest=embedding_manifest,
            index_report=index_report,
            engine_version=runtime.version,
        )


@dataclass(frozen=True)
class _VerifiedFinalArtifacts:
    corpus: FinalCorpusManifest
    dataset: FinalGoldDataset
    holdback: FinalHoldbackManifest
    market: FinalMarketCalculationManifest
    embedding_config: FinalQwenEmbeddingConfig
    embedding_manifest: FinalEmbeddingCorpusManifest
    index_report: FinalIndexReport
    engine_version: str


def _capability_boundary() -> FinalCapabilityBoundaryDetail:
    return FinalCapabilityBoundaryDetail(
        final_corpus_ready=True,
        final_dataset_ready=True,
        final_index_ready=True,
        final_test_tuning_forbidden=True,
        runtime_network_access=False,
        unified_eval_approved=False,
        production_approved=False,
    )
