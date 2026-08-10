"""Validate the complete M19 correction-aware Temporal RAG slice."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_core.chunks import ChunkSet, parse_chunk_set_bytes
from alphalens_core.documents import (
    DocumentIR,
    DocumentManifest,
    DocumentManifestCatalog,
    parse_document_ir_bytes,
)
from alphalens_core.temporal import (
    CorrectionCorpus,
    CorrectionTemporalIntegrityError,
    load_correction_config,
    load_correction_corpus,
    resolve_correction_as_of,
    validate_correction_corpus_artifacts,
)
from alphalens_eval import (
    correction_corpus_variant,
    load_correction_eval_dataset,
    load_correction_eval_report,
    validate_correction_eval_report,
)

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "corpora" / "transunion-correction-foundation-v1.json"
CONFIG_PATH = ROOT / "configs" / "temporal" / "correction-aware-temporal-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "correction-temporal-foundation-v1.json"
REPORT_PATH = ROOT / "data" / "eval" / "runs" / "correction-temporal-foundation-v1.json"
MANIFEST_DIRECTORY = ROOT / "data" / "manifests"
RAW_DOCUMENTS = ROOT / "data" / "raw" / "documents"

GOODWILL = "financials.goodwill_impairment.three_months_ended_2023_09_30"
REVENUE = "financials.revenue.three_months_ended_2023_09_30"
ORIGINAL = "document_transunion_2023_q3_10q_original"
CORRECTION = "document_transunion_2023_q3_10qa_correction"
SUPPLEMENT = "document_transunion_2024_q3_10q_supplement"

EXPECTED_CORPUS_FINGERPRINT = (
    "8bead05da6eeb07024ba4a87f8498fef860745611b0281c12828fcca7dfa0d2e"
)
EXPECTED_CONFIG_FINGERPRINT = (
    "6588055ac920fc072a9075be1ef6ee3230d768c5ec1bf77a0bab3611b8bbb153"
)
EXPECTED_DATASET_FINGERPRINT = (
    "e670a2861ec98aa265e8703eb7b332f3c8e55b7fde6d64f1b65b3935c9bb3ced"
)
EXPECTED_REPORT_FINGERPRINT = (
    "3e0dc5a231da293a184aee32a751c14e8d0bb4b00d0692d5fe1f147d639ad99f"
)
EXPECTED_RUN_ID = (
    "fb6546d2e1308912498a18537925dcceb90242e623c0bd9b26e2cf1ce076ba8d"
)


def main() -> None:
    corpus = load_correction_corpus(CORPUS_PATH)
    config = load_correction_config(CONFIG_PATH)
    dataset = load_correction_eval_dataset(DATASET_PATH)
    report = load_correction_eval_report(REPORT_PATH)
    _require(corpus.fingerprint == EXPECTED_CORPUS_FINGERPRINT, "corpus fingerprint")
    _require(config.fingerprint == EXPECTED_CONFIG_FINGERPRINT, "config fingerprint")
    _require(dataset.fingerprint == EXPECTED_DATASET_FINGERPRINT, "dataset fingerprint")
    _require(report.fingerprint == EXPECTED_REPORT_FINGERPRINT, "report fingerprint")
    _require(report.run_id == EXPECTED_RUN_ID, "Eval run ID")
    validate_correction_eval_report(
        report,
        dataset=dataset,
        corpus=corpus,
        config=config,
    )

    manifests, document_irs, chunk_sets, source_summaries = _load_artifacts(corpus)
    artifact_validation = validate_correction_corpus_artifacts(
        corpus,
        manifests=manifests,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
    )
    _validate_tamper_rejection(
        corpus,
        manifests=manifests,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
    )
    resolutions = _validate_resolutions(corpus)

    api_base = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    with httpx.Client(base_url=api_base, timeout=45) as client:
        api = _validate_api(client)
        pdfs = _validate_api_pdfs(client, corpus)

    print(
        json.dumps(
            {
                "status": "M19_CORRECTION_TEMPORAL_RAG_VALID",
                "corpus_fingerprint": corpus.fingerprint,
                "config_fingerprint": config.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "report_fingerprint": report.fingerprint,
                "run_id": report.run_id,
                "artifacts": artifact_validation.model_dump(mode="json"),
                "source_objects": source_summaries,
                "resolutions": resolutions,
                "api": api,
                "pdfs": pdfs,
                "case_count": report.aggregate.case_count,
                "passed_case_count": report.aggregate.passed_case_count,
                "future_leakage_rate": report.aggregate.future_leakage_rate,
                "no_silent_merge_accuracy": (
                    report.aggregate.no_silent_merge_accuracy
                ),
                "answer_model_enabled": report.answer_model_enabled,
                "production_approved": report.production_approved,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _load_artifacts(
    corpus: CorrectionCorpus,
) -> tuple[
    dict[str, DocumentManifest],
    dict[str, DocumentIR],
    dict[str, ChunkSet],
    list[dict[str, object]],
]:
    catalog = DocumentManifestCatalog(MANIFEST_DIRECTORY)
    manifests: dict[str, DocumentManifest] = {}
    document_irs: dict[str, DocumentIR] = {}
    chunk_sets: dict[str, ChunkSet] = {}
    source_summaries: list[dict[str, object]] = []
    for document in corpus.documents:
        manifest = catalog.load_manifest(document.manifest_file_name)
        manifests[document.manifest_file_name] = manifest
        source_path = _only_payload(
            RAW_DOCUMENTS / document.document_id / "source",
            suffix=".pdf",
        )
        source_payload = source_path.read_bytes()
        source_hash = hashlib.sha256(source_payload).hexdigest()
        _require(source_hash == document.source_sha256, f"source hash {document.document_id}")
        _require(
            len(source_payload) == manifest.document.source.expected_size_bytes,
            f"source size {document.document_id}",
        )
        _require(source_payload.startswith(b"%PDF-"), f"PDF magic {document.document_id}")

        document_ir_path = _only_payload(
            RAW_DOCUMENTS / document.document_id / "derived" / "document-ir",
            suffix=".json",
        )
        chunk_set_path = _only_payload(
            RAW_DOCUMENTS / document.document_id / "derived" / "chunk-set",
            suffix=".json",
        )
        document_irs[document.document_id] = parse_document_ir_bytes(
            document_ir_path.read_bytes()
        )
        chunk_sets[document.document_id] = parse_chunk_set_bytes(
            chunk_set_path.read_bytes()
        )
        source_summaries.append(
            {
                "document_id": document.document_id,
                "bytes": len(source_payload),
                "sha256": source_hash,
                "pages": len(document_irs[document.document_id].pages),
                "parents": len(chunk_sets[document.document_id].parents),
                "children": len(chunk_sets[document.document_id].children),
            }
        )
    return manifests, document_irs, chunk_sets, source_summaries


def _only_payload(root: Path, *, suffix: str) -> Path:
    values = tuple(
        value
        for value in root.rglob(f"*{suffix}")
        if not value.name.endswith(".metadata.json")
    )
    if len(values) != 1:
        raise RuntimeError(f"Expected one {suffix} payload below {root}, found {len(values)}")
    return values[0]


def _validate_tamper_rejection(
    corpus: CorrectionCorpus,
    *,
    manifests: dict[str, DocumentManifest],
    document_irs: dict[str, DocumentIR],
    chunk_sets: dict[str, ChunkSet],
) -> None:
    quote_payload = corpus.model_dump(mode="json")
    quote_payload["evidence"][0]["quote"] += " tampered"
    _expect_artifact_rejection(
        CorrectionCorpus.model_validate(quote_payload),
        manifests=manifests,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
        label="quote tamper",
    )

    block_payload = corpus.model_dump(mode="json")
    block_payload["evidence"][0]["block_id"] = (
        f"block_{ORIGINAL}_p0005_b9999"
    )
    _expect_artifact_rejection(
        CorrectionCorpus.model_validate(block_payload),
        manifests=manifests,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
        label="Block tamper",
    )

    value_payload = corpus.model_dump(mode="json")
    value_payload["correction_items"][0]["new_value"] = "415.0"
    value_payload["correction_items"][0]["adjustment"] = "-80.0"
    _expect_artifact_rejection(
        CorrectionCorpus.model_validate(value_payload),
        manifests=manifests,
        document_irs=document_irs,
        chunk_sets=chunk_sets,
        label="value tamper",
    )


def _expect_artifact_rejection(
    corpus: CorrectionCorpus,
    *,
    manifests: dict[str, DocumentManifest],
    document_irs: dict[str, DocumentIR],
    chunk_sets: dict[str, ChunkSet],
    label: str,
) -> None:
    try:
        validate_correction_corpus_artifacts(
            corpus,
            manifests=manifests,
            document_irs=document_irs,
            chunk_sets=chunk_sets,
        )
    except CorrectionTemporalIntegrityError:
        return
    raise RuntimeError(f"M19 validator accepted {label}")


def _validate_resolutions(corpus: CorrectionCorpus) -> dict[str, object]:
    before = resolve_correction_as_of(
        corpus,
        as_of=date(2023, 10, 23),
        field_path=GOODWILL,
    )
    original = resolve_correction_as_of(
        corpus,
        as_of=date(2023, 12, 31),
        field_path=GOODWILL,
    )
    corrected = resolve_correction_as_of(
        corpus,
        as_of=date(2024, 2, 1),
        field_path=GOODWILL,
    )
    revenue = resolve_correction_as_of(
        corpus,
        as_of=date(2024, 2, 1),
        field_path=REVENUE,
    )
    supplement = resolve_correction_as_of(
        corpus,
        as_of=date(2024, 10, 25),
        field_path=GOODWILL,
    )
    conflicted = resolve_correction_as_of(
        correction_corpus_variant(corpus, "CONFLICT"),
        as_of=date(2024, 2, 1),
        field_path=GOODWILL,
    )
    _require(before.status == "NO_DOCUMENT", "before-original no document")
    _require(original.effective_value == Decimal("495.0"), "original value")
    _require(CORRECTION in original.excluded_future_document_ids, "future amendment excluded")
    _require(corrected.effective_value == Decimal("414.0"), "corrected value")
    _require(corrected.adjustment == Decimal("-81.0"), "correction adjustment")
    states = {value.role: value.version_status for value in corrected.document_states}
    _require(states["ORIGINAL"] == "PARTIALLY_CORRECTED", "partial correction state")
    _require(states["CORRECTION"] == "CORRECTION", "correction document state")
    _require(corrected.document_level_supersession_applied is False, "no whole replacement")
    _require(revenue.effective_value == Decimal("968.7"), "unchanged revenue")
    _require(revenue.effective_evidence_id == "evidence_tru_original_revenue", "revenue Evidence")
    _require(SUPPLEMENT in supplement.available_document_ids, "supplement available")
    _require(supplement.effective_value == Decimal("414.0"), "supplement value parity")
    _require(conflicted.status == "CONFLICTED", "conflict status")
    _require(conflicted.effective_value is None, "conflict adopted value empty")
    return {
        "before_original": before.status,
        "original_value": str(original.effective_value),
        "corrected_value": str(corrected.effective_value),
        "adjustment": str(corrected.adjustment),
        "original_status_after_correction": states["ORIGINAL"],
        "unchanged_revenue": str(revenue.effective_value),
        "supplement_value": str(supplement.effective_value),
        "conflict_status": conflicted.status,
        "conflict_candidates": len(conflicted.conflicts),
    }


def _validate_api(client: httpx.Client) -> dict[str, object]:
    health = client.get("/api/v1/health/ready")
    health.raise_for_status()
    foundation_response = client.get("/api/v1/evaluations/corrections/foundation")
    foundation_response.raise_for_status()
    foundation = cast(Mapping[str, Any], foundation_response.json())
    _require(foundation["corpusFingerprint"] == EXPECTED_CORPUS_FINGERPRINT, "API corpus")
    _require(cast(Mapping[str, Any], foundation["aggregate"])["caseCount"] == 12, "API Eval cases")

    clarification = _post_query(client, query="TransUnion goodwill impairment", as_of=None)
    _require(clarification["status"] == "NEEDS_CLARIFICATION", "API clarification")
    _require(clarification["resolution"] is None, "clarification has no resolution")

    original = _post_query(
        client,
        query="As of 2023-12-31, what goodwill impairment did TransUnion report?",
        as_of="2023-12-31",
    )
    corrected = _post_query(
        client,
        query="TransUnion Q3 2023 goodwill impairment effective value",
        as_of="2024-02-01",
    )
    revenue = _post_query(
        client,
        query="TransUnion Q3 2023 revenue after the amendment",
        as_of="2024-02-01",
        field_path=REVENUE,
    )
    later = _post_query(
        client,
        query="Later filing confirmation of TransUnion goodwill impairment",
        as_of="2024-10-25",
    )
    before = _post_query(
        client,
        query="TransUnion goodwill impairment before the original filing",
        as_of="2023-10-23",
    )

    original_resolution = _resolution(original)
    corrected_resolution = _resolution(corrected)
    revenue_resolution = _resolution(revenue)
    later_resolution = _resolution(later)
    _require(
        cast(Mapping[str, Any], original_resolution["comparison"])["correctedValue"]
        is None,
        "API future value exclusion",
    )
    corrected_comparison = cast(Mapping[str, Any], corrected_resolution["comparison"])
    _require(corrected_comparison["oldValue"] == "495.0", "API old value")
    _require(corrected_comparison["correctedValue"] == "414.0", "API corrected value")
    _require(corrected_comparison["adoptedValue"] == "414.0", "API adopted value")
    _require(
        corrected_resolution["fieldLevelCorrectionApplied"] is True
        and corrected_resolution["documentLevelSupersessionApplied"] is False,
        "API relation scope",
    )
    _require(
        cast(Mapping[str, Any], revenue_resolution["comparison"])["adoptedValue"]
        == "968.7",
        "API unchanged revenue",
    )
    _require(
        cast(Mapping[str, Any], later_resolution["comparison"])[
            "confirmationEvidenceIds"
        ]
        == ["evidence_tru_supplement_comparative_table"],
        "API supplement confirmation",
    )
    _require(before["status"] == "NO_DOCUMENT", "API no-document")
    unsupported = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": "Apple goodwill impairment in Q3 2023",
            "asOf": "2024-02-01",
            "companyCode": "AAPL",
        },
    )
    _require(unsupported.status_code == 422, "API unsupported company rejection")
    _require(
        cast(Mapping[str, Any], unsupported.json()["detail"])["code"]
        == "correction_company_unsupported",
        "API unsupported code",
    )
    return {
        "foundation_status": foundation["status"],
        "clarification_status": clarification["status"],
        "original_value": cast(Mapping[str, Any], original_resolution["comparison"])[
            "adoptedValue"
        ],
        "corrected_value": corrected_comparison["adoptedValue"],
        "unchanged_revenue": cast(
            Mapping[str, Any], revenue_resolution["comparison"]
        )["adoptedValue"],
        "supplement_confirmation_count": len(
            cast(Mapping[str, Any], later_resolution["comparison"])[
                "confirmationEvidenceIds"
            ]
        ),
        "no_document_status": before["status"],
        "unsupported_company_status": unsupported.status_code,
    }


def _post_query(
    client: httpx.Client,
    *,
    query: str,
    as_of: str | None,
    field_path: str = GOODWILL,
) -> Mapping[str, Any]:
    response = client.post(
        "/api/v1/temporal/corrections/query",
        json={
            "query": query,
            "asOf": as_of,
            "companyCode": "TRU",
            "reportPeriod": "2023-Q3",
            "fieldPath": field_path,
        },
    )
    response.raise_for_status()
    return cast(Mapping[str, Any], response.json())


def _resolution(response: Mapping[str, Any]) -> Mapping[str, Any]:
    resolution = response["resolution"]
    _require(isinstance(resolution, Mapping), "API resolution payload")
    return cast(Mapping[str, Any], resolution)


def _validate_api_pdfs(
    client: httpx.Client,
    corpus: CorrectionCorpus,
) -> list[dict[str, object]]:
    summaries: list[dict[str, object]] = []
    for document in corpus.documents:
        metadata_response = client.get(f"/api/v1/documents/{document.document_id}")
        metadata_response.raise_for_status()
        metadata = cast(Mapping[str, Any], metadata_response.json())
        _require(metadata["contentAvailable"] is True, f"API PDF available {document.document_id}")
        _require(metadata["sourceHash"] == f"sha256:{document.source_sha256}", "API PDF hash")
        content_url = cast(str, metadata["contentUrl"])
        range_response = client.get(content_url, headers={"Range": "bytes=0-4"})
        range_response.raise_for_status()
        _require(range_response.status_code == 206, "PDF byte range")
        _require(range_response.content == b"%PDF-", "PDF byte-range magic")
        summaries.append(
            {
                "document_id": document.document_id,
                "content_url": content_url,
                "content_length": metadata["contentLength"],
                "range_status": range_response.status_code,
            }
        )
    return summaries


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M19 validation failed: {label}")


if __name__ == "__main__":
    main()
