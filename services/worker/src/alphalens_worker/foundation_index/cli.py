"""Bounded CLI for selected-Qwen corpus index publication."""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import date

from alphalens_core.documents import DocumentManifestCatalog
from alphalens_core.indexing import (
    ElasticsearchSearchIndexBackend,
    IndexConfigError,
    SearchIndexError,
    load_index_config,
)
from alphalens_eval import (
    EmbeddingSelectionError,
    IndexFoundationError,
)

from alphalens_worker.foundation_index.service import (
    FoundationIndexBuildError,
    FoundationIndexPaths,
    FoundationIndexService,
)
from alphalens_worker.settings import WorkerSettings, get_worker_settings
from alphalens_worker.storage import build_chunk_set_store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Verify the M8-selected Qwen vector artifacts and publish the "
            "immutable M9 corpus-wide Elasticsearch index."
        )
    )
    parser.add_argument(
        "--published-on",
        required=True,
        help="Deterministic report date in YYYY-MM-DD format.",
    )
    return parser


def run_cli(
    arguments: Sequence[str] | None = None,
    *,
    settings: WorkerSettings | None = None,
) -> int:
    parsed = build_parser().parse_args(arguments)
    resolved_settings = settings or get_worker_settings()
    try:
        published_on = date.fromisoformat(parsed.published_on)
        index_config = load_index_config(
            resolved_settings.foundation_index_config_path
        )
        service = FoundationIndexService(
            paths=FoundationIndexPaths(
                selection_config_path=(
                    resolved_settings.embedding_selection_config_directory
                    / resolved_settings.embedding_selection_config_file_name
                ),
                selection_report_path=(
                    resolved_settings.embedding_selection_report_path
                ),
                foundation_embedding_config_path=(
                    resolved_settings.foundation_embedding_config_path
                ),
                corpus_directory=(
                    resolved_settings.temporal_corpus_directory
                ),
                corpus_file_name=(
                    resolved_settings.embedding_selection_corpus_file_name
                ),
                batch_report_path=(
                    resolved_settings.temporal_batch_report_path
                ),
                runtime_root=(
                    resolved_settings.embedding_selection_runtime_root
                ),
                vector_cache_root=(
                    resolved_settings.embedding_selection_vector_cache_root
                ),
                embedding_manifest_path=(
                    resolved_settings.foundation_embedding_manifest_path
                ),
                index_report_path=(
                    resolved_settings.foundation_index_report_path
                ),
            ),
            manifest_catalog=DocumentManifestCatalog(
                resolved_settings.manifest_directory
            ),
            chunk_set_store=build_chunk_set_store(resolved_settings),
            index_config=index_config,
            search_backend=ElasticsearchSearchIndexBackend(
                url=resolved_settings.elasticsearch_url,
                request_timeout_seconds=(
                    index_config.request_timeout_seconds
                ),
            ),
        )
        result = service.publish(published_on=published_on)
    except (
        EmbeddingSelectionError,
        FoundationIndexBuildError,
        IndexConfigError,
        IndexFoundationError,
        OSError,
        SearchIndexError,
        ValueError,
    ) as error:
        payload: dict[str, object] = {
            "status": "FAILED",
            "error": type(error).__name__,
            "message": str(error),
        }
        if isinstance(error, FoundationIndexBuildError):
            payload["code"] = error.code
        print(json.dumps(payload, ensure_ascii=False), file=sys.stderr)
        return 1

    print(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main() -> None:
    raise SystemExit(run_cli())
