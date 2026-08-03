"""Immutable per-document vector caches for resumable M8 evaluation."""

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from typing import Literal

import numpy as np
from alphalens_eval.embedding_selection import (
    EmbeddingSelectionCandidateConfig,
)

from alphalens_worker.model_eval.models import (
    CandidateRuntimeManifest,
    DocumentVectorCacheManifest,
    ModelRuntimeIntegrityError,
    build_document_vector_cache_directory,
    canonical_document_vector_cache_manifest_bytes,
    chunk_ids_sha256,
    parse_document_vector_cache_manifest_bytes,
    sha256_file,
    validate_document_vector_cache_manifest_identity,
)

VectorEncoder = Callable[
    [Sequence[str]],
    tuple[np.ndarray, tuple[int, ...]],
]


@dataclass(frozen=True)
class DocumentVectorCacheResult:
    """Verified vectors plus whether this invocation created the artifact."""

    status: Literal["STORED", "ALREADY_PRESENT"]
    manifest: DocumentVectorCacheManifest
    vectors: np.ndarray
    cache_directory: Path


class DocumentVectorCache:
    """Create or verify one immutable vector array per canonical document."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    def load_or_create(
        self,
        *,
        candidate: EmbeddingSelectionCandidateConfig,
        runtime_manifest: CandidateRuntimeManifest,
        document_id: str,
        chunk_set_hash: str,
        chunk_config_fingerprint: str,
        chunk_ids: tuple[str, ...],
        texts: tuple[str, ...],
        encoder: VectorEncoder,
    ) -> DocumentVectorCacheResult:
        if not chunk_ids or len(chunk_ids) != len(texts):
            raise ModelRuntimeIntegrityError(
                "Vector cache requires one non-empty text per ordered Chunk ID."
            )
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ModelRuntimeIntegrityError("Vector cache Chunk IDs must be unique.")
        if any(not text for text in texts):
            raise ModelRuntimeIntegrityError("Vector cache inputs cannot contain empty text.")

        directory = build_document_vector_cache_directory(
            self._root,
            candidate_config_fingerprint=candidate.fingerprint,
            runtime_fingerprint=runtime_manifest.fingerprint,
            document_id=document_id,
            chunk_set_hash=chunk_set_hash,
        )
        manifest_path = directory / "cache-manifest.json"
        if manifest_path.is_file():
            return self._load(
                directory,
                candidate=candidate,
                runtime_manifest=runtime_manifest,
                document_id=document_id,
                chunk_set_hash=chunk_set_hash,
                chunk_config_fingerprint=chunk_config_fingerprint,
                chunk_ids=chunk_ids,
            )
        if directory.exists():
            raise ModelRuntimeIntegrityError(f"Partial vector cache already exists at {directory}.")

        started = perf_counter()
        vectors, token_counts = encoder(texts)
        embedding_seconds = perf_counter() - started
        maximum_token_count = self._validate_generated_vectors(
            vectors,
            token_counts=token_counts,
            candidate=candidate,
            expected_count=len(chunk_ids),
        )
        vectors = np.ascontiguousarray(vectors, dtype=np.float32)

        directory.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(
            prefix=f".{document_id}.",
            dir=directory.parent,
        ) as temporary_directory:
            staging = Path(temporary_directory) / "cache"
            staging.mkdir()
            vector_path = staging / "vectors.npy"
            with vector_path.open("xb") as output:
                np.save(output, vectors, allow_pickle=False)
                output.flush()
                os.fsync(output.fileno())
            manifest = DocumentVectorCacheManifest(
                schema_version="1.0",
                cache_version="embedding-selection-vector-cache-v1",
                candidate_id=candidate.candidate_id,
                candidate_config_fingerprint=candidate.fingerprint,
                runtime_fingerprint=runtime_manifest.fingerprint,
                document_id=document_id,
                chunk_set_hash=chunk_set_hash,
                chunk_config_fingerprint=chunk_config_fingerprint,
                vector_file_name="vectors.npy",
                vector_file_sha256=sha256_file(vector_path),
                vector_file_size_bytes=vector_path.stat().st_size,
                chunk_ids_sha256=chunk_ids_sha256(chunk_ids),
                vector_count=len(chunk_ids),
                dimensions=candidate.dimensions,
                maximum_token_count=maximum_token_count,
                truncated_input_count=0,
                normalized_vectors=True,
                embedding_seconds=embedding_seconds,
            )
            manifest_path = staging / "cache-manifest.json"
            with manifest_path.open("xb") as output:
                output.write(canonical_document_vector_cache_manifest_bytes(manifest))
                output.flush()
                os.fsync(output.fileno())
            os.replace(staging, directory)

        stored = self._load(
            directory,
            candidate=candidate,
            runtime_manifest=runtime_manifest,
            document_id=document_id,
            chunk_set_hash=chunk_set_hash,
            chunk_config_fingerprint=chunk_config_fingerprint,
            chunk_ids=chunk_ids,
        )
        return DocumentVectorCacheResult(
            status="STORED",
            manifest=stored.manifest,
            vectors=stored.vectors,
            cache_directory=stored.cache_directory,
        )

    def load_existing(
        self,
        *,
        candidate: EmbeddingSelectionCandidateConfig,
        runtime_manifest: CandidateRuntimeManifest,
        document_id: str,
        chunk_set_hash: str,
        chunk_config_fingerprint: str,
        chunk_ids: tuple[str, ...],
    ) -> DocumentVectorCacheResult:
        """Load one complete cache without permitting an implicit model run."""

        directory = build_document_vector_cache_directory(
            self._root,
            candidate_config_fingerprint=candidate.fingerprint,
            runtime_fingerprint=runtime_manifest.fingerprint,
            document_id=document_id,
            chunk_set_hash=chunk_set_hash,
        )
        if not directory.is_dir():
            raise ModelRuntimeIntegrityError(
                f"Selected vector cache is missing for {document_id}."
            )
        return self._load(
            directory,
            candidate=candidate,
            runtime_manifest=runtime_manifest,
            document_id=document_id,
            chunk_set_hash=chunk_set_hash,
            chunk_config_fingerprint=chunk_config_fingerprint,
            chunk_ids=chunk_ids,
        )

    def _load(
        self,
        directory: Path,
        *,
        candidate: EmbeddingSelectionCandidateConfig,
        runtime_manifest: CandidateRuntimeManifest,
        document_id: str,
        chunk_set_hash: str,
        chunk_config_fingerprint: str,
        chunk_ids: tuple[str, ...],
    ) -> DocumentVectorCacheResult:
        expected_files = {
            "cache-manifest.json",
            "vectors.npy",
        }
        actual_files = {
            path.relative_to(directory).as_posix()
            for path in directory.rglob("*")
            if path.is_file()
        }
        if actual_files != expected_files:
            raise ModelRuntimeIntegrityError("Vector cache contains missing or unexpected files.")
        manifest = parse_document_vector_cache_manifest_bytes(
            (directory / "cache-manifest.json").read_bytes()
        )
        validate_document_vector_cache_manifest_identity(
            manifest,
            candidate=candidate,
            runtime_fingerprint=runtime_manifest.fingerprint,
            document_id=document_id,
            chunk_set_hash=chunk_set_hash,
            chunk_config_fingerprint=chunk_config_fingerprint,
            chunk_ids=chunk_ids,
        )
        vector_path = directory / manifest.vector_file_name
        if (
            vector_path.stat().st_size != manifest.vector_file_size_bytes
            or sha256_file(vector_path) != manifest.vector_file_sha256
        ):
            raise ModelRuntimeIntegrityError(
                "Vector bytes conflict with the canonical Cache Manifest."
            )
        try:
            vectors = np.load(vector_path, allow_pickle=False)
        except (OSError, ValueError) as error:
            raise ModelRuntimeIntegrityError(
                "Vector cache is not a valid non-pickle NumPy array."
            ) from error
        self._validate_stored_vectors(
            vectors,
            candidate=candidate,
            expected_count=len(chunk_ids),
        )
        vectors.setflags(write=False)
        return DocumentVectorCacheResult(
            status="ALREADY_PRESENT",
            manifest=manifest,
            vectors=vectors,
            cache_directory=directory,
        )

    @staticmethod
    def _validate_generated_vectors(
        vectors: np.ndarray,
        *,
        token_counts: tuple[int, ...],
        candidate: EmbeddingSelectionCandidateConfig,
        expected_count: int,
    ) -> int:
        if len(token_counts) != expected_count or not token_counts:
            raise ModelRuntimeIntegrityError(
                "Embedding token counts do not match ordered Chunk IDs."
            )
        maximum_token_count = max(token_counts)
        if min(token_counts) < 1 or maximum_token_count > candidate.max_length:
            raise ModelRuntimeIntegrityError(
                "Embedding token counts violate the frozen max length."
            )
        DocumentVectorCache._validate_stored_vectors(
            vectors,
            candidate=candidate,
            expected_count=expected_count,
        )
        return maximum_token_count

    @staticmethod
    def _validate_stored_vectors(
        vectors: np.ndarray,
        *,
        candidate: EmbeddingSelectionCandidateConfig,
        expected_count: int,
    ) -> None:
        if vectors.dtype != np.float32:
            raise ModelRuntimeIntegrityError("Vector cache dtype must be float32.")
        if vectors.shape != (expected_count, candidate.dimensions):
            raise ModelRuntimeIntegrityError("Vector cache shape conflicts with its frozen inputs.")
        if not np.isfinite(vectors).all():
            raise ModelRuntimeIntegrityError("Vector cache contains non-finite values.")
        norms = np.linalg.norm(vectors, axis=1)
        if np.any(norms == 0) or not np.allclose(
            norms,
            1,
            rtol=0,
            atol=2e-5,
        ):
            raise ModelRuntimeIntegrityError(
                "Vector cache contains zero or non-normalized vectors."
            )
