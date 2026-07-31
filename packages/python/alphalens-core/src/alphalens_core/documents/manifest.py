"""Safe loading and lookup for versioned public-document manifests."""

import json
import re
from pathlib import Path

from pydantic import ValidationError

from alphalens_core.documents.models import DocumentManifest

_MANIFEST_FILE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{1,180}\.json$")


class ManifestCatalogError(ValueError):
    """Raised when a manifest catalog is unsafe, invalid, or ambiguous."""


class ManifestNotFoundError(LookupError):
    """Raised when a requested manifest or document does not exist."""


class DocumentManifestCatalog:
    """Read immutable manifest metadata from one configured directory."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory.expanduser().resolve()

    @property
    def directory(self) -> Path:
        return self._directory

    def load_manifest(self, manifest_file_name: str) -> DocumentManifest:
        """Load one safe filename without accepting a caller-provided path."""

        manifest_path = self._resolve_manifest_path(manifest_file_name)
        if not manifest_path.is_file():
            raise ManifestNotFoundError(
                f"Manifest {manifest_file_name!r} does not exist in the configured catalog."
            )

        try:
            payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ManifestCatalogError(
                f"Manifest {manifest_file_name!r} cannot be read as UTF-8 JSON."
            ) from error

        try:
            return DocumentManifest.model_validate(payload)
        except ValidationError as error:
            raise ManifestCatalogError(
                f"Manifest {manifest_file_name!r} does not satisfy schema 1.0."
            ) from error

    def list_manifests(self) -> list[DocumentManifest]:
        """Load all JSON manifests and reject duplicate stable identifiers."""

        if not self._directory.is_dir():
            raise ManifestCatalogError(
                f"Manifest directory {self._directory} does not exist."
            )

        manifests = [
            self.load_manifest(path.name)
            for path in sorted(self._directory.glob("*.json"))
            if path.is_file()
        ]
        manifest_ids: set[str] = set()
        document_ids: set[str] = set()

        for manifest in manifests:
            if manifest.manifest_id in manifest_ids:
                raise ManifestCatalogError(
                    f"Duplicate manifest_id {manifest.manifest_id!r}."
                )
            if manifest.document.document_id in document_ids:
                raise ManifestCatalogError(
                    f"Duplicate document_id {manifest.document.document_id!r}."
                )
            manifest_ids.add(manifest.manifest_id)
            document_ids.add(manifest.document.document_id)

        return manifests

    def get_by_document_id(self, document_id: str) -> DocumentManifest:
        """Resolve a stable document ID from the configured catalog."""

        matches = [
            manifest
            for manifest in self.list_manifests()
            if manifest.document.document_id == document_id
        ]
        if not matches:
            raise ManifestNotFoundError(
                f"Document {document_id!r} does not exist in the manifest catalog."
            )
        if len(matches) > 1:
            raise ManifestCatalogError(f"Document {document_id!r} is ambiguous.")
        return matches[0]

    def _resolve_manifest_path(self, manifest_file_name: str) -> Path:
        if not _MANIFEST_FILE_PATTERN.fullmatch(manifest_file_name):
            raise ManifestCatalogError("manifest_file_name must be a safe JSON filename")

        candidate = (self._directory / manifest_file_name).resolve()
        try:
            candidate.relative_to(self._directory)
        except ValueError as error:
            raise ManifestCatalogError(
                "manifest_file_name escapes the configured catalog"
            ) from error
        return candidate
