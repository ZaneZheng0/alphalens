"""Git identity guard for immutable local acceptance execution."""

from __future__ import annotations

import subprocess
from collections.abc import Collection, Sequence
from pathlib import Path


class ReleaseIdentityError(RuntimeError):
    """Raised when an acceptance run cannot be bound to a clean code revision."""


def require_release_execution_commit(
    root: Path,
    *,
    allowed_dirty_paths: Collection[str] = (),
) -> str:
    """Return HEAD when only explicitly allowed generated artifacts are dirty."""

    repository = root.resolve()
    allowed = {_normalize_path(value) for value in allowed_dirty_paths}
    changed: set[str] = set()
    changed.update(_git_paths(repository, ("diff", "--name-only", "-z")))
    changed.update(
        _git_paths(repository, ("diff", "--cached", "--name-only", "-z"))
    )
    changed.update(
        _git_paths(repository, ("ls-files", "--others", "--exclude-standard", "-z"))
    )
    unexpected = tuple(sorted(changed - allowed))
    if unexpected:
        rendered = ", ".join(unexpected)
        raise ReleaseIdentityError(
            "Acceptance execution requires committed code and Config; unexpected "
            f"worktree paths: {rendered}."
        )

    commit = _git_text(repository, ("rev-parse", "HEAD"))
    if len(commit) != 40 or any(value not in "0123456789abcdef" for value in commit):
        raise ReleaseIdentityError("Git HEAD is not a full lowercase SHA-1.")
    return commit


def _git_paths(root: Path, arguments: Sequence[str]) -> tuple[str, ...]:
    process = subprocess.run(
        ("git", *arguments),
        cwd=root,
        check=False,
        capture_output=True,
    )
    if process.returncode != 0:
        detail = process.stderr.decode("utf-8", errors="replace").strip()
        raise ReleaseIdentityError(
            f"Git command failed: git {' '.join(arguments)}: {detail}"
        )
    return tuple(
        _normalize_path(value.decode("utf-8"))
        for value in process.stdout.split(b"\0")
        if value
    )


def _git_text(root: Path, arguments: Sequence[str]) -> str:
    process = subprocess.run(
        ("git", *arguments),
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if process.returncode != 0:
        raise ReleaseIdentityError(
            f"Git command failed: git {' '.join(arguments)}: "
            f"{process.stderr.strip()}"
        )
    return process.stdout.strip()


def _normalize_path(value: str) -> str:
    return value.replace("\\", "/").removeprefix("./")
