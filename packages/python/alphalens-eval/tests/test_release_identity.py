from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from alphalens_eval.release_identity import (
    ReleaseIdentityError,
    require_release_execution_commit,
)


def test_release_execution_commit_rejects_uncommitted_code_but_allows_reports(
    tmp_path: Path,
) -> None:
    _git(tmp_path, "init")
    _git(tmp_path, "config", "user.email", "alphalens@example.test")
    _git(tmp_path, "config", "user.name", "AlphaLens Test")
    source = tmp_path / "source.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "source.py")
    _git(tmp_path, "commit", "-m", "fixture")
    expected = _git(tmp_path, "rev-parse", "HEAD")

    assert require_release_execution_commit(tmp_path) == expected

    report = tmp_path / "data" / "report.json"
    report.parent.mkdir(parents=True)
    report.write_text("{}\n", encoding="utf-8")
    assert (
        require_release_execution_commit(
            tmp_path,
            allowed_dirty_paths={"data/report.json"},
        )
        == expected
    )

    source.write_text("VALUE = 2\n", encoding="utf-8")
    with pytest.raises(ReleaseIdentityError, match=r"source\.py"):
        require_release_execution_commit(
            tmp_path,
            allowed_dirty_paths={"data/report.json"},
        )


def _git(root: Path, *arguments: str) -> str:
    return subprocess.run(
        ("git", *arguments),
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()
