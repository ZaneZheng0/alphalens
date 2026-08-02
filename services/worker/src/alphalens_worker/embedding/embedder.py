"""Deterministic non-semantic fixture embedding adapter."""

import hashlib
import math

from alphalens_core.embeddings import EmbeddingConfig


class DeterministicFixtureEmbedder:
    """Generate stable normalized vectors solely for infrastructure tests."""

    def __init__(self, config: EmbeddingConfig) -> None:
        self._config = config

    @property
    def config(self) -> EmbeddingConfig:
        return self._config

    def embed(self, text: str) -> tuple[float, ...]:
        """Map exact UTF-8 text to a deterministic 1,024-dimensional unit vector."""

        if not text:
            raise ValueError("fixture embedding input cannot be empty")

        algorithm = self._config.algorithm
        seed = (
            algorithm.seed_domain.encode()
            + b"\0"
            + algorithm.version.encode()
            + b"\0"
            + text.encode()
        )
        raw_components: list[float] = []
        counter = 0
        while len(raw_components) < self._config.dimensions:
            digest = hashlib.sha256(
                seed + b"\0" + counter.to_bytes(4, byteorder="big", signed=False)
            ).digest()
            counter += 1
            for offset in range(0, len(digest), 2):
                unsigned = int.from_bytes(digest[offset : offset + 2], byteorder="big")
                raw_components.append((unsigned - 32_767.5) / 32_767.5)
                if len(raw_components) == self._config.dimensions:
                    break

        norm = math.sqrt(math.fsum(value * value for value in raw_components))
        if norm == 0:
            raise RuntimeError("fixture embedding algorithm produced a zero vector")
        decimals = algorithm.output_precision_decimals
        return tuple(round(value / norm, decimals) for value in raw_components)
