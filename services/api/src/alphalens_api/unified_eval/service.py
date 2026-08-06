"""Verified M22 Unified Eval projections and bounded Bad Case note workflow."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from alphalens_eval import (
    FinalEvalCategory,
    FinalEvalSplit,
    FinalExpectedRoute,
    PerformanceAcceptanceReport,
    SecurityAcceptanceReport,
    UnifiedCaseOutcome,
    UnifiedEvalIntegrityError,
    UnifiedEvalReport,
    load_performance_report,
    load_security_report,
    load_unified_eval_report,
)
from sqlalchemy.exc import SQLAlchemyError

from alphalens_api.unified_eval.notes import (
    BadCaseResolutionStatus,
    EvalBadCaseNote,
    EvalBadCaseNoteConflict,
    EvalBadCaseNoteRepository,
)
from alphalens_api.unified_eval.schemas import (
    EvalBadCaseNoteDetail,
    PerformanceAcceptanceDetail,
    SecurityAcceptanceDetail,
    UnifiedAblationDetail,
    UnifiedAggregateDetail,
    UnifiedArtifactDetail,
    UnifiedBadCaseListDetail,
    UnifiedBadCaseNotesDetail,
    UnifiedCapabilityBoundaryDetail,
    UnifiedCaseChecksDetail,
    UnifiedCaseDetail,
    UnifiedCaseSummaryDetail,
    UnifiedCaseTimingDetail,
    UnifiedEvalSummaryDetail,
    UnifiedQualityDetail,
)


class UnifiedEvalArtifactError(RuntimeError):
    """Raised when the immutable Unified Eval report is unavailable or invalid."""


class UnifiedEvalRunNotFound(RuntimeError):
    """Raised when a requested Run ID is not the immutable final Run."""


class UnifiedEvalCaseNotFound(RuntimeError):
    """Raised when a requested Case ID is not part of the immutable report."""


class UnifiedEvalCaseNotBadCase(RuntimeError):
    """Raised when a note mutation targets a passing Case."""


class UnifiedEvalPersistenceUnavailable(RuntimeError):
    """Raised when PostgreSQL Bad Case notes cannot be read or written."""


class UnifiedEvalService:
    def __init__(
        self,
        *,
        report_path: Path,
        note_repository: EvalBadCaseNoteRepository,
        performance_report_path: Path | None = None,
        security_report_path: Path | None = None,
        close_callback: Callable[[], None] | None = None,
    ) -> None:
        self._report_path = report_path
        self._performance_report_path = performance_report_path
        self._security_report_path = security_report_path
        self._notes = note_repository
        self._close_callback = close_callback

    def close(self) -> None:
        if self._close_callback is not None:
            self._close_callback()

    def get_summary(self) -> UnifiedEvalSummaryDetail:
        report = self._load_report()
        return UnifiedEvalSummaryDetail(
            status="UNIFIED_EVAL_READY",
            run_id=report.run_id,
            executed_on=report.executed_on,
            git_commit=report.git_commit,
            corpus_fingerprint=report.corpus_fingerprint,
            dataset_fingerprint=report.dataset_fingerprint,
            retrieval_acceptance_report_fingerprint=(
                report.retrieval_acceptance_report_fingerprint
            ),
            final_retrieval_report_fingerprint=(
                report.final_retrieval_report_fingerprint
            ),
            case_count=200,
            smoke_case_count=20,
            final_holdback_case_count=20,
            immutable_trace_available=True,
            quality=UnifiedQualityDetail.model_validate(
                report.quality.model_dump(mode="python")
            ),
            aggregates=tuple(
                UnifiedAggregateDetail.model_validate(value.model_dump(mode="python"))
                for value in report.aggregates
            ),
            ablations=tuple(
                UnifiedAblationDetail.model_validate(value.model_dump(mode="python"))
                for value in report.ablations
            ),
            artifacts=tuple(
                UnifiedArtifactDetail.model_validate(value.model_dump(mode="python"))
                for value in report.artifacts
            ),
            capability_boundary=UnifiedCapabilityBoundaryDetail(
                admin_only=True,
                final_holdback_executed=True,
                thresholds_frozen_before_final=True,
                answer_model_executed=False,
                real_vlm_executed=False,
                production_approved=False,
            ),
            limitations=report.limitations,
        )

    def get_performance(self) -> PerformanceAcceptanceDetail:
        report = self._load_performance_report()
        self._validate_engineering_run(report.unified_eval_run_id)
        payload = report.model_dump(mode="python")
        payload["unified_eval_run_id"] = self._load_report().run_id
        return PerformanceAcceptanceDetail(
            status="PERFORMANCE_ACCEPTANCE_READY",
            report_fingerprint=report.fingerprint,
            **payload,
        )

    def get_security(self) -> SecurityAcceptanceDetail:
        report = self._load_security_report()
        self._validate_engineering_run(report.unified_eval_run_id)
        payload = report.model_dump(mode="python")
        payload["unified_eval_run_id"] = self._load_report().run_id
        return SecurityAcceptanceDetail(
            status="SECURITY_ACCEPTANCE_READY",
            report_fingerprint=report.fingerprint,
            **payload,
        )

    def list_bad_cases(
        self,
        *,
        run_id: str,
        split: FinalEvalSplit | None = None,
        category: FinalEvalCategory | None = None,
        company_code: str | None = None,
        language: str | None = None,
        route: FinalExpectedRoute | None = None,
        failure_code: str | None = None,
    ) -> UnifiedBadCaseListDetail:
        report = self._resolve_run(run_id)
        bad_cases = tuple(value for value in report.cases if value.status == "BAD_CASE")
        notes = self._list_notes(
            run_id=run_id,
            case_ids=tuple(value.case_id for value in bad_cases),
        )
        notes_by_case = {value.case_id: value for value in notes}
        normalized_company = company_code.strip().upper() if company_code else None
        selected = tuple(
            value
            for value in bad_cases
            if (split is None or value.split == split)
            and (category is None or value.category == category)
            and (
                normalized_company is None
                or normalized_company in value.company_codes
            )
            and (language is None or value.language == language)
            and (route is None or value.actual_route == route)
            and (failure_code is None or failure_code in value.failure_codes)
        )
        return UnifiedBadCaseListDetail(
            run_id=run_id,
            total_bad_case_count=len(bad_cases),
            filtered_case_count=len(selected),
            cases=tuple(
                self._case_summary(value, note=notes_by_case.get(value.case_id))
                for value in selected
            ),
        )

    def get_case(self, *, run_id: str, case_id: str) -> UnifiedCaseDetail:
        report = self._resolve_run(run_id)
        case = self._find_case(report, case_id)
        note = self._get_note(run_id=run_id, case_id=case_id)
        summary = self._case_summary(case, note=note)
        return UnifiedCaseDetail(
            **summary.model_dump(mode="python"),
            run_id=run_id,
            expected_evidence_ids=case.expected_evidence_ids,
            actual_evidence_ids=case.actual_evidence_ids,
            timing=UnifiedCaseTimingDetail.model_validate(
                case.timing.model_dump(mode="python")
            ),
            immutable_trace_key=f"{run_id}:{case_id}",
            production_approved=False,
        )

    def list_notes(self, *, run_id: str) -> UnifiedBadCaseNotesDetail:
        report = self._resolve_run(run_id)
        bad_case_ids = tuple(
            value.case_id for value in report.cases if value.status == "BAD_CASE"
        )
        notes = self._list_notes(run_id=run_id, case_ids=bad_case_ids)
        return UnifiedBadCaseNotesDetail(
            run_id=run_id,
            notes=tuple(_note_detail(value) for value in notes),
        )

    def upsert_note(
        self,
        *,
        run_id: str,
        case_id: str,
        resolution_status: BadCaseResolutionStatus,
        note: str,
        expected_row_version: int | None,
    ) -> EvalBadCaseNoteDetail:
        report = self._resolve_run(run_id)
        case = self._find_case(report, case_id)
        if case.status != "BAD_CASE":
            raise UnifiedEvalCaseNotBadCase(
                "Only immutable Bad Cases may receive review notes."
            )
        try:
            value = self._notes.upsert(
                run_id=run_id,
                case_id=case_id,
                resolution_status=resolution_status,
                note=note,
                expected_row_version=expected_row_version,
            )
        except EvalBadCaseNoteConflict:
            raise
        except (SQLAlchemyError, OSError) as error:
            raise UnifiedEvalPersistenceUnavailable(
                "Bad Case note storage is unavailable."
            ) from error
        return _note_detail(value)

    def _load_report(self) -> UnifiedEvalReport:
        try:
            return load_unified_eval_report(self._report_path)
        except (UnifiedEvalIntegrityError, OSError, ValueError) as error:
            raise UnifiedEvalArtifactError(
                "The immutable M22 Unified Eval report cannot be verified."
            ) from error

    def _load_performance_report(self) -> PerformanceAcceptanceReport:
        if self._performance_report_path is None:
            raise UnifiedEvalArtifactError(
                "The immutable M22 performance report path is not configured."
            )
        try:
            return load_performance_report(self._performance_report_path)
        except (OSError, ValueError) as error:
            raise UnifiedEvalArtifactError(
                "The immutable M22 performance report cannot be verified."
            ) from error

    def _load_security_report(self) -> SecurityAcceptanceReport:
        if self._security_report_path is None:
            raise UnifiedEvalArtifactError(
                "The immutable M22 security report path is not configured."
            )
        try:
            return load_security_report(self._security_report_path)
        except (OSError, ValueError) as error:
            raise UnifiedEvalArtifactError(
                "The immutable M22 security report cannot be verified."
            ) from error

    def _validate_engineering_run(self, run_id: str | None) -> None:
        if run_id is None or run_id != self._load_report().run_id:
            raise UnifiedEvalArtifactError(
                "M22 engineering acceptance does not bind the immutable Unified Eval run."
            )

    def _resolve_run(self, run_id: str) -> UnifiedEvalReport:
        report = self._load_report()
        if report.run_id != run_id:
            raise UnifiedEvalRunNotFound(f"Unified Eval Run does not exist: {run_id}")
        return report

    @staticmethod
    def _find_case(report: UnifiedEvalReport, case_id: str) -> UnifiedCaseOutcome:
        try:
            return next(value for value in report.cases if value.case_id == case_id)
        except StopIteration as error:
            raise UnifiedEvalCaseNotFound(
                f"Unified Eval Case does not exist: {case_id}"
            ) from error

    def _list_notes(
        self,
        *,
        run_id: str,
        case_ids: tuple[str, ...],
    ) -> tuple[EvalBadCaseNote, ...]:
        try:
            return self._notes.list_for_run(run_id, case_ids=case_ids)
        except (SQLAlchemyError, OSError) as error:
            raise UnifiedEvalPersistenceUnavailable(
                "Bad Case note storage is unavailable."
            ) from error

    def _get_note(self, *, run_id: str, case_id: str) -> EvalBadCaseNote | None:
        try:
            return self._notes.get(run_id=run_id, case_id=case_id)
        except (SQLAlchemyError, OSError) as error:
            raise UnifiedEvalPersistenceUnavailable(
                "Bad Case note storage is unavailable."
            ) from error

    @staticmethod
    def _case_summary(
        case: UnifiedCaseOutcome,
        *,
        note: EvalBadCaseNote | None,
    ) -> UnifiedCaseSummaryDetail:
        return UnifiedCaseSummaryDetail(
            case_id=case.case_id,
            split=case.split,
            category=case.category,
            language=case.language,
            company_codes=case.company_codes,
            expected_route=case.expected_route,
            actual_route=case.actual_route,
            expected_status=case.expected_status,
            actual_status=case.actual_status,
            answer_status=case.answer_status,
            rrf_recall_at_10=case.rrf_recall_at_10,
            rrf_first_relevant_rank=case.rrf_first_relevant_rank,
            checks=UnifiedCaseChecksDetail.model_validate(
                case.checks.model_dump(mode="python")
            ),
            failure_codes=case.failure_codes,
            note=None if note is None else _note_detail(note),
        )


def _note_detail(value: EvalBadCaseNote) -> EvalBadCaseNoteDetail:
    return EvalBadCaseNoteDetail(
        run_id=value.run_id,
        case_id=value.case_id,
        resolution_status=value.resolution_status,
        note=value.note,
        created_at=value.created_at,
        updated_at=value.updated_at,
        row_version=value.row_version,
    )
