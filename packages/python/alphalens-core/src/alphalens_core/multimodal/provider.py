"""Provider adapter boundary for bounded visual inspection."""

from __future__ import annotations

from typing import Protocol

from alphalens_core.multimodal.models import (
    ChartRepresentation,
    TableRepresentation,
    VisualInspectionRequest,
    VisualInspectionResult,
    VisualNumericValue,
    VisualProviderProfile,
)


class VisualInspectionProvider(Protocol):
    """Optional provider-neutral interface for one targeted Artifact."""

    @property
    def profile(self) -> VisualProviderProfile:
        """Return the immutable provider identity."""

        ...

    def inspect(
        self,
        request: VisualInspectionRequest,
        *,
        chart: ChartRepresentation,
        table: TableRepresentation,
    ) -> VisualInspectionResult:
        """Inspect one already-located chart without choosing pages or URLs."""

        ...


class DeterministicOfflineVisualProvider:
    """Offline acceptance provider; it never calls or impersonates a real VLM."""

    def __init__(self, profile: VisualProviderProfile) -> None:
        self._profile = profile

    @property
    def profile(self) -> VisualProviderProfile:
        return self._profile

    def inspect(
        self,
        request: VisualInspectionRequest,
        *,
        chart: ChartRepresentation,
        table: TableRepresentation,
    ) -> VisualInspectionResult:
        if request.artifact_id != chart.artifact_id:
            return self._failure(
                request,
                code="VISUAL_ARTIFACT_IDENTITY_MISMATCH",
                message="目标图表身份与服务端已验证 Artifact 不一致。",
            )
        if request.prediction_requested:
            return self._failure(
                request,
                code="VISUAL_PREDICTION_NOT_SUPPORTED",
                message="图表只包含历史披露值, 系统不会从图像生成未来预测数字。",
            )

        cells = {(cell.series_key, cell.period_label): cell for cell in table.cells}
        values: list[VisualNumericValue] = []
        for series_key in request.requested_series_keys:
            cell = cells.get((series_key, request.requested_period))
            if cell is None:
                return self._failure(
                    request,
                    code="VISUAL_TARGET_VALUE_NOT_VERIFIABLE",
                    message="目标期间或系列无法映射到服务端接受的表格单元格。",
                )
            values.append(
                VisualNumericValue(
                    datum_id=cell.datum_id,
                    series_key=cell.series_key,
                    series_label=cell.series_label,
                    period_label=cell.period_label,
                    value=cell.value,
                    unit=cell.unit,
                    source_table_artifact_id=table.artifact_id,
                    row_index=cell.row_index,
                    column_index=cell.column_index,
                )
            )
        return VisualInspectionResult(
            status="VERIFIED",
            provider_profile_id=self.profile.profile_id,
            provider_kind=self.profile.provider_kind,
            provider_called=True,
            model_called=False,
            artifact_id=request.artifact_id,
            numeric_values=tuple(values),
            failure_code=None,
            message=(
                "离线验收 Provider 已将图表目标映射到同页的受信任表格单元格; 未调用真实视觉模型。"
            ),
        )

    def _failure(
        self,
        request: VisualInspectionRequest,
        *,
        code: str,
        message: str,
    ) -> VisualInspectionResult:
        return VisualInspectionResult(
            status="FAILED",
            provider_profile_id=self.profile.profile_id,
            provider_kind=self.profile.provider_kind,
            provider_called=True,
            model_called=False,
            artifact_id=request.artifact_id,
            numeric_values=(),
            failure_code=code,
            message=message,
        )
