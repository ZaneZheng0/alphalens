"""Dependency-free deterministic budget counting for chunk boundaries."""

import math
import re
import unicodedata

from alphalens_core.chunks.models import BudgetTokenizerConfig

_BUDGET_PART_PATTERN = re.compile(
    r"[A-Za-z0-9]+|"
    r"[\u3400-\u4dbf\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]|"
    r"[^\s]",
)


class UnicodeBudgetTokenizer:
    """Count model-independent units without claiming exact model tokens."""

    def __init__(self, config: BudgetTokenizerConfig) -> None:
        self._config = config

    @property
    def config(self) -> BudgetTokenizerConfig:
        return self._config

    def count(self, text: str) -> int:
        """Return deterministic Unicode budget units."""

        normalized = unicodedata.normalize("NFC", text)
        total = 0
        for match in _BUDGET_PART_PATTERN.finditer(normalized):
            value = match.group(0)
            if value.isascii() and value.isalnum():
                total += max(
                    1,
                    math.ceil(len(value) / self._config.ascii_characters_per_unit),
                )
            else:
                total += 1
        return total
