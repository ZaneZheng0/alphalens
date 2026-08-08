"""Validate the complete M21 corpus, split, market, Dataset, vectors, and index."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, cast

import httpx
from alphalens_core.final_corpus import (
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_core.indexing import ElasticsearchSearchIndexBackend, load_index_config
from alphalens_eval import (
    build_final_holdback,
    market_calculation_mapping,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
    parse_final_market_calculation_bytes,
    validate_final_dataset_against_corpus,
)
from alphalens_eval.final_market import FinalMarketSnapshotBuilder
from alphalens_worker.final_index import FinalIndexPaths, FinalIndexService

ROOT = Path(__file__).resolve().parents[1]
CORPUS_PATH = ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
MARKET_CONFIG_PATH = ROOT / "configs" / "market" / "alphalens-final-market-v1.json"
MARKET_PATH = ROOT / "data" / "market" / "alphalens-final-market-calculations-v1.json"
DATASET_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
HOLDBACK_PATH = ROOT / "data" / "eval" / "gold" / "alphalens-final-holdback-v1.json"
INDEX_CONFIG_PATH = ROOT / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"

EXPECTED_CORPUS_FINGERPRINT = (
    "e435e075862434961b18221f52dd873faf1e9158e839cd561e293d3d0178ea5f"
)
EXPECTED_MARKET_FINGERPRINT = (
    "e426602df2644ab31f975ab991cfe1e333d0f6d171b8176ef4e4c25ae0692f5e"
)
EXPECTED_DATASET_FINGERPRINT = (
    "531bb776b6fc6337c72c410aa000616c6509736be975ccf767c4c515e434ec17"
)
EXPECTED_HOLDBACK_FINGERPRINT = (
    "b94471f563146990a146d37eb9112540a0ca4b71cd158f90ee40f69541e8ea60"
)
EXPECTED_FROZEN_API_STATES = {
    "/api/v1/evaluations/retrieval/foundation": "FOUNDATION_READY",
    "/api/v1/evaluations/embedding-selection/foundation": (
        "EMBEDDING_SELECTION_RECORDED"
    ),
    "/api/v1/corpora/temporal/foundation": "TEMPORAL_CORPUS_READY",
    "/api/v1/indexes/foundation": "FOUNDATION_INDEX_PUBLISHED",
    "/api/v1/evaluations/retrieval/hybrid/foundation": "HYBRID_RETRIEVAL_EVALUATED",
    "/api/v1/evaluations/reranker-selection/foundation": "RERANKER_SELECTION_RECORDED",
    "/api/v1/evaluations/corrections/foundation": "CORRECTION_TEMPORAL_FOUNDATION_VALID",
    "/api/v1/evaluations/multimodal/foundation": (
        "MULTIMODAL_EVIDENCE_FOUNDATION_VALID"
    ),
}


def main() -> None:
    corpus = parse_final_corpus_manifest_bytes(CORPUS_PATH.read_bytes())
    validate_final_corpus_manifest(corpus)
    _require(corpus.fingerprint == EXPECTED_CORPUS_FINGERPRINT, "Corpus fingerprint")
    _require(len(corpus.companies) == 11, "company count")
    _require(len(corpus.documents) == 123, "document count")
    _require(len(corpus.event_chains) == 31, "event-chain count")
    _require(sum(value.parent_count for value in corpus.documents) == 21160, "Parent count")
    _require(sum(value.child_count for value in corpus.documents) == 58269, "Child count")

    FinalMarketSnapshotBuilder(
        repository_root=ROOT,
        config_path=MARKET_CONFIG_PATH,
        output_path=MARKET_PATH,
    ).build(corpus, write=False)
    market = parse_final_market_calculation_bytes(MARKET_PATH.read_bytes())
    _require(market.fingerprint == EXPECTED_MARKET_FINGERPRINT, "market fingerprint")
    _require(len(market.records) == 35, "market calculation count")

    dataset = parse_final_gold_dataset_bytes(DATASET_PATH.read_bytes())
    holdback = parse_final_holdback_bytes(HOLDBACK_PATH.read_bytes())
    validate_final_dataset_against_corpus(dataset, corpus)
    _require(dataset.fingerprint == EXPECTED_DATASET_FINGERPRINT, "Dataset fingerprint")
    _require(holdback.fingerprint == EXPECTED_HOLDBACK_FINGERPRINT, "holdback fingerprint")
    _require(holdback == build_final_holdback(dataset), "holdback derivation")
    _require(len(dataset.cases) == 200, "Dataset Case count")
    _require(len(dataset.smoke_case_ids) == 20, "Smoke Case count")
    _require(len(dataset.final_holdback_case_ids) == 20, "final holdback Case count")
    dataset_market = {
        value.case_id: value.expected_calculation
        for value in dataset.cases
        if value.expected_calculation is not None
    }
    _require(dataset_market == market_calculation_mapping(market), "market labels")

    index_config = load_index_config(INDEX_CONFIG_PATH)
    final_index = FinalIndexService(
        paths=_final_index_paths(),
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url=os.getenv("ALPHALENS_ELASTICSEARCH_URL", "http://127.0.0.1:9200"),
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    ).publish(published_on=date(2026, 8, 5), write=False)
    _require(final_index.indexed_child_count == 58269, "indexed Child count")
    _require(final_index.alias_name == "alphalens_final_corpus_current", "final Alias")

    api_base = os.getenv("ALPHALENS_API_BASE_URL", "http://127.0.0.1:8000")
    local_env = _local_env()
    admin_password = os.getenv(
        "ALPHALENS_LOCAL_ADMIN_PASSWORD",
        local_env.get("ALPHALENS_LOCAL_ADMIN_PASSWORD", ""),
    )
    _require(bool(admin_password), "configured local Admin password")
    with httpx.Client(base_url=api_base, timeout=120) as guest:
        ready = guest.get("/api/v1/health/ready")
        ready.raise_for_status()
        denied = guest.get("/api/v1/corpora/final/foundation")
        _require(
            denied.status_code == 403
            and _error_code(denied) == "admin_session_required",
            "live Guest/Admin isolation",
        )

    with httpx.Client(base_url=api_base, timeout=120) as admin:
        login = admin.post(
            "/api/v1/auth/admin-session",
            json={"password": admin_password},
        )
        login.raise_for_status()
        api = _validate_api(admin)
        frozen = _validate_frozen_api_states(admin)

    print(
        json.dumps(
            {
                "status": "M21_FINAL_FOUNDATION_VALID",
                "corpus_fingerprint": corpus.fingerprint,
                "market_fingerprint": market.fingerprint,
                "dataset_fingerprint": dataset.fingerprint,
                "holdback_fingerprint": holdback.fingerprint,
                "embedding_manifest_fingerprint": (
                    final_index.embedding_manifest_fingerprint
                ),
                "index_report_fingerprint": final_index.index_report_fingerprint,
                "index_identity": final_index.index_identity,
                "index_name": final_index.index_name,
                "alias_name": final_index.alias_name,
                "company_count": len(corpus.companies),
                "industry_count": len({value.industry for value in corpus.companies}),
                "document_count": len(corpus.documents),
                "event_chain_count": len(corpus.event_chains),
                "case_count": len(dataset.cases),
                "final_holdback_case_count": len(dataset.final_holdback_case_ids),
                "market_calculation_count": len(market.records),
                "indexed_child_count": final_index.indexed_child_count,
                "api": api,
                "frozen_foundations": frozen,
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


def _final_index_paths() -> FinalIndexPaths:
    return FinalIndexPaths(
        selection_config_path=(
            ROOT / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
        ),
        selection_report_path=(
            ROOT
            / "data"
            / "eval"
            / "runs"
            / "embedding-model-selection-foundation-v1.json"
        ),
        foundation_embedding_config_path=(
            ROOT / "configs" / "embedding" / "qwen3-embedding-0.6b-foundation-v1.json"
        ),
        final_embedding_config_path=(
            ROOT / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
        ),
        final_corpus_path=CORPUS_PATH,
        raw_root=ROOT / "data" / "raw",
        runtime_root=ROOT / "data" / "raw" / "model-runtime",
        foundation_vector_cache_root=ROOT / "data" / "raw" / "model-vectors",
        vector_cache_root=ROOT / "data" / "raw" / "model-vectors" / "final-corpus-v1",
        embedding_manifest_path=(
            ROOT
            / "data"
            / "corpora"
            / "reports"
            / "qwen-embedding-final-corpus-v1.json"
        ),
        index_report_path=(
            ROOT / "data" / "corpora" / "reports" / "qwen-final-corpus-index-v1.json"
        ),
    )


def _validate_api(client: httpx.Client) -> dict[str, object]:
    ready = client.get("/api/v1/health/ready")
    ready.raise_for_status()
    corpus_response = client.get("/api/v1/corpora/final/foundation")
    corpus_response.raise_for_status()
    evaluation_response = client.get("/api/v1/evaluations/final/foundation")
    evaluation_response.raise_for_status()
    corpus = cast(Mapping[str, Any], corpus_response.json())
    evaluation = cast(Mapping[str, Any], evaluation_response.json())
    corpus_identity = cast(Mapping[str, Any], corpus["corpus"])
    dataset = cast(Mapping[str, Any], evaluation["dataset"])
    index = cast(Mapping[str, Any], corpus["index"])
    _require(corpus["status"] == "FINAL_CORPUS_READY", "API corpus status")
    _require(
        evaluation["status"] == "FINAL_EVALUATION_DATA_READY",
        "API evaluation status",
    )
    _require(corpus_identity["fingerprint"] == EXPECTED_CORPUS_FINGERPRINT, "API corpus")
    _require(dataset["fingerprint"] == EXPECTED_DATASET_FINGERPRINT, "API Dataset")
    _require(index["indexedChildCount"] == 58269, "API indexed count")
    _require(index["aliasName"] == "alphalens_final_corpus_current", "API Alias")
    return {
        "corpus_status": corpus["status"],
        "evaluation_status": evaluation["status"],
        "corpus_fingerprint": corpus_identity["fingerprint"],
        "dataset_fingerprint": dataset["fingerprint"],
        "indexed_child_count": index["indexedChildCount"],
        "alias_name": index["aliasName"],
    }


def _validate_frozen_api_states(client: httpx.Client) -> dict[str, str]:
    values: dict[str, str] = {}
    for path, expected_status in EXPECTED_FROZEN_API_STATES.items():
        response = client.get(path)
        response.raise_for_status()
        payload = cast(Mapping[str, Any], response.json())
        _require(payload["status"] == expected_status, f"frozen API status {path}")
        values[path] = cast(str, payload["status"])
    return values


def _local_env() -> dict[str, str]:
    path = ROOT / ".env"
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def _error_code(response: httpx.Response) -> str | None:
    try:
        payload = cast(Mapping[str, Any], response.json())
        detail = cast(Mapping[str, Any], payload.get("detail", {}))
    except (TypeError, ValueError):
        return None
    code = detail.get("code")
    return code if isinstance(code, str) else None


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M21 validation failed: {label}")


if __name__ == "__main__":
    main()
