"""Bounded M15 Answer Provider execution and validation pipeline."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError

from alphalens_core.answer.models import (
    AnswerContractError,
    AnswerInputPack,
    AnswerPipelineResult,
    ResearchAnswerCandidate,
    StructuredAnswerConfig,
)
from alphalens_core.answer.provider import (
    AnswerProviderAdapter,
    AnswerProviderExecutionError,
)
from alphalens_core.answer.validation import validate_and_resolve_answer


class AnswerPipeline:
    """Run one provider once, then fail closed through deterministic validators."""

    def __init__(
        self,
        *,
        config: StructuredAnswerConfig,
        provider: AnswerProviderAdapter,
    ) -> None:
        if provider.provider_id != config.provider.provider_id:
            raise AnswerContractError(
                "Answer Provider does not match the frozen Config"
            )
        self._config = config
        self._provider = provider
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="alphalens-answer",
        )

    @property
    def config(self) -> StructuredAnswerConfig:
        return self._config

    def run(self, value: AnswerInputPack) -> AnswerPipelineResult:
        """Generate exactly once and return only validated output."""

        candidate = self.generate(value)
        return self.validate(value, candidate)

    def generate(self, value: AnswerInputPack) -> ResearchAnswerCandidate:
        """Run the configured provider exactly once after identity checks."""

        if (
            value.agent_config_fingerprint
            != self._config.upstream.agent_config_fingerprint
        ):
            raise AnswerContractError(
                "Answer input does not match the frozen Agent Config"
            )
        for calculation in value.calculation_evidence:
            if (
                calculation.market_data_fingerprint
                != self._config.upstream.market_data_fingerprint
                or calculation.market_data_dataset_version
                != self._config.upstream.market_data_dataset_version
            ):
                raise AnswerContractError(
                    "Answer calculation does not match the frozen market snapshot"
                )
        future = self._executor.submit(self._provider.generate, value)
        try:
            candidate = future.result(
                timeout=self._config.provider.timeout_seconds
            )
        except TimeoutError as error:
            future.cancel()
            raise AnswerProviderExecutionError(
                code="answer_provider_timeout",
                message=(
                    "Answer Provider exceeded its configured timeout"
                ),
            ) from error
        except AnswerProviderExecutionError:
            raise
        except Exception as error:
            raise AnswerProviderExecutionError(
                code="answer_provider_execution_failed",
                message="Answer Provider failed inside its bounded Adapter",
            ) from error
        return candidate

    def validate(
        self,
        value: AnswerInputPack,
        candidate: ResearchAnswerCandidate,
    ) -> AnswerPipelineResult:
        """Run deterministic validators without invoking the provider again."""

        return validate_and_resolve_answer(
            config=self._config,
            input_pack=value,
            candidate=candidate,
        )

    def close(self) -> None:
        """Release the provider executor."""

        self._executor.shutdown(wait=False, cancel_futures=True)
