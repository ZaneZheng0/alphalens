"""Filename-owned access to committed M8 selection configurations."""

import re
from pathlib import Path

from alphalens_eval.embedding_selection import (
    EmbeddingModelSelectionConfig,
    EmbeddingSelectionError,
    load_embedding_selection_config,
)

_CONFIG_FILE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.json$")


class EmbeddingSelectionConfigCatalog:
    """Load one canonical config without accepting an arbitrary caller path."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory.expanduser().resolve()

    @property
    def directory(self) -> Path:
        return self._directory

    def load_config(
        self,
        config_file_name: str,
    ) -> EmbeddingModelSelectionConfig:
        if _CONFIG_FILE_PATTERN.fullmatch(config_file_name) is None:
            raise EmbeddingSelectionError("config_file_name must be a safe JSON filename")
        path = (self._directory / config_file_name).resolve()
        try:
            path.relative_to(self._directory)
        except ValueError as error:
            raise EmbeddingSelectionError(
                "config_file_name escapes the configured catalog"
            ) from error
        return load_embedding_selection_config(path)
