# ruff: noqa: RUF001
"""Bounded correction-aware Temporal RAG service."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from alphalens_core.temporal import (
    CorrectionCorpus,
    CorrectionEvidenceLocator,
    CorrectionResolution,
    CorrectionResolutionConfig,
    CorrectionTemporalError,
    CorrectionTemporalIntegrityError,
    CorrectionUnknownFieldError,
    load_correction_config,
    load_correction_corpus,
    resolve_correction_as_of,
)
from alphalens_eval import (
    CorrectionEvalError,
    CorrectionEvalIntegrityError,
    load_correction_eval_dataset,
    load_correction_eval_report,
    validate_correction_eval_report,
)

from alphalens_api.corrections.schemas import (
    CorrectionAcceptedFieldDetail,
    CorrectionCapabilityBoundaryDetail,
    CorrectionConflictDetail,
    CorrectionDocumentTimelineDetail,
    CorrectionEvalAggregateDetail,
    CorrectionEvaluationFoundationDetail,
    CorrectionEvidenceDetail,
    CorrectionPreservedFieldDetail,
    CorrectionQueryRequest,
    CorrectionQueryResponse,
    CorrectionRectDetail,
    CorrectionRelationDetail,
    CorrectionResolutionDetail,
    CorrectionRoutingDetail,
    CorrectionValueComparisonDetail,
)
from alphalens_api.documents.schemas import DocumentDetail
from alphalens_api.documents.service import DocumentService


class CorrectionTemporalApiError(RuntimeError):
    """Stable public failure for correction query or foundation drift."""

    def __init__(
        self,
        *,
        code: str,
        public_message: str,
        status_code: int,
    ) -> None:
        super().__init__(public_message)
        self.code = code
        self.public_message = public_message
        self.status_code = status_code


@dataclass(frozen=True)
class _Foundation:
    corpus: CorrectionCorpus
    config: CorrectionResolutionConfig


@dataclass(frozen=True)
class _RoutedField:
    field_path: str
    field_label: str
    field_source: Literal["EXPLICIT", "QUERY_ALIAS", "CONFIG_DEFAULT"]
    matched_aliases: tuple[str, ...]


class CorrectionTemporalService:
    """Resolve one audited TransUnion field without future leakage."""

    def __init__(
        self,
        *,
        corpus_path: Path,
        config_path: Path,
        eval_dataset_path: Path,
        eval_report_path: Path,
        document_service: DocumentService,
    ) -> None:
        self._corpus_path = corpus_path
        self._config_path = config_path
        self._eval_dataset_path = eval_dataset_path
        self._eval_report_path = eval_report_path
        self._document_service = document_service

    def query(self, request: CorrectionQueryRequest) -> CorrectionQueryResponse:
        """Route and resolve one bounded field-level correction query."""

        foundation = self._load_foundation()
        corpus = foundation.corpus
        config = foundation.config
        normalized_query = _normalize_query(request.query)
        company_code, company_source = self._route_company(
            request,
            normalized_query=normalized_query,
            config=config,
        )
        report_period, report_period_source = self._route_period(
            request,
            normalized_query=normalized_query,
            config=config,
        )
        routed_field = self._route_field(
            request,
            normalized_query=normalized_query,
            corpus=corpus,
            config=config,
        )
        routing = CorrectionRoutingDetail(
            status=(
                "ROUTED" if request.as_of is not None else "NEEDS_CLARIFICATION"
            ),
            normalized_query=normalized_query,
            company_code=company_code,
            company_source=company_source,
            report_period=report_period,
            report_period_source=report_period_source,
            field_path=routed_field.field_path,
            field_label=routed_field.field_label,
            field_source=routed_field.field_source,
            matched_aliases=routed_field.matched_aliases,
            requested_as_of=request.as_of,
            as_of_source="EXPLICIT" if request.as_of is not None else "MISSING",
            deterministic=True,
            answer_model_enabled=False,
        )
        trace_id = _trace_id(
            query=normalized_query,
            company_code=company_code,
            report_period=report_period,
            field_path=routed_field.field_path,
            as_of=request.as_of.isoformat() if request.as_of is not None else None,
            corpus_fingerprint=corpus.fingerprint,
            config_fingerprint=config.fingerprint,
        )
        if request.as_of is None:
            return CorrectionQueryResponse(
                schema_version="1.0",
                trace_id=trace_id,
                status="NEEDS_CLARIFICATION",
                message="请提供明确的 As-Of 日期后再解析更正前后的有效值。",
                routing=routing,
                resolution=None,
                capability_boundary=_capability_boundary(),
                limitations=_limitations(corpus, config),
            )

        try:
            resolution = resolve_correction_as_of(
                corpus,
                as_of=request.as_of,
                field_path=routed_field.field_path,
            )
        except CorrectionUnknownFieldError as error:
            raise CorrectionTemporalApiError(
                code="correction_field_unsupported",
                public_message="该字段不在 M19 冻结的人工核验字段范围内。",
                status_code=422,
            ) from error
        except (CorrectionTemporalIntegrityError, CorrectionTemporalError) as error:
            raise CorrectionTemporalApiError(
                code="correction_resolution_integrity_error",
                public_message="更正语料、关系或 As-Of 解析身份无法验证。",
                status_code=500,
            ) from error

        detail = self._resolution_detail(corpus, resolution)
        status = resolution.status
        message = {
            "NO_DOCUMENT": "指定 As-Of 早于首份可用 Filing，没有可采用值。",
            "RESOLVED": "已按 As-Of、字段级关系和 no-silent-merge 策略解析有效值。",
            "CONFLICTED": "存在同等有效但不一致的更正值，系统拒绝静默合并。",
        }[status]
        return CorrectionQueryResponse(
            schema_version="1.0",
            trace_id=trace_id,
            status=status,
            message=message,
            routing=routing,
            resolution=detail,
            capability_boundary=_capability_boundary(),
            limitations=_limitations(corpus, config),
        )

    def get_evaluation_foundation(self) -> CorrectionEvaluationFoundationDetail:
        """Return the verified committed M19 corpus/config/Eval projection."""

        foundation = self._load_foundation()
        corpus = foundation.corpus
        config = foundation.config
        try:
            dataset = load_correction_eval_dataset(self._eval_dataset_path)
            report = load_correction_eval_report(self._eval_report_path)
            validate_correction_eval_report(
                report,
                dataset=dataset,
                corpus=corpus,
                config=config,
            )
        except (CorrectionEvalIntegrityError, CorrectionEvalError) as error:
            raise CorrectionTemporalApiError(
                code="correction_eval_integrity_error",
                public_message="M19 Correction Eval Dataset 或 Report 无法复现。",
                status_code=500,
            ) from error

        corrected_paths = {value.field_path for value in corpus.correction_items}
        unchanged_paths = {value.field_path for value in corpus.unchanged_fields}
        labels = {
            value.field_path: value.field_label for value in corpus.correction_items
        } | {value.field_path: value.field_label for value in corpus.unchanged_fields}
        aliases = {value.field_path: value.aliases for value in corpus.field_aliases}
        accepted_fields = tuple(
            CorrectionAcceptedFieldDetail(
                field_path=field_path,
                field_label=labels[field_path],
                aliases=aliases[field_path],
                correction_kind=(
                    "CORRECTED" if field_path in corrected_paths else "UNCHANGED"
                ),
            )
            for field_path in sorted(corrected_paths | unchanged_paths)
        )
        return CorrectionEvaluationFoundationDetail(
            status=report.status,
            corpus_id=corpus.corpus_id,
            corpus_version=corpus.corpus_version,
            corpus_fingerprint=corpus.fingerprint,
            config_version=config.config_version,
            config_fingerprint=config.fingerprint,
            dataset_version=dataset.dataset_version,
            dataset_fingerprint=dataset.fingerprint,
            report_version=report.report_version,
            report_fingerprint=report.fingerprint,
            run_id=report.run_id,
            executed_on=report.executed_on,
            document_count=len(corpus.documents),
            relation_count=len(corpus.relations),
            corrected_field_count=len(corrected_paths),
            unchanged_field_count=len(unchanged_paths),
            accepted_fields=accepted_fields,
            aggregate=CorrectionEvalAggregateDetail.model_validate(
                report.aggregate.model_dump(mode="python")
            ),
            real_source_chain_evaluated=report.real_source_chain_evaluated,
            conflict_fixture_evaluated=report.conflict_fixture_evaluated,
            future_leakage_checked=report.future_leakage_checked,
            no_silent_merge_checked=report.no_silent_merge_checked,
            answer_model_enabled=report.answer_model_enabled,
            final_test_claimable=report.final_test_claimable,
            production_approved=report.production_approved,
            limitations=tuple(
                dict.fromkeys(
                    (*corpus.limitations, *config.limitations, *report.limitations)
                )
            ),
        )

    def _load_foundation(self) -> _Foundation:
        try:
            corpus = load_correction_corpus(self._corpus_path)
            config = load_correction_config(self._config_path)
        except (CorrectionTemporalIntegrityError, CorrectionTemporalError) as error:
            raise CorrectionTemporalApiError(
                code="correction_foundation_integrity_error",
                public_message="M19 Correction Corpus 或 Config 无法验证。",
                status_code=500,
            ) from error
        if (
            config.corpus_id != corpus.corpus_id
            or config.corpus_version != corpus.corpus_version
            or config.corpus_fingerprint != corpus.fingerprint
        ):
            raise CorrectionTemporalApiError(
                code="correction_foundation_identity_drift",
                public_message="M19 Correction Corpus 与 Config 身份不一致。",
                status_code=500,
            )
        return _Foundation(corpus=corpus, config=config)

    def _route_company(
        self,
        request: CorrectionQueryRequest,
        *,
        normalized_query: str,
        config: CorrectionResolutionConfig,
    ) -> tuple[str, Literal["EXPLICIT", "QUERY", "BOUNDED_DEFAULT"]]:
        supported = set(config.supported_company_codes)
        if request.company_code is not None:
            company_code = request.company_code.strip().upper()
            if company_code not in supported:
                raise CorrectionTemporalApiError(
                    code="correction_company_unsupported",
                    public_message="M19 更正查询当前仅支持 TRU / TransUnion。",
                    status_code=422,
                )
            return company_code, "EXPLICIT"
        query = normalized_query.casefold()
        if "transunion" in query or re.search(r"\btru\b", query) is not None:
            return config.supported_company_codes[0], "QUERY"
        return config.supported_company_codes[0], "BOUNDED_DEFAULT"

    def _route_period(
        self,
        request: CorrectionQueryRequest,
        *,
        normalized_query: str,
        config: CorrectionResolutionConfig,
    ) -> tuple[str, Literal["EXPLICIT", "QUERY", "BOUNDED_DEFAULT"]]:
        supported = set(config.supported_report_periods)
        if request.report_period is not None:
            period = request.report_period.strip().upper()
            if period not in supported:
                raise CorrectionTemporalApiError(
                    code="correction_report_period_unsupported",
                    public_message="M19 更正查询当前仅支持 2023-Q3。",
                    status_code=422,
                )
            return period, "EXPLICIT"
        query = normalized_query.casefold()
        if "2023" in query and "q3" in query:
            return config.supported_report_periods[0], "QUERY"
        return config.supported_report_periods[0], "BOUNDED_DEFAULT"

    def _route_field(
        self,
        request: CorrectionQueryRequest,
        *,
        normalized_query: str,
        corpus: CorrectionCorpus,
        config: CorrectionResolutionConfig,
    ) -> _RoutedField:
        labels = {
            value.field_path: value.field_label for value in corpus.correction_items
        } | {value.field_path: value.field_label for value in corpus.unchanged_fields}
        aliases = {value.field_path: value.aliases for value in corpus.field_aliases}
        if request.field_path is not None:
            if request.field_path not in aliases:
                raise CorrectionTemporalApiError(
                    code="correction_field_unsupported",
                    public_message="该字段不在 M19 冻结的人工核验字段范围内。",
                    status_code=422,
                )
            return _RoutedField(
                field_path=request.field_path,
                field_label=labels[request.field_path],
                field_source="EXPLICIT",
                matched_aliases=(),
            )

        query = normalized_query.casefold()
        matched_by_path: dict[str, tuple[str, ...]] = {}
        for field_path, field_aliases in aliases.items():
            matched = tuple(
                alias for alias in field_aliases if alias.casefold() in query
            )
            if matched:
                matched_by_path[field_path] = matched
        if len(matched_by_path) > 1:
            raise CorrectionTemporalApiError(
                code="correction_field_ambiguous",
                public_message="问题同时命中多个冻结字段，请明确选择一个字段。",
                status_code=422,
            )
        if matched_by_path:
            field_path, matched_aliases = next(iter(matched_by_path.items()))
            return _RoutedField(
                field_path=field_path,
                field_label=labels[field_path],
                field_source="QUERY_ALIAS",
                matched_aliases=matched_aliases,
            )
        return _RoutedField(
            field_path=config.default_field_path,
            field_label=labels[config.default_field_path],
            field_source="CONFIG_DEFAULT",
            matched_aliases=(),
        )

    def _resolution_detail(
        self,
        corpus: CorrectionCorpus,
        resolution: CorrectionResolution,
    ) -> CorrectionResolutionDetail:
        documents = {value.document_id: value for value in corpus.documents}
        runtime_documents = {
            document_id: self._document_service.get_document(document_id)
            for document_id in documents
        }
        states = tuple(
            CorrectionDocumentTimelineDetail(
                document_id=state.document_id,
                title=state.title,
                document_type=state.document_type,
                report_period=state.report_period,
                published_date=state.published_date,
                role=state.role,
                availability=state.availability,
                version_status=state.version_status,
                contains_field_correction=state.contains_field_correction,
                selected_for_retrieval=(state.availability == "AVAILABLE"),
                content_available=runtime_documents[state.document_id].content_available,
                content_url=runtime_documents[state.document_id].content_url,
                official_source_url=runtime_documents[state.document_id].source_url,
                source_hash=runtime_documents[state.document_id].source_hash,
            )
            for state in resolution.document_states
        )
        applied_ids = set(resolution.applied_relation_ids)
        relations = tuple(
            CorrectionRelationDetail(
                relation_id=relation.relation_id,
                relation_type=relation.relation_type,
                scope=relation.scope,
                source_document_id=relation.source_document_id,
                target_document_id=relation.target_document_id,
                effective_at=relation.effective_at,
                availability=(
                    "AVAILABLE"
                    if relation.relation_id in applied_ids
                    else "NOT_YET_AVAILABLE"
                ),
                applied=relation.relation_id in applied_ids,
                evidence_ids=relation.evidence_ids,
                rationale=relation.rationale,
            )
            for relation in corpus.relations
        )

        available_ids = set(resolution.available_document_ids)
        evidence_ids = {
            value
            for value in (
                resolution.old_evidence_id,
                resolution.effective_evidence_id,
            )
            if value is not None
        }
        evidence_ids.update(
            evidence_id
            for relation in corpus.relations
            if relation.relation_id in applied_ids
            for evidence_id in relation.evidence_ids
        )
        evidence_ids.update(
            value.evidence_id for value in resolution.preserved_unchanged_fields
        )
        evidence_ids.update(value.evidence_id for value in resolution.conflicts)
        locators = {value.evidence_id: value for value in corpus.evidence}
        evidence = tuple(
            self._evidence_detail(
                corpus,
                locators[evidence_id],
                runtime_documents=runtime_documents,
            )
            for evidence_id in sorted(evidence_ids)
            if locators[evidence_id].document_id in available_ids
        )

        selected_item = next(
            (
                value
                for value in corpus.correction_items
                if value.field_path == resolution.field_path
                and value.new_evidence_id == resolution.effective_evidence_id
                and value.correction_id in resolution.correction_ids_applied
            ),
            None,
        )
        confirmation_ids = tuple(
            evidence_id
            for relation in corpus.relations
            if relation.relation_id in applied_ids
            and relation.relation_type == "SUPPLEMENTS"
            for evidence_id in relation.evidence_ids
            if locators[evidence_id].document_id in available_ids
        )
        if resolution.status == "CONFLICTED":
            value_source = "CONFLICT"
        elif resolution.status == "NO_DOCUMENT":
            value_source = "NONE"
        elif selected_item is not None:
            value_source = "CORRECTION"
        else:
            value_source = "ORIGINAL"
        comparison = CorrectionValueComparisonDetail(
            correction_id=(selected_item.correction_id if selected_item else None),
            field_path=resolution.field_path,
            field_label=resolution.field_label,
            report_period=resolution.report_period,
            unit=resolution.unit,
            old_value=resolution.old_value,
            corrected_value=(selected_item.new_value if selected_item else None),
            adopted_value=resolution.effective_value,
            adjustment=resolution.adjustment,
            effective_at=(selected_item.effective_at if selected_item else None),
            old_evidence_id=resolution.old_evidence_id,
            corrected_evidence_id=(
                selected_item.new_evidence_id if selected_item else None
            ),
            confirmation_evidence_ids=confirmation_ids,
            value_source=value_source,
            rationale=resolution.rationale,
        )
        return CorrectionResolutionDetail(
            status=resolution.status,
            requested_as_of=resolution.requested_as_of,
            available_document_ids=resolution.available_document_ids,
            excluded_future_document_ids=resolution.excluded_future_document_ids,
            documents=states,
            relations=relations,
            comparison=comparison,
            evidence=evidence,
            conflicts=tuple(
                CorrectionConflictDetail.model_validate(
                    value.model_dump(mode="python")
                )
                for value in resolution.conflicts
            ),
            preserved_unchanged_fields=tuple(
                CorrectionPreservedFieldDetail.model_validate(
                    value.model_dump(mode="python")
                )
                for value in resolution.preserved_unchanged_fields
            ),
            field_level_correction_applied=(
                resolution.field_level_correction_applied
            ),
            document_level_supersession_applied=(
                resolution.document_level_supersession_applied
            ),
            no_silent_merge=resolution.no_silent_merge,
            rationale=resolution.rationale,
            assumptions=resolution.assumptions,
        )

    def _evidence_detail(
        self,
        corpus: CorrectionCorpus,
        locator: CorrectionEvidenceLocator,
        *,
        runtime_documents: Mapping[str, DocumentDetail],
    ) -> CorrectionEvidenceDetail:
        document = next(
            value
            for value in corpus.documents
            if value.document_id == locator.document_id
        )
        runtime = runtime_documents[locator.document_id]
        return CorrectionEvidenceDetail(
            evidence_id=locator.evidence_id,
            document_id=document.document_id,
            document_role=document.role,
            document_title=document.title,
            document_type=document.document_type,
            report_period=document.report_period,
            published_date=document.published_date,
            content_available=runtime.content_available,
            content_url=runtime.content_url,
            official_source_url=runtime.source_url,
            page_index=locator.page_index,
            page_number=locator.page_number,
            section_path=locator.section_path,
            block_id=locator.block_id,
            chunk_ids=locator.chunk_ids,
            bbox=tuple(
                CorrectionRectDetail.model_validate(value.model_dump())
                for value in locator.bbox
            ),
            quote=locator.quote,
        )


def _normalize_query(value: str) -> str:
    return " ".join(value.strip().split())


def _trace_id(**values: str | None) -> str:
    payload = json.dumps(
        values,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(payload).hexdigest()[:24]


def _capability_boundary() -> CorrectionCapabilityBoundaryDetail:
    return CorrectionCapabilityBoundaryDetail(
        correction_aware_temporal_rag=True,
        deterministic_field_router=True,
        server_owned_evidence_locators=True,
        future_documents_excluded_from_evidence=True,
        field_level_not_document_level=True,
        no_silent_merge=True,
        answer_model_enabled=False,
        arbitrary_table_extraction=False,
        production_approved=False,
    )


def _limitations(
    corpus: CorrectionCorpus,
    config: CorrectionResolutionConfig,
) -> tuple[str, ...]:
    return tuple(dict.fromkeys((*corpus.limitations, *config.limitations)))
