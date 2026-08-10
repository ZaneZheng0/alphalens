"""Build or verify the M21 frozen market calculations for 35 Agent Cases."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from alphalens_core.final_corpus import (
    parse_final_corpus_manifest_bytes,
    validate_final_corpus_manifest,
)
from alphalens_eval.final_market import FinalMarketSnapshotBuilder

_ROOT = Path(__file__).resolve().parents[1]
_CORPUS_PATH = _ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
_CONFIG_PATH = _ROOT / "configs" / "market" / "alphalens-final-market-v1.json"
_OUTPUT_PATH = _ROOT / "data" / "market" / "alphalens-final-market-calculations-v1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Explicitly acquire allowlisted Yahoo responses and write immutable artifacts.",
    )
    arguments = parser.parse_args()
    corpus = parse_final_corpus_manifest_bytes(_CORPUS_PATH.read_bytes())
    validate_final_corpus_manifest(corpus)
    result = FinalMarketSnapshotBuilder(
        repository_root=_ROOT,
        config_path=_CONFIG_PATH,
        output_path=_OUTPUT_PATH,
    ).build(corpus, write=arguments.write)
    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
