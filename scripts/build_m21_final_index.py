"""Build or verify M21 selected-Qwen vectors and the isolated Elasticsearch index."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from alphalens_core.indexing import ElasticsearchSearchIndexBackend, load_index_config
from alphalens_worker.final_index import FinalIndexPaths, FinalIndexService

_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--published-on", default="2026-08-05")
    arguments = parser.parse_args()
    published_on = date.fromisoformat(arguments.published_on)
    index_config = load_index_config(
        _ROOT / "configs" / "indexing" / "elasticsearch-final-corpus-v1.json"
    )
    service = FinalIndexService(
        paths=FinalIndexPaths(
            selection_config_path=(
                _ROOT / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
            ),
            selection_report_path=(
                _ROOT / "data" / "eval" / "runs" / "embedding-model-selection-foundation-v1.json"
            ),
            foundation_embedding_config_path=(
                _ROOT / "configs" / "embedding" / "qwen3-embedding-0.6b-foundation-v1.json"
            ),
            final_embedding_config_path=(
                _ROOT / "configs" / "embedding" / "qwen3-embedding-0.6b-final-corpus-v1.json"
            ),
            final_corpus_path=(
                _ROOT / "data" / "corpora" / "alphalens-final-corpus-v1.json"
            ),
            raw_root=_ROOT / "data" / "raw",
            runtime_root=_ROOT / "data" / "raw" / "model-runtime",
            foundation_vector_cache_root=_ROOT / "data" / "raw" / "model-vectors",
            vector_cache_root=(
                _ROOT / "data" / "raw" / "model-vectors" / "final-corpus-v1"
            ),
            embedding_manifest_path=(
                _ROOT / "data" / "corpora" / "reports" / "qwen-embedding-final-corpus-v1.json"
            ),
            index_report_path=(
                _ROOT / "data" / "corpora" / "reports" / "qwen-final-corpus-index-v1.json"
            ),
        ),
        index_config=index_config,
        search_backend=ElasticsearchSearchIndexBackend(
            url="http://127.0.0.1:9200",
            request_timeout_seconds=index_config.request_timeout_seconds,
        ),
    )
    result = service.publish(published_on=published_on, write=arguments.write)
    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
