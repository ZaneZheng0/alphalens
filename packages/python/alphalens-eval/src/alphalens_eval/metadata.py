"""Typed metadata for the evaluation package bootstrap."""

from pydantic import BaseModel, ConfigDict


class EvaluationPackageInfo(BaseModel):
    """Describes the evaluation package without defining RAG metrics yet."""

    model_config = ConfigDict(frozen=True)

    name: str = "alphalens-eval"
    version: str = "0.1.0"
    live_model_tests_enabled: bool = False
