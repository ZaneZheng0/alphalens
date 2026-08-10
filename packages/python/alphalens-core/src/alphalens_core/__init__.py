"""Shared primitives for AlphaLens."""

from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    DocumentObjectStore,
)
from alphalens_core.metadata import PackageMetadata
from alphalens_core.temporal import TemporalCorpusManifest

__all__ = [
    "DocumentManifest",
    "DocumentManifestCatalog",
    "DocumentObjectStore",
    "PackageMetadata",
    "TemporalCorpusManifest",
    "__version__",
]

__version__ = "0.1.0"
