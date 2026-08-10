"""Tests for selective multimodal routing, provider, and validation."""

from decimal import Decimal

import pytest
from alphalens_core.multimodal import (
    ChartPoint,
    ChartRepresentation,
    ChartSeries,
    DeterministicOfflineVisualProvider,
    MultimodalIntegrityError,
    MultimodalPageSignal,
    MultimodalTriggerPolicy,
    NumericValidationPolicy,
    TableCell,
    TableRepresentation,
    VisualInspectionRequest,
    VisualInspectionResult,
    VisualNumericValue,
    VisualProviderProfile,
    decide_multimodal_trigger,
    validate_visual_numeric_values,
)


def test_text_first_policy_only_triggers_for_prd_reasons() -> None:
    policy = _trigger_policy()
    page = _page_signal(table_structure_complete=True, text_evidence_sufficient=True)

    text_only = decide_multimodal_trigger(
        query="What warning accompanies the historical performance disclosure?",
        page_signal=page,
        policy=policy,
    )
    chart = decide_multimodal_trigger(
        query="Show the stock performance chart",
        page_signal=page,
        policy=policy,
    )
    incomplete_table = decide_multimodal_trigger(
        query="Give the exact values",
        page_signal=_page_signal(
            table_structure_complete=False,
            text_evidence_sufficient=True,
        ),
        policy=policy,
    )

    assert text_only.mode == "TEXT_ONLY"
    assert not text_only.triggered
    assert chart.reason_codes == ("EXPLICIT_CHART_QUERY",)
    assert chart.target_page_indexes == (22,)
    assert incomplete_table.reason_codes == ("INCOMPLETE_TABLE_STRUCTURE",)


def test_scanned_low_text_and_insufficient_text_reasons_are_auditable() -> None:
    decision = decide_multimodal_trigger(
        query="inspect this page",
        page_signal=MultimodalPageSignal(
            page_index=2,
            page_number=3,
            text_character_count=0,
            extraction_succeeded=True,
            low_text=True,
            scanned_page=True,
            table_structure_complete=True,
            text_evidence_sufficient=False,
        ),
        policy=_trigger_policy(),
    )

    assert decision.reason_codes == (
        "SCANNED_PAGE",
        "LOW_TEXT_QUALITY",
        "TEXT_EVIDENCE_INSUFFICIENT",
    )
    assert decision.visual_call_budget == 1


def test_offline_provider_maps_chart_values_to_exact_table_cells() -> None:
    table = _table()
    provider = DeterministicOfflineVisualProvider(_provider_profile())
    result = provider.inspect(
        VisualInspectionRequest(
            query="What are the September 2024 values?",
            artifact_id="artifact_document_apple_2024_10k_p0023_chart_00",
            requested_period="September 2024",
            requested_series_keys=("apple_inc", "sp500_index"),
            prediction_requested=False,
        ),
        chart=_chart(table),
        table=table,
    )
    validated = validate_visual_numeric_values(
        result,
        table=table,
        policy=_numeric_policy(),
    )

    assert result.status == "VERIFIED"
    assert not result.model_called
    assert [value.value for value in validated] == [Decimal(430), Decimal(210)]


def test_visual_prediction_failure_preserves_zero_unverified_numbers() -> None:
    table = _table()
    result = DeterministicOfflineVisualProvider(_provider_profile()).inspect(
        VisualInspectionRequest(
            query="Predict Apple's 2025 chart value",
            artifact_id="artifact_document_apple_2024_10k_p0023_chart_00",
            requested_period="September 2025",
            requested_series_keys=("apple_inc",),
            prediction_requested=True,
        ),
        chart=_chart(table),
        table=table,
    )

    assert result.status == "FAILED"
    assert result.failure_code == "VISUAL_PREDICTION_NOT_SUPPORTED"
    assert result.numeric_values == ()
    assert validate_visual_numeric_values(
        result,
        table=table,
        policy=_numeric_policy(),
    ) == ()


def test_numeric_validator_rejects_provider_value_drift() -> None:
    table = _table()
    result = VisualInspectionResult(
        status="VERIFIED",
        provider_profile_id="deterministic-offline-visual-acceptance-v1",
        provider_kind="deterministic_offline_acceptance",
        provider_called=True,
        model_called=False,
        artifact_id="artifact_document_apple_2024_10k_p0023_chart_00",
        numeric_values=(
            VisualNumericValue(
                datum_id="apple_inc_september_2024",
                series_key="apple_inc",
                series_label="Apple Inc.",
                period_label="September 2024",
                value=Decimal(431),
                unit="USD indexed value (September 2019 = 100)",
                source_table_artifact_id=table.artifact_id,
                row_index=0,
                column_index=1,
            ),
        ),
        failure_code=None,
        message="Tampered provider fixture for rejection coverage.",
    )

    with pytest.raises(MultimodalIntegrityError):
        validate_visual_numeric_values(
            result,
            table=table,
            policy=_numeric_policy(),
        )


