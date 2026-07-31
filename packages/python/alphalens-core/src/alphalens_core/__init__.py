"""Shared primitives for AlphaLens."""

from alphalens_core.documents import (
    DocumentManifest,
    DocumentManifestCatalog,
    DocumentObjectStore,
)
from alphalens_core.metadata import PackageMetadata

__all__ = [
    "DocumentManifest",
    "DocumentManifestCatalog",
    "DocumentObjectStore",
    "PackageMetadata",
    "__version__",
]

__version__ = "0.1.0"
