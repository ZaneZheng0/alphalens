"""Build or verify the M21 final corpus and isolated company/event split."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from alphalens_worker.final_corpus import FinalCorpusBuilder

_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--write",
        action="store_true",
        help="Explicitly use the allowlisted SEC network boundary and write artifacts.",
    )
    arguments = parser.parse_args()
    result = FinalCorpusBuilder(
        repository_root=_ROOT,
        config_path=_ROOT / "configs" / "corpus" / "final-corpus-sec-filings-v1.json",
        output_path=_ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json",
    ).build(write=arguments.write)
    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
