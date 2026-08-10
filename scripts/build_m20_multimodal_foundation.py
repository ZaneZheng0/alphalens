"""Build the real Apple page/table/chart M20 ArtifactSet and PNG assets."""

from __future__ import annotations

import argparse
import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

from alphalens_core.documents import (
    DocumentManifestCatalog,
    NormalizedRect,
    canonical_document_ir_bytes,
    document_ir_sha256,
    parse_document_ir_bytes,
)
from alphalens_core.multimodal import (
    ChartPoint,
    ChartRepresentation,
    ChartSeries,
    LocalVisualAssetStore,
    MinioVisualAssetStore,
    MultimodalArtifactSet,
    MultimodalDocument,
    MultimodalPageSignal,
    MultimodalTextEvidence,
    TableCell,
    TableRepresentation,
    VisualArtifact,
    VisualAssetStore,
    canonical_multimodal_artifact_set_bytes,
    load_multimodal_config,
    multimodal_artifact_set_sha256,
)
from alphalens_worker.multimodal import TargetedRenderSpec, TargetedVisualRenderer

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_FILE = "apple-2024-10k.fixture.json"
CONFIG_PATH = ROOT / "configs/multimodal/selective-multimodal-evidence-v1.json"
OUTPUT_PATH = ROOT / "data/corpora/apple-stock-performance-multimodal-v1.json"
PAGE_INDEX = 22

PERIODS = (
    "September 2019",
    "September 2020",
    "September 2021",
    "September 2022",
    "September 2023",
    "September 2024",
)
type LegendStyle = Literal["solid", "long_dash", "short_dash"]
type SeriesSpec = tuple[str, str, LegendStyle, tuple[int, ...], str]

