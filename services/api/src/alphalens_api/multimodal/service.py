# ruff: noqa: RUF001
"""Bounded text-first selective multimodal Evidence service."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from alphalens_core.multimodal import (
    DeterministicOfflineVisualProvider,
    MultimodalArtifactSet,
    MultimodalError,
    MultimodalIntegrityError,
    MultimodalPageSignal,
    SelectiveMultimodalConfig,
    StoredVisualAsset,
    VisualArtifact,
    VisualAssetStore,
    VisualAssetStoreError,
    VisualInspectionRequest,
    decide_multimodal_trigger,
    load_multimodal_artifact_set,
    load_multimodal_config,
    validate_visual_numeric_values,
)
from alphalens_eval import (
    MultimodalEvalError,
    MultimodalEvalIntegrityError,
    load_multimodal_eval_dataset,
    load_multimodal_eval_report,
    validate_multimodal_eval_report,
)

from alphalens_api.documents.service import (
    DocumentNotFoundError,
    DocumentService,
)
from alphalens_api.multimodal.schemas import (
    MultimodalArtifactDetail,
    MultimodalCapabilityBoundaryDetail,
    MultimodalChartDetail,
    MultimodalChartPointDetail,
    MultimodalChartSeriesDetail,
    MultimodalDocumentDetail,
    MultimodalEvalAggregateDetail,
    MultimodalEvaluationFoundationDetail,
    MultimodalInspectionDetail,
    MultimodalPageSignalDetail,
    MultimodalProviderDetail,
    MultimodalQueryRequest,
    MultimodalQueryResponse,
    MultimodalRectDetail,
    MultimodalRoutingDetail,
    MultimodalTableCellDetail,
    MultimodalTableDetail,
    MultimodalTextEvidenceDetail,
    MultimodalVisualNumericDetail,
)


class MultimodalApiError(RuntimeError):
    """Stable public failure for M20 query, asset, or Eval drift."""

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


class MultimodalRangeError(ValueError):
    """Raised when a PNG byte range cannot be served."""

    def __init__(self, code: str, message: str, *, total_size: int) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.total_size = total_size


@dataclass(frozen=True)
class MultimodalContentStream:
    """Resolved immutable PNG response and lazy byte iterator."""

    status_code: int
    body: Iterator[bytes]
    content_length: int
    total_size: int
    range_start: int
    range_end: int
    asset_sha256: str
    artifact_id: str


@dataclass(frozen=True)
class _Foundation:
    artifact_set: MultimodalArtifactSet
    config: SelectiveMultimodalConfig


class SelectiveMultimodalService:
    """Expose one audited page without broad visual search or arbitrary VQA."""

    def __init__(
        self,
        *,
        artifact_set_path: Path,
        config_path: Path,
        eval_dataset_path: Path,
        eval_report_path: Path,
        visual_asset_store: VisualAssetStore,
        document_service: DocumentService,
        api_prefix: str,
    ) -> None:
        self._artifact_set_path = artifact_set_path
        self._config_path = config_path
        self._eval_dataset_path = eval_dataset_path
        self._eval_report_path = eval_report_path
        self._visual_asset_store = visual_asset_store
        self._document_service = document_service
        self._api_prefix = api_prefix.rstrip("/")

    def query(self, request: MultimodalQueryRequest) -> MultimodalQueryResponse:
        """Run text-first routing, at most one provider call, and validation."""

        foundation = self._load_foundation()
        artifact_set = foundation.artifact_set
        config = foundation.config
        page_signal = _query_page_signal(request, artifact_set=artifact_set)
        decision = decide_multimodal_trigger(
            query=request.query,
            page_signal=page_signal,
            policy=config.trigger_policy,
        )
        artifacts = tuple(self._artifact_detail(value) for value in artifact_set.artifacts)
        chart_artifact = next(
            value for value in artifact_set.artifacts if value.artifact_type == "chart"
        )
        chart_available = next(
            value.content_available
            for value in artifacts
            if value.artifact_id == chart_artifact.artifact_id
        )
        requested_period = _route_period(request, artifact_set=artifact_set)
        requested_series_keys = _route_series_keys(
            request,
            artifact_set=artifact_set,
        )
        prediction_requested = _prediction_requested(request)
        visual_call_count = 0

        if not decision.triggered:
            response_status = "TEXT_ONLY"
            message = "文本 Evidence 已足以回答该披露说明，未调用视觉 Provider。"
            inspection = MultimodalInspectionDetail(
                status="NOT_CALLED",
                provider_called=False,
                model_called=False,
                artifact_id=None,
                requested_period=None,
                requested_series_keys=(),
                failure_code=None,
                message="Text-first policy retained the trusted text Evidence path.",
                numeric_values=(),
                exact_table_cell_validation=True,
            )
        elif not chart_available:
            response_status = "FAILED"
            message = (
                "目标图表制品不可用；系统保留文本 Evidence 与原始 PDF，"
                "且不输出预测或核验结果数字。"
            )
            inspection = MultimodalInspectionDetail(
                status="FAILED",
                provider_called=False,
                model_called=False,
                artifact_id=chart_artifact.artifact_id,
                requested_period=requested_period,
                requested_series_keys=requested_series_keys,
                failure_code="VISUAL_ARTIFACT_UNAVAILABLE",
                message="The immutable chart PNG is unavailable; no provider was called.",
                numeric_values=(),
                exact_table_cell_validation=True,
            )
        else:
            visual_call_count = 1
            provider = DeterministicOfflineVisualProvider(config.provider)
            result = provider.inspect(
                VisualInspectionRequest(
                    query=request.query,
                    artifact_id=chart_artifact.artifact_id,
                    requested_period=requested_period,
                    requested_series_keys=requested_series_keys,
                    prediction_requested=prediction_requested,
                ),
                chart=artifact_set.chart,
                table=artifact_set.table,
            )
            try:
                validated = validate_visual_numeric_values(
                    result,
                    table=artifact_set.table,
                    policy=config.numeric_validation,
                )
            except MultimodalIntegrityError as error:
                raise MultimodalApiError(
                    code="multimodal_numeric_integrity_error",
                    public_message="视觉结果未通过权威表格单元格校验。",
                    status_code=500,
                ) from error
            response_status = result.status
            message = (
                "目标图表数值已逐项映射到同页权威表格单元格。"
                if result.status == "VERIFIED"
                else (
                    "视觉请求无法被权威表格验证；系统保留文本、原始页与历史"
                    "来源表，但不输出预测或核验结果数字。"
                )
            )
            inspection = MultimodalInspectionDetail(
                status=result.status,
                provider_called=result.provider_called,
                model_called=result.model_called,
                artifact_id=result.artifact_id,
                requested_period=requested_period,
                requested_series_keys=requested_series_keys,
                failure_code=result.failure_code,
                message=result.message,
                numeric_values=tuple(
                    MultimodalVisualNumericDetail(**value.model_dump()) for value in validated
                ),
                exact_table_cell_validation=True,
            )

        document = self._document_detail(artifact_set)
        return MultimodalQueryResponse(
            schema_version="1.0",
            trace_id=_trace_id(
                request=request,
                page_signal=page_signal,
                artifact_set=artifact_set,
                config=config,
            ),
            status=response_status,
            message=message,
            routing=MultimodalRoutingDetail(
                mode=decision.mode,
                triggered=decision.triggered,
                reason_codes=decision.reason_codes,
                target_page_indexes=decision.target_page_indexes,
                page_signal=MultimodalPageSignalDetail(**page_signal.model_dump()),
                visual_call_budget=decision.visual_call_budget,
                visual_call_count=visual_call_count,
                deterministic=True,
            ),
            document=document,
            artifacts=artifacts,
            table=_table_detail(artifact_set),
            chart=_chart_detail(artifact_set),
            text_evidence=tuple(
                MultimodalTextEvidenceDetail(
                    evidence_id=value.evidence_id,
                    document_id=value.document_id,
                    page_index=value.page_index,
                    page_number=value.page_number,
                    block_id=value.block_id,
                    section_path=value.section_path,
                    bbox=tuple(_rect_detail(rect) for rect in value.bbox),
                    quote=value.quote,
                )
                for value in artifact_set.text_evidence
            ),
            provider=MultimodalProviderDetail(**config.provider.model_dump()),
            inspection=inspection,
            capability_boundary=_capability_boundary(),
            limitations=_limitations(artifact_set),
        )

    def open_artifact_content(
        self,
        artifact_id: str,
        range_header: str | None,
    ) -> MultimodalContentStream:
        """Resolve a full or single-range immutable PNG response."""

        artifact_set = self._load_foundation().artifact_set
        artifact = next(
            (value for value in artifact_set.artifacts if value.artifact_id == artifact_id),
            None,
        )
        if artifact is None:
            raise MultimodalApiError(
                code="multimodal_artifact_not_found",
                public_message="该视觉制品不属于受信任的 M20 ArtifactSet。",
                status_code=404,
            )
        try:
            stored = self._visual_asset_store.stat(artifact.object_key)
        except VisualAssetStoreError as error:
            raise MultimodalApiError(
                code="multimodal_artifact_store_error",
                public_message="视觉制品存储当前无法验证。",
                status_code=500,
            ) from error
        if stored is None:
            raise MultimodalApiError(
                code="multimodal_artifact_unavailable",
                public_message="视觉制品元数据存在，但不可变 PNG 尚不可用。",
                status_code=409,
            )
        _validate_stored_asset(artifact, stored)
        requested_range = _parse_single_byte_range(
            range_header,
            total_size=stored.size_bytes,
        )
        if requested_range is None:
            start = 0
            end = stored.size_bytes - 1
            status_code = 200
        else:
            start, end = requested_range
            status_code = 206
        content_length = end - start + 1
        return MultimodalContentStream(
            status_code=status_code,
            body=self._visual_asset_store.iter_bytes(
                artifact.object_key,
                offset=start,
                length=content_length,
            ),
            content_length=content_length,
            total_size=stored.size_bytes,
            range_start=start,
            range_end=end,
            asset_sha256=stored.asset_sha256,
            artifact_id=artifact.artifact_id,
        )

    def get_evaluation_foundation(self) -> MultimodalEvaluationFoundationDetail:
        """Return the reproduced committed M20 Eval projection."""

        foundation = self._load_foundation()
        try:
            dataset = load_multimodal_eval_dataset(self._eval_dataset_path)
            report = load_multimodal_eval_report(self._eval_report_path)
            validate_multimodal_eval_report(
                report,
                dataset=dataset,
                artifact_set=foundation.artifact_set,
                config=foundation.config,
            )
        except (MultimodalEvalError, MultimodalEvalIntegrityError) as error:
            raise MultimodalApiError(
                code="multimodal_eval_integrity_error",
                public_message="M20 Eval 制品无法从冻结输入复现。",
                status_code=500,
            ) from error
        return MultimodalEvaluationFoundationDetail(
            status=report.status,
            artifact_set_id=foundation.artifact_set.artifact_set_id,
            artifact_set_version=foundation.artifact_set.artifact_set_version,
            artifact_set_fingerprint=foundation.artifact_set.fingerprint,
            config_version=foundation.config.config_version,
            config_fingerprint=foundation.config.fingerprint,
            renderer_fingerprint=foundation.config.renderer.fingerprint,
            dataset_version=dataset.dataset_version,
            dataset_fingerprint=dataset.fingerprint,
            report_version=report.report_version,
            report_fingerprint=report.fingerprint,
            run_id=report.run_id,
            executed_on=report.executed_on,
            document_count=1,
            artifact_count=len(foundation.artifact_set.artifacts),
            target_page_indexes=(foundation.artifact_set.page_signal.page_index,),
            aggregate=MultimodalEvalAggregateDetail(**report.aggregate.model_dump()),
            real_source_page_evaluated=report.real_source_page_evaluated,
            exact_table_cell_validation_checked=(report.exact_table_cell_validation_checked),
            text_first_fallback_checked=report.text_first_fallback_checked,
            real_vlm_enabled=report.real_vlm_enabled,
            answer_model_enabled=report.answer_model_enabled,
            final_test_claimable=report.final_test_claimable,
            production_approved=report.production_approved,
            limitations=report.limitations,
        )

    def _load_foundation(self) -> _Foundation:
        try:
            artifact_set = load_multimodal_artifact_set(self._artifact_set_path)
            config = load_multimodal_config(self._config_path)
        except (MultimodalError, OSError) as error:
            raise MultimodalApiError(
                code="multimodal_foundation_integrity_error",
                public_message="M20 ArtifactSet 或配置无法验证。",
                status_code=500,
            ) from error
        if (
            artifact_set.config_version != config.config_version
            or artifact_set.config_fingerprint != config.fingerprint
            or artifact_set.renderer_fingerprint != config.renderer.fingerprint
        ):
            raise MultimodalApiError(
                code="multimodal_foundation_identity_drift",
                public_message="M20 ArtifactSet 与配置身份不一致。",
                status_code=500,
            )
        return _Foundation(artifact_set=artifact_set, config=config)

    def _artifact_detail(self, artifact: VisualArtifact) -> MultimodalArtifactDetail:
        try:
            stored = self._visual_asset_store.stat(artifact.object_key)
        except VisualAssetStoreError as error:
            raise MultimodalApiError(
                code="multimodal_artifact_store_error",
                public_message="视觉制品存储当前无法验证。",
                status_code=500,
            ) from error
        if stored is not None:
            _validate_stored_asset(artifact, stored)
        return MultimodalArtifactDetail(
            artifact_id=artifact.artifact_id,
            artifact_type=artifact.artifact_type,
            title=artifact.title,
            page_index=artifact.page_index,
            page_number=artifact.page_number,
            section_path=artifact.section_path,
            bbox=_rect_detail(artifact.bbox),
            source_block_ids=artifact.source_block_ids,
            asset_hash=f"sha256:{artifact.asset_sha256}",
            asset_size_bytes=artifact.asset_size_bytes,
            width_px=artifact.width_px,
            height_px=artifact.height_px,
            content_available=stored is not None,
            content_url=(f"{self._api_prefix}/multimodal/artifacts/{artifact.artifact_id}/content"),
            verification_status=artifact.verification_status,
        )

    def _document_detail(
        self,
        artifact_set: MultimodalArtifactSet,
    ) -> MultimodalDocumentDetail:
        try:
            document = self._document_service.get_document(artifact_set.document.document_id)
        except DocumentNotFoundError as error:
            raise MultimodalApiError(
                code="multimodal_document_not_found",
                public_message="M20 文档不在受信任 Manifest 目录中。",
                status_code=500,
            ) from error
        if document.source_hash != f"sha256:{artifact_set.document.source_sha256}":
            raise MultimodalApiError(
                code="multimodal_document_identity_drift",
                public_message="M20 文档 Manifest 与 ArtifactSet 身份不一致。",
                status_code=500,
            )
        return MultimodalDocumentDetail(
            document_id=document.document_id,
            company_code=document.company_code,
            company_name=document.company_name,
            title=document.title,
            document_type=document.document_type,
            report_period=artifact_set.document.report_period,
            published_date=document.published_date,
            source_hash=document.source_hash,
            document_ir_hash=f"sha256:{artifact_set.document.document_ir_sha256}",
            content_available=document.content_available,
            content_url=document.content_url,
            official_source_url=document.source_url,
        )


def _query_page_signal(
    request: MultimodalQueryRequest,
    *,
    artifact_set: MultimodalArtifactSet,
) -> MultimodalPageSignal:
    numeric_requested = bool(
        request.requested_period
        or request.requested_series_keys
        or _prediction_requested(request)
        or re.search(
            r"\b(value|values|exact|number|numbers)\b|多少|数值|具体值|精确值",
            request.query,
            flags=re.IGNORECASE,
        )
    )
    return artifact_set.page_signal.model_copy(
        update={"table_structure_complete": not numeric_requested}
    )


def _route_period(
    request: MultimodalQueryRequest,
    *,
    artifact_set: MultimodalArtifactSet,
) -> str:
    if request.requested_period is not None:
        return request.requested_period
    periods = tuple(value.period_label for value in artifact_set.chart.series[0].points)
    for period in reversed(periods):
        if period.casefold() in request.query.casefold():
            return period
        year = period.rsplit(" ", maxsplit=1)[-1]
        if re.search(rf"(?<!\d){re.escape(year)}(?!\d)", request.query):
            return period
    year_match = re.search(r"(?<!\d)(20\d{2})(?!\d)", request.query)
    if year_match is not None:
        return f"September {year_match.group(1)}"
    return periods[-1]


def _route_series_keys(
    request: MultimodalQueryRequest,
    *,
    artifact_set: MultimodalArtifactSet,
) -> tuple[str, ...]:
    if request.requested_series_keys:
        return request.requested_series_keys
    normalized = request.query.casefold()
    aliases = (
        ("apple_inc", ("apple", "苹果")),
        ("sp500_index", ("s&p", "s&p 500", "标普")),
        (
            "dow_jones_us_technology_supersector_index",
            ("dow jones", "technology index", "科技指数", "道琼斯"),
        ),
    )
    routed = tuple(
        series_key for series_key, terms in aliases if any(term in normalized for term in terms)
    )
    if routed:
        return routed
    return tuple(value.series_key for value in artifact_set.chart.series)


def _prediction_requested(request: MultimodalQueryRequest) -> bool:
    return request.prediction_requested or bool(
        re.search(r"\b(predict|prediction|forecast)\b|预测|预估", request.query, re.I)
    )


def _table_detail(artifact_set: MultimodalArtifactSet) -> MultimodalTableDetail:
    table = artifact_set.table
    return MultimodalTableDetail(
        artifact_id=table.artifact_id,
        title=table.title,
        headers=table.headers,
        row_labels=table.row_labels,
        unit=table.unit,
        markdown=table.markdown,
        html=table.html,
        cells=tuple(MultimodalTableCellDetail(**value.model_dump()) for value in table.cells),
        row_count=table.row_count,
        column_count=table.column_count,
        structure_status=table.structure_status,
    )


def _chart_detail(artifact_set: MultimodalArtifactSet) -> MultimodalChartDetail:
    chart = artifact_set.chart
    return MultimodalChartDetail(
        artifact_id=chart.artifact_id,
        title=chart.title,
        subtitle=chart.subtitle,
        x_axis_label=chart.x_axis_label,
        y_axis_label=chart.y_axis_label,
        unit=chart.unit,
        series=tuple(
            MultimodalChartSeriesDetail(
                series_key=value.series_key,
                label=value.label,
                legend_style=value.legend_style,
                points=tuple(
                    MultimodalChartPointDetail(
                        period_label=point.period_label,
                        value=point.value,
                    )
                    for point in value.points
                ),
            )
            for value in chart.series
        ),
        source_table_artifact_id=chart.source_table_artifact_id,
        nearby_text_evidence_id=chart.nearby_text_evidence_id,
    )


def _rect_detail(value: object) -> MultimodalRectDetail:
    return MultimodalRectDetail.model_validate(value, from_attributes=True)


def _validate_stored_asset(
    artifact: VisualArtifact,
    stored: StoredVisualAsset,
) -> None:
    if (
        stored.object_key != artifact.object_key
        or stored.artifact_id != artifact.artifact_id
        or stored.document_id != artifact.document_id
        or stored.source_sha256 != artifact.source_sha256
        or stored.document_ir_sha256 != artifact.document_ir_sha256
        or stored.renderer_fingerprint != artifact.renderer_fingerprint
        or stored.asset_sha256 != artifact.asset_sha256
        or stored.size_bytes != artifact.asset_size_bytes
        or stored.width_px != artifact.width_px
        or stored.height_px != artifact.height_px
        or stored.content_type != artifact.media_type
    ):
        raise MultimodalApiError(
            code="multimodal_artifact_identity_drift",
            public_message="视觉制品存储元数据与冻结 ArtifactSet 不一致。",
            status_code=500,
        )


def _capability_boundary() -> MultimodalCapabilityBoundaryDetail:
    return MultimodalCapabilityBoundaryDetail(
        text_first_selective_multimodal=True,
        one_target_page_max=True,
        one_visual_call_max=True,
        server_owned_artifact_identity=True,
        exact_table_cell_numeric_validation=True,
        text_fallback_preserved=True,
        real_vlm_enabled=False,
        answer_model_enabled=False,
        visual_vector_index_enabled=False,
        arbitrary_visual_qa=False,
        production_approved=False,
    )


def _limitations(artifact_set: MultimodalArtifactSet) -> tuple[str, ...]:
    return (
        *artifact_set.limitations,
        "Only one audited Apple filing page is available in the M20 product slice.",
        "Visual values are returned only when they exactly match the accepted table.",
    )


def _trace_id(
    *,
    request: MultimodalQueryRequest,
    page_signal: MultimodalPageSignal,
    artifact_set: MultimodalArtifactSet,
    config: SelectiveMultimodalConfig,
) -> str:
    payload = json.dumps(
        {
            "request": request.model_dump(mode="json"),
            "page_signal": page_signal.model_dump(mode="json"),
            "artifact_set_fingerprint": artifact_set.fingerprint,
            "config_fingerprint": config.fingerprint,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


def _parse_single_byte_range(
    range_header: str | None,
    *,
    total_size: int,
) -> tuple[int, int] | None:
    if range_header is None:
        return None
    value = range_header.strip()
    if not value.lower().startswith("bytes="):
        raise MultimodalRangeError(
            "multimodal_range_unit_invalid",
            "Only byte ranges are supported.",
            total_size=total_size,
        )
    specification = value[6:].strip()
    if not specification or "," in specification or specification.count("-") != 1:
        raise MultimodalRangeError(
            "multimodal_range_invalid",
            "Exactly one well-formed byte range is supported.",
            total_size=total_size,
        )
    start_raw, end_raw = specification.split("-", maxsplit=1)
    if not start_raw:
        suffix_length = _parse_non_negative_integer(
            end_raw,
            total_size=total_size,
        )
        if suffix_length == 0:
            raise MultimodalRangeError(
                "multimodal_range_unsatisfiable",
                "A suffix range must request at least one byte.",
                total_size=total_size,
            )
        length = min(suffix_length, total_size)
        return total_size - length, total_size - 1
    start = _parse_non_negative_integer(start_raw, total_size=total_size)
    if start >= total_size:
        raise MultimodalRangeError(
            "multimodal_range_unsatisfiable",
            "The byte range starts beyond the PNG length.",
            total_size=total_size,
        )
    if not end_raw:
        return start, total_size - 1
    end = _parse_non_negative_integer(end_raw, total_size=total_size)
    if end < start:
        raise MultimodalRangeError(
            "multimodal_range_invalid",
            "The byte range end precedes its start.",
            total_size=total_size,
        )
    return start, min(end, total_size - 1)


def _parse_non_negative_integer(value: str, *, total_size: int) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise MultimodalRangeError(
            "multimodal_range_invalid",
            "The byte range contains a non-integer value.",
            total_size=total_size,
        ) from error
    if parsed < 0:
        raise MultimodalRangeError(
            "multimodal_range_invalid",
            "Byte range values must be non-negative.",
            total_size=total_size,
        )
    return parsed
