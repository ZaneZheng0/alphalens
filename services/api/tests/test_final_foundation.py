from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

import pytest
from alphalens_api.final_foundation.router import create_final_foundation_router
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
from alphalens_api.final_foundation.service import (
    FinalFoundationArtifactError,
    FinalFoundationLiveStateDrift,
    FinalFoundationPaths,
    FinalFoundationSearchUnavailable,
    FinalFoundationService,
)
from alphalens_core.indexing import (
    IndexDocument,
    IndexInspection,
    SearchRuntimeInfo,
    load_index_config,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_final_foundation_routes_project_m21_scope() -> None:
    client = _client(_FakeService())

    corpus_response = client.get("/api/v1/corpora/final/foundation")
    evaluation_response = client.get("/api/v1/evaluations/final/foundation")

    assert corpus_response.status_code == 200
    corpus = corpus_response.json()
    assert corpus["status"] == "FINAL_CORPUS_READY"
    assert corpus["corpus"]["companyCount"] == 11
    assert corpus["corpus"]["documentCount"] == 123
    assert corpus["corpus"]["eventChainCount"] == 31
    assert corpus["index"]["aliasName"] == "alphalens_final_corpus_current"
    assert corpus["capabilityBoundary"]["productionApproved"] is False

    assert evaluation_response.status_code == 200
    evaluation = evaluation_response.json()
    assert evaluation["status"] == "FINAL_EVALUATION_DATA_READY"
    assert evaluation["dataset"]["caseCount"] == 200
    assert evaluation["dataset"]["finalHoldbackCaseCount"] == 20
    assert evaluation["market"]["calculationCount"] == 35
    assert evaluation["market"]["benchmarkSymbols"] == ["XLF", "XLK", "XLP"]


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    (
        (
            FinalFoundationArtifactError("bad"),
            500,
            "final_foundation_artifact_error",
        ),
        (
            FinalFoundationLiveStateDrift("bad"),
            500,
            "final_foundation_live_state_drift",
        ),
        (
            FinalFoundationSearchUnavailable("bad"),
            503,
            "final_foundation_search_unavailable",
        ),
    ),
)
def test_final_foundation_routes_fail_closed(
    error: RuntimeError,
    status_code: int,
    code: str,
) -> None:
    response = _client(_FakeService(error=error)).get(
        "/api/v1/corpora/final/foundation"
    )

    assert response.status_code == status_code
    assert response.json()["detail"]["code"] == code


