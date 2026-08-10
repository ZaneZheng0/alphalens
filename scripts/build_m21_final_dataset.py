"""Build or verify the M21 200-Case Dataset and untouched final holdback."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from alphalens_core.final_corpus import (
    FinalCorpusManifest,
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_eval import (
    FinalDatasetIntegrityError,
    build_final_gold_dataset,
    build_final_holdback,
    canonical_final_gold_dataset_bytes,
    canonical_final_holdback_bytes,
    parse_final_gold_dataset_bytes,
    parse_final_holdback_bytes,
    parse_final_market_calculation_bytes,
    validate_final_dataset_against_corpus,
)
from alphalens_eval.final_market import (
    FinalMarketSnapshotBuilder,
    market_calculation_mapping,
)

_ROOT = Path(__file__).resolve().parents[1]
_CORPUS_PATH = _ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
_MARKET_PATH = _ROOT / "data" / "market" / "alphalens-final-market-calculations-v1.json"
_MARKET_CONFIG_PATH = _ROOT / "configs" / "market" / "alphalens-final-market-v1.json"
_FINAL_DATASET_PATH = _ROOT / "data" / "eval" / "gold" / "alphalens-final-gold-v1.json"
_FINAL_HOLDBACK_PATH = _ROOT / "data" / "eval" / "gold" / "alphalens-final-holdback-v1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument(
        "--allow-unresolved-market",
        action="store_true",
        help="Write only an ignored development preview under .tmp; never the final artifact.",
    )
    arguments = parser.parse_args()
    corpus = parse_final_corpus_manifest_bytes(_CORPUS_PATH.read_bytes())
    validate_final_corpus_manifest(corpus)
    if not arguments.write:
        _verify_final_artifacts(corpus)
        return

    market_calculations = None
    if _MARKET_PATH.is_file() or not arguments.allow_unresolved_market:
        FinalMarketSnapshotBuilder(
            repository_root=_ROOT,
            config_path=_MARKET_CONFIG_PATH,
            output_path=_MARKET_PATH,
        ).build(corpus, write=False)
        market = parse_final_market_calculation_bytes(_MARKET_PATH.read_bytes())
        if (
            market.corpus_id != corpus.corpus_id
            or market.corpus_version != corpus.corpus_version
            or market.corpus_fingerprint != corpus.fingerprint
        ):
            raise FinalDatasetIntegrityError("Final market/corpus identity has drifted.")
        market_calculations = market_calculation_mapping(market)
    dataset = build_final_gold_dataset(
        corpus,
        created_on=corpus.frozen_on,
        market_calculations=market_calculations,
        require_resolved_market=not arguments.allow_unresolved_market,
    )
    holdback = build_final_holdback(dataset)
    if arguments.allow_unresolved_market:
        dataset_path = _ROOT / ".tmp" / "alphalens-final-gold-unresolved-v1.json"
        holdback_path = _ROOT / ".tmp" / "alphalens-final-holdback-unresolved-v1.json"
        status = "DEVELOPMENT_PREVIEW_BUILT"
    else:
        dataset_path = _FINAL_DATASET_PATH
        holdback_path = _FINAL_HOLDBACK_PATH
        status = "FINAL_DATASET_BUILT"
    _write_immutable(dataset_path, canonical_final_gold_dataset_bytes(dataset))
    _write_immutable(holdback_path, canonical_final_holdback_bytes(holdback))
    print(
        json.dumps(
            {
                "status": status,
                "dataset_path": dataset_path.relative_to(_ROOT).as_posix(),
                "holdback_path": holdback_path.relative_to(_ROOT).as_posix(),
                "dataset_fingerprint": dataset.fingerprint,
                "holdback_fingerprint": holdback.fingerprint,
                "case_count": len(dataset.cases),
                "smoke_case_count": len(dataset.smoke_case_ids),
                "final_holdback_case_count": len(dataset.final_holdback_case_ids),
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _verify_final_artifacts(corpus: FinalCorpusManifest) -> None:
    if not _FINAL_DATASET_PATH.is_file() or not _FINAL_HOLDBACK_PATH.is_file():
        raise FinalDatasetIntegrityError(
            "Run the explicit final Dataset build before offline verification."
        )
    dataset = parse_final_gold_dataset_bytes(_FINAL_DATASET_PATH.read_bytes())
    holdback = parse_final_holdback_bytes(_FINAL_HOLDBACK_PATH.read_bytes())
    FinalMarketSnapshotBuilder(
        repository_root=_ROOT,
        config_path=_MARKET_CONFIG_PATH,
        output_path=_MARKET_PATH,
    ).build(corpus, write=False)
    market = parse_final_market_calculation_bytes(_MARKET_PATH.read_bytes())
    validate_final_dataset_against_corpus(dataset, corpus)
    expected_market = market_calculation_mapping(market)
    actual_market = {
        value.case_id: value.expected_calculation
        for value in dataset.cases
        if value.expected_calculation is not None
    }
    if actual_market != expected_market:
        raise FinalDatasetIntegrityError(
            "Final Dataset market calculations conflict with frozen snapshots."
        )
    expected_holdback = build_final_holdback(dataset)
    if holdback != expected_holdback:
        raise FinalDatasetIntegrityError("Final holdback conflicts with the full Dataset.")
    print(
        json.dumps(
            {
                "status": "FINAL_DATASET_VERIFIED",
                "dataset_fingerprint": dataset.fingerprint,
                "holdback_fingerprint": holdback.fingerprint,
                "case_count": len(dataset.cases),
                "final_holdback_case_count": len(holdback.cases),
                "production_approved": False,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


def _write_immutable(path: Path, payload: bytes) -> None:
    if path.is_file():
        if path.read_bytes() != payload:
            raise FinalDatasetIntegrityError(f"Immutable final Dataset conflict at {path}.")
        return
    if path.exists():
        raise FinalDatasetIntegrityError(f"Final Dataset path is not a file: {path}.")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temporary.open("xb") as output:
        output.write(payload)
        output.flush()
        os.fsync(output.fileno())
    os.replace(temporary, path)


if __name__ == "__main__":
    main()
