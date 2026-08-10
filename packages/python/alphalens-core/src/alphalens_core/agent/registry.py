"""Allowlisted M14 typed-tool registry with independent timeouts."""

from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import dataclass
from datetime import date
from time import perf_counter
from typing import Protocol

from pydantic import JsonValue

from alphalens_core.agent.models import (
    AgentContractError,
    SingleAgentConfig,
    ToolInput,
    ToolName,
    ToolOutput,
    validate_tool_input,
    validate_tool_output,
)


class AgentToolExecutionError(RuntimeError):
    """Stable typed-tool execution failure."""

    def __init__(self, *, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class AgentToolTimeoutError(AgentToolExecutionError):
    """Raised when one allowlisted tool exceeds its independent timeout."""


@dataclass(frozen=True)
class ToolExecutionContext:
    """Prior validated outputs available to a dependent tool."""

    results: Mapping[str, ToolOutput]
    task_id: str | None = None
    call_id: str | None = None
    retry_count: int = 0
    published_from: date | None = None
    published_to: date | None = None
    query_bundle_fingerprint: str | None = None

    def require(self, call_id: str) -> ToolOutput:
        try:
            return self.results[call_id]
        except KeyError as error:
            raise AgentToolExecutionError(
                code="agent_tool_dependency_missing",
                message=f"required prior tool call {call_id} is unavailable",
            ) from error


class TypedToolAdapter(Protocol):
    """One server-owned implementation for a fixed typed tool."""

    @property
    def name(self) -> ToolName: ...

    def invoke(
        self,
        arguments: ToolInput,
        context: ToolExecutionContext,
    ) -> ToolOutput: ...


@dataclass(frozen=True)
class ToolExecutionOutcome:
    """Validated execution result returned to the Agent state machine."""

    tool_name: ToolName
    input_value: ToolInput
    output_value: ToolOutput
    duration_milliseconds: float


class TypedToolRegistry:
    """Execute exactly the four M14 tools and reject all other names."""

    def __init__(
        self,
        *,
        config: SingleAgentConfig,
        adapters: tuple[TypedToolAdapter, ...],
    ) -> None:
        self._config = config
        adapter_names = tuple(adapter.name for adapter in adapters)
        configured_names = tuple(tool.name for tool in config.tools)
        if adapter_names != configured_names:
            raise AgentContractError(
                "typed-tool adapters must match the Config order exactly"
            )
        if len(adapter_names) != len(set(adapter_names)):
            raise AgentContractError("typed-tool adapter names must be unique")
        self._adapters = {adapter.name: adapter for adapter in adapters}
        self._executor = ThreadPoolExecutor(
            max_workers=len(adapters),
            thread_name_prefix="alphalens-tool",
        )

    def execute(
        self,
        *,
        tool_name: ToolName,
        arguments: dict[str, JsonValue],
        context: ToolExecutionContext,
    ) -> ToolExecutionOutcome:
        """Validate input, enforce timeout, and validate output."""

        input_value = validate_tool_input(tool_name, arguments)
        adapter = self._adapters.get(tool_name)
        if adapter is None:
            raise AgentToolExecutionError(
                code="agent_tool_not_allowlisted",
                message=f"tool {tool_name} is not registered",
            )
        policy = self._config.tool_policy(tool_name)
        started = perf_counter()
        future = self._executor.submit(
            adapter.invoke,
            input_value,
            context,
        )
        try:
            raw_output = future.result(timeout=policy.timeout_seconds)
        except TimeoutError as error:
            future.cancel()
            raise AgentToolTimeoutError(
                code="agent_tool_timeout",
                message=(
                    f"{tool_name} exceeded its "
                    f"{policy.timeout_seconds}s timeout"
                ),
            ) from error
        except AgentToolExecutionError:
            raise
        except Exception as error:
            raise AgentToolExecutionError(
                code="agent_tool_execution_failed",
                message=f"{tool_name} failed inside its bounded Adapter",
            ) from error
        output_value = validate_tool_output(tool_name, raw_output)
        return ToolExecutionOutcome(
            tool_name=tool_name,
            input_value=input_value,
            output_value=output_value,
            duration_milliseconds=round(
                (perf_counter() - started) * 1_000,
                6,
            ),
        )

    def close(self) -> None:
        """Release registry worker threads."""

        self._executor.shutdown(wait=False, cancel_futures=True)
