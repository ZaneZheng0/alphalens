"""Safe filename-only access to committed temporal corpus artifacts."""

import re
from pathlib import Path

from alphalens_core.temporal.models import (
    TemporalCorpusError,
    TemporalCorpusManifest,
    load_temporal_corpus,
)

_CORPUS_FILE_PATTERN = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.json$"
)


class TemporalCorpusCatalog:
    """Load one canonical corpus without accepting an arbitrary caller path."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory.expanduser().resolve()

    @property
    def directory(self) -> Path:
        return self._directory

    def load_corpus(self, corpus_file_name: str) -> TemporalCorpusManifest:
        """Resolve a safe filename strictly inside the configured directory."""

        if _CORPUS_FILE_PATTERN.fullmatch(corpus_file_name) is None:
            raise TemporalCorpusError(
                "corpus_file_name must be a safe JSON filename"
            )
        path = (self._directory / corpus_file_name).resolve()
        try:
            path.relative_to(self._directory)
        except ValueError as error:
            raise TemporalCorpusError(
                "corpus_file_name escapes the configured catalog"
            ) from error
        return load_temporal_corpus(path)