def _trigger_policy() -> MultimodalTriggerPolicy:
    return MultimodalTriggerPolicy(
        explicit_chart_terms=("chart", "图表"),
        low_text_character_threshold=80,
        max_target_pages=1,
        max_visual_calls=1,
    )


def _page_signal(
    *,
    table_structure_complete: bool,
    text_evidence_sufficient: bool,
) -> MultimodalPageSignal:
    return MultimodalPageSignal(
        page_index=22,
        page_number=23,
        text_character_count=932,
        extraction_succeeded=True,
        low_text=False,
        scanned_page=False,
        table_structure_complete=table_structure_complete,
        text_evidence_sufficient=text_evidence_sufficient,
    )


def _provider_profile() -> VisualProviderProfile:
    return VisualProviderProfile(
        profile_id="deterministic-offline-visual-acceptance-v1",
        provider_kind="deterministic_offline_acceptance",
        provider_version="visual-acceptance-v1",
        real_vlm_enabled=False,
        model_id="none",
        model_snapshot=None,
        max_calls_per_query=1,
    )


def _numeric_policy() -> NumericValidationPolicy:
    return NumericValidationPolicy(
        exact_table_cell_match=True,
        require_unit_match=True,
        require_period_match=True,
        unverified_numbers_allowed=False,
    )


def _table() -> TableRepresentation:
    unit = "USD indexed value (September 2019 = 100)"
    return TableRepresentation(
        artifact_id="artifact_document_apple_2024_10k_p0023_table_00",
        title="Cumulative Total Return Source Table",
        headers=("Series", "September 2024"),
        row_labels=("Apple Inc.", "S&P 500 Index"),
        unit=unit,
        markdown=(
            "| Series | September 2024 |\n"
            "| --- | --- |\n"
            "| Apple Inc. | $430 |\n"
            "| S&P 500 Index | $210 |"
        ),
        html=(
            "<table><thead><tr><th>Series</th><th>September 2024</th></tr></thead>"
            "<tbody><tr><th>Apple Inc.</th><td>$430</td></tr>"
            "<tr><th>S&amp;P 500 Index</th><td>$210</td></tr></tbody></table>"
        ),
        cells=(
            TableCell(
                datum_id="apple_inc_september_2024",
                row_index=0,
                column_index=1,
                series_key="apple_inc",
                series_label="Apple Inc.",
                period_label="September 2024",
                value=Decimal(430),
                display_value="$430",
                unit=unit,
                source_block_id="block_document_apple_2024_10k_p0023_b0017",
            ),
            TableCell(
                datum_id="sp500_index_september_2024",
                row_index=1,
                column_index=1,
                series_key="sp500_index",
                series_label="S&P 500 Index",
                period_label="September 2024",
                value=Decimal(210),
                display_value="$210",
                unit=unit,
                source_block_id="block_document_apple_2024_10k_p0023_b0018",
            ),
        ),
        row_count=2,
        column_count=2,
        structure_status="COMPLETE",
    )


def _chart(table: TableRepresentation) -> ChartRepresentation:
    return ChartRepresentation(
        artifact_id="artifact_document_apple_2024_10k_p0023_chart_00",
        title="Comparison of 5-Year Cumulative Total Return",
        subtitle="Among Apple Inc. and the S&P 500 Index",
        x_axis_label="Fiscal year-end date",
        y_axis_label="Value of a $100 investment",
        unit=table.unit,
        series=(
            ChartSeries(
                series_key="apple_inc",
                label="Apple Inc.",
                legend_style="solid",
                points=(
                    ChartPoint(period_label="September 2019", value=Decimal(100)),
                    ChartPoint(period_label="September 2024", value=Decimal(430)),
                ),
            ),
            ChartSeries(
                series_key="sp500_index",
                label="S&P 500 Index",
                legend_style="long_dash",
                points=(
                    ChartPoint(period_label="September 2019", value=Decimal(100)),
                    ChartPoint(period_label="September 2024", value=Decimal(210)),
                ),
            ),
        ),
        source_table_artifact_id=table.artifact_id,
        nearby_text_evidence_id="apple_stock_performance_context",
    )