SERIES: tuple[SeriesSpec, ...] = (
    (
        "apple_inc",
        "Apple Inc.",
        "solid",
        (100, 207, 273, 281, 322, 430),
        "block_document_apple_2024_10k_p0023_b0017",
    ),
    (
        "sp500_index",
        "S&P 500 Index",
        "long_dash",
        (100, 113, 156, 131, 155, 210),
        "block_document_apple_2024_10k_p0023_b0018",
    ),
    (
        "dow_jones_us_technology_supersector_index",
        "Dow Jones U.S. Technology Supersector Index",
        "short_dash",
        (100, 146, 216, 156, 215, 322),
        "block_document_apple_2024_10k_p0023_b0019",
    ),
)
UNIT = "USD indexed value (September 2019 = 100)"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--store",
        choices=("local", "minio", "both"),
        default="local",
    )
    args = parser.parse_args()

    config = load_multimodal_config(CONFIG_PATH)
    catalog = DocumentManifestCatalog(ROOT / "data/manifests")
    manifest = catalog.load_manifest(MANIFEST_FILE)
    document = manifest.document
    source_pdf = (
        ROOT
        / "data/raw/documents"
        / document.document_id
        / "source"
        / f"{document.source.expected_sha256}.pdf"
    )
    document_ir_path = _only_payload(
        ROOT / "data/raw/documents" / document.document_id / "derived/document-ir"
    )
    document_ir_payload = document_ir_path.read_bytes()
    document_ir = parse_document_ir_bytes(document_ir_payload)
    if canonical_document_ir_bytes(document_ir) != document_ir_payload:
        raise AssertionError("Apple DocumentIR is not canonical")
    document_ir_hash = document_ir_sha256(document_ir_payload)
    if (
        document_ir.document_id != document.document_id
        or document_ir.source_hash != document.source.expected_sha256
        or len(document_ir.pages) <= PAGE_INDEX
    ):
        raise AssertionError("Apple source, Manifest, and DocumentIR identities drifted")
    page = document_ir.pages[PAGE_INDEX]

    stores = _stores(args.store)
    artifacts_by_store: list[tuple[VisualArtifact, ...]] = []
    for store in stores:
        renderer = TargetedVisualRenderer(config=config, store=store)
        rendered = tuple(
            renderer.render(
                pdf_path=source_pdf,
                document_id=document.document_id,
                source_sha256=document.source.expected_sha256,
                document_ir_sha256=document_ir_hash,
                spec=spec,
            )
            for spec in _render_specs(document_ir.parse_quality)
        )
        artifacts_by_store.append(tuple(result.artifact for result in rendered))
        print(
            json.dumps(
                {
                    "store": type(store).__name__,
                    "created": [result.created for result in rendered],
                    "object_keys": [result.artifact.object_key for result in rendered],
                },
                ensure_ascii=False,
                sort_keys=True,
            )
        )
    artifacts = artifacts_by_store[0]
    if any(values != artifacts for values in artifacts_by_store[1:]):
        raise AssertionError("local and MinIO visual Artifact metadata diverged")

    table = _table(artifacts)
    chart = _chart(artifacts, table)
    artifact_set = MultimodalArtifactSet(
        schema_version="1.0",
        artifact_set_id="apple_stock_performance_multimodal",
        artifact_set_version="apple_stock_performance_multimodal_v1",
        frozen_on=date(2026, 8, 5),
        document=MultimodalDocument(
            manifest_file_name=MANIFEST_FILE,
            document_id=document.document_id,
            company_code=document.company_code,
            company_name=document.company_name,
            title=document.title,
            document_type=document.document_type,
            published_date=document.published_date,
            report_period=document.report_period or "2024-FY",
            source_sha256=document.source.expected_sha256,
            document_ir_sha256=document_ir_hash,
        ),
        config_version=config.config_version,
        config_fingerprint=config.fingerprint,
        renderer_fingerprint=config.renderer.fingerprint,
        page_signal=MultimodalPageSignal(
            page_index=PAGE_INDEX,
            page_number=PAGE_INDEX + 1,
            text_character_count=page.quality.text_character_count,
            extraction_succeeded=page.quality.extraction_succeeded,
            low_text=page.quality.low_text,
            scanned_page=False,
            table_structure_complete=False,
            text_evidence_sufficient=True,
        ),
        artifacts=artifacts,
        table=table,
        chart=chart,
        text_evidence=_text_evidence(),
        answer_model_enabled=False,
        real_vlm_enabled=False,
        production_approved=False,
        limitations=(
            "M20 covers one real Apple filing page and does not claim arbitrary chart extraction.",
            "The deterministic offline provider is an acceptance fixture, not a real VLM call.",
            "Chart numbers are accepted only after exact mapping to the filing's table cells.",
            "Visual assets are rendered only for the selected page and are not globally indexed.",
        ),
    )
    payload = canonical_multimodal_artifact_set_bytes(artifact_set)
    if args.write:
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_bytes(payload)
    print(
        json.dumps(
            {
                "status": "M20_MULTIMODAL_ARTIFACT_SET_BUILT",
                "output": str(OUTPUT_PATH.relative_to(ROOT)),
                "artifact_set_fingerprint": artifact_set.fingerprint,
                "artifact_set_sha256": multimodal_artifact_set_sha256(artifact_set),
                "config_fingerprint": config.fingerprint,
                "renderer_fingerprint": config.renderer.fingerprint,
                "document_ir_sha256": document_ir_hash,
                "artifact_count": len(artifact_set.artifacts),
                "targeted_page_indexes": [PAGE_INDEX],
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
    )


def _stores(mode: str) -> tuple[VisualAssetStore, ...]:
    stores: list[VisualAssetStore] = []
    if mode in {"local", "both"}:
        stores.append(LocalVisualAssetStore(ROOT / "data/raw"))
    if mode in {"minio", "both"}:
        stores.append(
            MinioVisualAssetStore(
                endpoint=os.getenv("ALPHALENS_MINIO_ENDPOINT", "127.0.0.1:9000"),
                access_key=os.getenv("ALPHALENS_MINIO_ACCESS_KEY", "alphalens"),
                secret_key=os.getenv(
                    "ALPHALENS_MINIO_SECRET_KEY",
                    "change-me-now",
                ),
                bucket_name=os.getenv(
                    "ALPHALENS_MINIO_DOCUMENT_BUCKET",
                    "alphalens-documents",
                ),
                secure=os.getenv("ALPHALENS_MINIO_SECURE", "false").casefold() == "true",
            )
        )
    return tuple(stores)


def _render_specs(parse_quality: float) -> tuple[TargetedRenderSpec, ...]:
    page_blocks = tuple(f"block_document_apple_2024_10k_p0023_b{index:04d}" for index in range(22))
    chart_blocks = (
        "block_document_apple_2024_10k_p0023_b0002",
        "block_document_apple_2024_10k_p0023_b0009",
        "block_document_apple_2024_10k_p0023_b0008",
        "block_document_apple_2024_10k_p0023_b0007",
        "block_document_apple_2024_10k_p0023_b0006",
        "block_document_apple_2024_10k_p0023_b0005",
        "block_document_apple_2024_10k_p0023_b0004",
        "block_document_apple_2024_10k_p0023_b0003",
    )
    table_blocks = tuple(
        f"block_document_apple_2024_10k_p0023_b{index:04d}" for index in range(10, 20)
    )
    return (
        TargetedRenderSpec(
            artifact_type="page_image",
            page_index=PAGE_INDEX,
            ordinal=0,
            title="Apple 2024 Form 10-K PDF page 23",
            section_path=("Item 5", "Company Stock Performance"),
            bbox=NormalizedRect(x0=0, y0=0, x1=1, y1=1),
            source_block_ids=page_blocks,
            parse_quality=parse_quality,
        ),
        TargetedRenderSpec(
            artifact_type="chart",
            page_index=PAGE_INDEX,
            ordinal=0,
            title="Comparison of 5-Year Cumulative Total Return",
            section_path=("Item 5", "Company Stock Performance", "Chart"),
            bbox=NormalizedRect(
                x0=0.080882,
                y0=0.157828,
                x1=0.918301,
                y1=0.593434,
            ),
            source_block_ids=chart_blocks,
            parse_quality=parse_quality,
        ),
        TargetedRenderSpec(
            artifact_type="table",
            page_index=PAGE_INDEX,
            ordinal=0,
            title="Cumulative Total Return Source Table",
            section_path=("Item 5", "Company Stock Performance", "Table"),
            bbox=NormalizedRect(
                x0=0.080882,
                y0=0.606061,
                x1=0.918301,
                y1=0.700758,
            ),
            source_block_ids=table_blocks,
            parse_quality=parse_quality,
        ),
    )


def _table(artifacts: tuple[VisualArtifact, ...]) -> TableRepresentation:
    table_artifact = next(value for value in artifacts if value.artifact_type == "table")
    headers = ("Series", *PERIODS)
    cells: list[TableCell] = []
    for row_index, (series_key, label, _style, values, block_id) in enumerate(SERIES):
        for column_index, (period, value) in enumerate(zip(PERIODS, values, strict=True), start=1):
            cells.append(
                TableCell(
                    datum_id=f"{series_key}_{period.casefold().replace(' ', '_')}",
                    row_index=row_index,
                    column_index=column_index,
                    series_key=series_key,
                    series_label=label,
                    period_label=period,
                    value=Decimal(value),
                    display_value=f"${value}",
                    unit=UNIT,
                    source_block_id=block_id,
                )
            )
    markdown_rows = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    html_rows: list[str] = []
    for _series_key, label, _style, values, _block_id in SERIES:
        markdown_rows.append("| " + " | ".join((label, *(f"${value}" for value in values))) + " |")
        html_rows.append(
            '<tr><th scope="row">'
            + label
            + "</th>"
            + "".join(f"<td>${value}</td>" for value in values)
            + "</tr>"
        )
    html = (
        "<table><caption>Cumulative Total Return Source Table</caption><thead><tr>"
        + "".join(f'<th scope="col">{header}</th>' for header in headers)
        + "</tr></thead><tbody>"
        + "".join(html_rows)
        + "</tbody></table>"
    )
    return TableRepresentation(
        artifact_id=table_artifact.artifact_id,
        title="Cumulative Total Return Source Table",
        headers=headers,
        row_labels=tuple(value[1] for value in SERIES),
        unit=UNIT,
        markdown="\n".join(markdown_rows),
        html=html,
        cells=tuple(cells),
        row_count=len(SERIES),
        column_count=len(headers),
        structure_status="COMPLETE",
    )


def _chart(
    artifacts: tuple[VisualArtifact, ...],
    table: TableRepresentation,
) -> ChartRepresentation:
    chart_artifact = next(value for value in artifacts if value.artifact_type == "chart")
    return ChartRepresentation(
        artifact_id=chart_artifact.artifact_id,
        title="Comparison of 5-Year Cumulative Total Return",
        subtitle=(
            "Among Apple Inc., the S&P 500 Index and the Dow Jones U.S. "
            "Technology Supersector Index"
        ),
        x_axis_label="Fiscal year-end date",
        y_axis_label="Value of a $100 investment",
        unit=UNIT,
        series=tuple(
            ChartSeries(
                series_key=series_key,
                label=label,
                legend_style=style,
                points=tuple(
                    ChartPoint(period_label=period, value=Decimal(value))
                    for period, value in zip(PERIODS, values, strict=True)
                ),
            )
            for series_key, label, style, values, _block_id in SERIES
        ),
        source_table_artifact_id=table.artifact_id,
        nearby_text_evidence_id="apple_stock_performance_context",
    )


def _text_evidence() -> tuple[MultimodalTextEvidence, ...]:
    return (
        MultimodalTextEvidence(
            evidence_id="apple_stock_performance_title",
            document_id="document_apple_2024_10k",
            page_index=PAGE_INDEX,
            page_number=PAGE_INDEX + 1,
            block_id="block_document_apple_2024_10k_p0023_b0000",
            section_path=("Item 5", "Company Stock Performance"),
            bbox=(NormalizedRect(x0=0.080882, y0=0.053975, x1=0.286, y1=0.065338),),
            quote="Company Stock Performance",
        ),
        MultimodalTextEvidence(
            evidence_id="apple_stock_performance_context",
            document_id="document_apple_2024_10k",
            page_index=PAGE_INDEX,
            page_number=PAGE_INDEX + 1,
            block_id="block_document_apple_2024_10k_p0023_b0001",
            section_path=("Item 5", "Company Stock Performance"),
            bbox=(
                NormalizedRect(
                    x0=0.080882,
                    y0=0.075187,
                    x1=0.923648,
                    y1=0.141096,
                ),
            ),
            quote=(
                "The following graph shows a comparison of five-year cumulative total "
                "shareholder return, calculated on a dividend-reinvested basis, for the "
                "Company, the S&P 500 Index and the Dow Jones U.S. Technology "
                "Supersector Index. The graph assumes $100 was invested in each as of "
                "the market close on September 27, 2019. Past stock price performance "
                "is not necessarily indicative of future stock price performance."
            ),
        ),
    )


def _only_payload(root: Path) -> Path:
    paths = [path for path in root.rglob("*.json") if not path.name.endswith(".metadata.json")]
    if len(paths) != 1:
        raise AssertionError(f"expected one DocumentIR payload under {root}, found {len(paths)}")
    return paths[0]


if __name__ == "__main__":
    main()
