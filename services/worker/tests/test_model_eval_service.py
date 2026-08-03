import subprocess
from pathlib import Path

import pytest
from alphalens_worker.model_eval.service import (
    EmbeddingModelSelectionService,
    EmbeddingSelectionPaths,
    EmbeddingSelectionRunError,
)


def test_formal_run_requires_matching_clean_freeze_commit(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    repository.mkdir()
    _git(repository, "init")
    (repository / "freeze.txt").write_text("frozen\n", encoding="utf-8")
    _git(repository, "add", "freeze.txt")
    _git(
        repository,
        "-c",
        "user.name=AlphaLens Tests",
        "-c",
        "user.email=tests@alphalens.local",
        "commit",
        "-m",
        "freeze",
    )
    head = _git(repository, "rev-parse", "HEAD")
    service = EmbeddingModelSelectionService(
        paths=EmbeddingSelectionPaths(
            corpus_directory=tmp_path / "corpora",
            corpus_file_name="corpus.json",
            batch_report_path=tmp_path / "batch.json",
            dataset_path=tmp_path / "dataset.json",
            runtime_root=tmp_path / "runtimes",
            vector_cache_root=tmp_path / "vectors",
            lexical_config_path=tmp_path / "lexical.json",
            lexical_report_path=tmp_path / "lexical-report.json",
            selection_report_path=tmp_path / "selection-report.json",
            repository_root=repository,
        ),
        document_ir_store=object(),  # type: ignore[arg-type]
        chunk_set_store=object(),  # type: ignore[arg-type]
    )

    service._verify_frozen_repository(head)

    with pytest.raises(
        EmbeddingSelectionRunError,
        match="expected freeze commit",
    ):
        service._verify_frozen_repository("a" * 40)

    (repository / "freeze.txt").write_text(
        "dirty\n",
        encoding="utf-8",
    )
    with pytest.raises(EmbeddingSelectionRunError, match="clean Git"):
        service._verify_frozen_repository(head)


def _git(repository: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ("git", "-C", str(repository), *arguments),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    return completed.stdout.strip()