def test_final_foundation_service_rejects_missing_artifacts(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[3]
    missing = tmp_path / "missing.json"
    service = FinalFoundationService(
        paths=FinalFoundationPaths(
            repository_root=tmp_path,
            corpus_path=missing,
            dataset_path=missing,
            holdback_path=missing,
            market_config_path=missing,
            market_manifest_path=missing,
            foundation_embedding_config_path=missing,
            final_embedding_config_path=missing,
            final_embedding_manifest_path=missing,
            final_index_report_path=missing,
        ),
        final_index_config=load_index_config(
            root / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"
        ),
        search_backend=_UnusedSearchBackend(),
    )

    with pytest.raises(FinalFoundationArtifactError):
        service.get_corpus_foundation()


class _FakeService:
    def __init__(self, *, error: RuntimeError | None = None) -> None:
        self._error = error

    def get_corpus_foundation(self) -> FinalCorpusFoundationDetail:
        if self._error is not None:
            raise self._error
        return _corpus_detail()

    def get_evaluation_foundation(self) -> FinalEvaluationFoundationDetail:
        if self._error is not None:
            raise self._error
        return _evaluation_detail()


class _UnusedSearchBackend:
    def runtime_info(self) -> SearchRuntimeInfo:
        raise AssertionError("search backend should not be reached")

    def create_index(
        self,
        *,
        index_name: str,
        settings: Mapping[str, object],
        mappings: Mapping[str, object],
    ) -> None:
        raise AssertionError((index_name, settings, mappings))

    def bulk_index(
        self,
        *,
        index_name: str,
        documents: Sequence[IndexDocument],
        batch_size: int,
    ) -> None:
        raise AssertionError((index_name, documents, batch_size))

    def refresh(self, index_name: str) -> None:
        raise AssertionError(index_name)

    def inspect(
        self,
        *,
        index_name: str,
        alias_name: str,
        expected_chunk_ids: Sequence[str],
    ) -> IndexInspection:
        raise AssertionError((index_name, alias_name, expected_chunk_ids))

    def switch_alias(self, *, alias_name: str, index_name: str) -> None:
        raise AssertionError((alias_name, index_name))

    def search_bm25(self, **kwargs: object) -> object:
        raise AssertionError(kwargs)

    def search_dense(self, **kwargs: object) -> object:
        raise AssertionError(kwargs)


def _client(service: object) -> TestClient:
    application = FastAPI()
    application.include_router(
        create_final_foundation_router(service),  # type: ignore[arg-type]
        prefix="/api/v1",
    )
    return TestClient(application)


def _boundary() -> FinalCapabilityBoundaryDetail:
    return FinalCapabilityBoundaryDetail(
        final_corpus_ready=True,
        final_dataset_ready=True,
        final_index_ready=True,
        final_test_tuning_forbidden=True,
        runtime_network_access=False,
        unified_eval_approved=False,
        production_approved=False,
    )


def _corpus_detail() -> FinalCorpusFoundationDetail:
    split_counts = (
        ("development", 5, 60, 15, 120, True),
        ("held_out", 3, 36, 9, 40, False),
        ("final_test", 2, 24, 6, 20, False),
        ("adversarial", 1, 3, 1, 20, False),
    )
    return FinalCorpusFoundationDetail(
        status="FINAL_CORPUS_READY",
        corpus=FinalCorpusIdentityDetail(
            corpus_id="alphalens_final_corpus",
            corpus_version="alphalens_final_corpus_v1",
            fingerprint="a" * 64,
            frozen_on=date(2026, 8, 5),
            split_policy="company_event_chain_isolated_with_final_holdback_v1",
            company_count=11,
            industry_count=3,
            document_count=123,
            event_chain_count=31,
            parent_count=500,
            child_count=1000,
        ),
        splits=tuple(
            FinalSplitDetail(
                split=split,
                company_count=company_count,
                document_count=document_count,
                event_chain_count=chain_count,
                case_count=case_count,
                tuning_allowed=tuning_allowed,
            )
            for (
                split,
                company_count,
                document_count,
                chain_count,
                case_count,
                tuning_allowed,
            ) in split_counts
        ),
        industries=(
            FinalIndustryDetail(
                industry="technology",
                benchmark_symbol="XLK",
                company_count=4,
                document_count=48,
            ),
            FinalIndustryDetail(
                industry="financials",
                benchmark_symbol="XLF",
                company_count=4,
                document_count=39,
            ),
            FinalIndustryDetail(
                industry="consumer",
                benchmark_symbol="XLP",
                company_count=3,
                document_count=36,
            ),
        ),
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
            embedding_config_version="qwen3-embedding-0.6b-final-corpus-v1",
            embedding_manifest_fingerprint="b" * 64,
            index_config_version="elasticsearch-final-corpus-v1",
            index_report_fingerprint="c" * 64,
            index_name="alphalens_final_v003_abcdef123456",
            alias_name="alphalens_final_corpus_current",
            indexed_child_count=1000,
            engine_version="8.19.0",
            analyzer="smartcn",
            mapping_meta_verified=True,
            live_document_count_verified=True,
            live_alias_target_verified=True,
        ),
        capability_boundary=_boundary(),
        limitations=("M22 unified approval remains pending.",),
    )


def _evaluation_detail() -> FinalEvaluationFoundationDetail:
    return FinalEvaluationFoundationDetail(
        status="FINAL_EVALUATION_DATA_READY",
        corpus_fingerprint="a" * 64,
        dataset=FinalDatasetDetail(
            dataset_id="alphalens_final_gold",
            dataset_version="alphalens_final_gold_v1",
            fingerprint="d" * 64,
            case_count=200,
            smoke_case_count=20,
            final_holdback_case_count=20,
            evidence_count=300,
            hard_negative_count=25,
            security_attack_count=7,
            categories=tuple(
                FinalLabelCountDetail(label=label, count=count)
                for label, count in (
                    ("single_document_fact", 50),
                    ("temporal_version", 40),
                    ("agent_market", 35),
                    ("multimodal", 25),
                    ("abstention_clarification", 25),
                    ("hard_negative_security", 25),
                )
            ),
            splits=tuple(
                FinalLabelCountDetail(label=label, count=count)
                for label, count in (
                    ("development", 120),
                    ("held_out", 40),
                    ("final_test", 20),
                    ("adversarial", 20),
                )
            ),
            annotation_methods=(
                FinalLabelCountDetail(label="deterministic_source_verified", count=197),
                FinalLabelCountDetail(label="manually_reviewed_existing_foundation", count=3),
            ),
            stable_evidence_labels=True,
            final_test_tuning_forbidden=True,
        ),
        market=FinalMarketDetail(
            manifest_version="alphalens_final_market_calculations_v1",
            fingerprint="e" * 64,
            config_version="alphalens_final_market_v1",
            calculation_method="first_aligned_close_on_or_after_event_v1",
            calendar_code="XNYS",
            company_count=10,
            benchmark_symbols=("XLF", "XLK", "XLP"),
            raw_snapshot_count=13,
            calculation_count=35,
            runtime_network_access=False,
        ),
        holdback_fingerprint="f" * 64,
        capability_boundary=_boundary(),
        limitations=("Final-test tuning is forbidden.",),
    )
