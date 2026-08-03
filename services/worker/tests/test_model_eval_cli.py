from pathlib import Path

from alphalens_worker.model_eval.cli import run_cli
from alphalens_worker.settings import WorkerSettings


def test_model_eval_cli_rejects_unsafe_config_filename(
    tmp_path: Path,
    capsys,
) -> None:
    settings = _settings(tmp_path)

    exit_code = run_cli(
        ["--config", "../escape.json", "prepare"],
        settings=settings,
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert '"status": "FAILED"' in captured.err
    assert "safe JSON filename" in captured.err


def test_model_eval_cli_rejects_non_frozen_commit_before_model_access(
    tmp_path: Path,
    capsys,
) -> None:
    settings = _settings(tmp_path)
    source = _repository_root() / "configs" / "eval" / "embedding-model-selection-onnx-int8-v1.json"
    settings.embedding_selection_config_directory.mkdir(
        parents=True,
        exist_ok=True,
    )
    (settings.embedding_selection_config_directory / source.name).write_bytes(source.read_bytes())

    exit_code = run_cli(
        ["run", "--experiment-commit", "not-a-full-sha"],
        settings=settings,
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "full lowercase Git SHA" in captured.err
    assert not settings.embedding_selection_report_path.exists()
    assert not settings.embedding_selection_vector_cache_root.exists()


def _settings(root: Path) -> WorkerSettings:
    return WorkerSettings(
        environment="test",
        manifest_directory=root / "manifests",
        local_object_store_root=root / "objects",
        temporal_corpus_directory=root / "corpora",
        temporal_batch_report_path=root / "batch.json",
        embedding_selection_config_directory=root / "configs",
        embedding_selection_runtime_root=root / "runtimes",
        embedding_selection_vector_cache_root=root / "vectors",
        embedding_selection_dataset_path=root / "dataset.json",
        embedding_selection_lexical_config_path=root / "lexical.json",
        embedding_selection_lexical_report_path=root / "lexical-report.json",
        embedding_selection_report_path=root / "selection-report.json",
        embedding_selection_repository_root=root,
    )


def _repository_root() -> Path:
    return Path(__file__).resolve().parents[3]
