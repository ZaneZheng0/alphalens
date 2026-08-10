from datetime import date
from pathlib import Path

import pytest
from alphalens_core.agent import load_single_agent_config
from alphalens_core.retrieval import load_controlled_retrieval_config
from alphalens_eval import (
    AgentEvalIntegrityError,
    evaluate_agent_dataset,
    load_agent_eval_dataset,
    load_agent_eval_report,
    validate_agent_eval_report,
)


def test_committed_agent_eval_artifacts_recompute_exactly() -> None:
    root = _root()
    agent_config = load_single_agent_config(
        root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    retrieval_config = load_controlled_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    dataset = load_agent_eval_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "single-agent-tools-foundation-v1.json"
    )
    report = load_agent_eval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "single-agent-tools-foundation-v1.json"
    )
    cases = evaluate_agent_dataset(
        dataset,
        agent_config=agent_config,
        retrieval_config=retrieval_config,
    )

    validate_agent_eval_report(
        report,
        dataset=dataset,
        cases=cases,
        cancellation_recovery=report.cancellation_recovery,
        agent_config=agent_config,
        retrieval_config=retrieval_config,
    )
    assert report.executed_on == date(2026, 8, 4)
    assert report.status == "SINGLE_AGENT_FOUNDATION_VALID"
    assert report.aggregate.case_count == 12
    assert report.aggregate.passed_case_count == 12
    assert report.aggregate.route_accuracy == 1
    assert report.aggregate.tool_selection_accuracy == 1
    assert report.aggregate.tool_argument_exact_match == 1
    assert report.aggregate.over_limit_rate == 0
    assert report.aggregate.invalid_call_rate == 0
    assert report.aggregate.cancellation_recovery_rate == 1


def test_agent_eval_validation_rejects_cancellation_drift() -> None:
    root = _root()
    agent_config = load_single_agent_config(
        root / "configs" / "agent" / "single-agent-tools-v1.json"
    )
    retrieval_config = load_controlled_retrieval_config(
        root
        / "configs"
        / "retrieval"
        / "controlled-online-retrieval-v1.json"
    )
    dataset = load_agent_eval_dataset(
        root
        / "data"
        / "eval"
        / "gold"
        / "single-agent-tools-foundation-v1.json"
    )
    report = load_agent_eval_report(
        root
        / "data"
        / "eval"
        / "runs"
        / "single-agent-tools-foundation-v1.json"
    )
    cases = evaluate_agent_dataset(
        dataset,
        agent_config=agent_config,
        retrieval_config=retrieval_config,
    )
    drifted = report.cancellation_recovery.model_copy(
        update={
            "snapshot_recovered": False,
            "passed": False,
        },
    )

    with pytest.raises(AgentEvalIntegrityError):
        validate_agent_eval_report(
            report,
            dataset=dataset,
            cases=cases,
            cancellation_recovery=drifted,
            agent_config=agent_config,
            retrieval_config=retrieval_config,
        )


def _root() -> Path:
    return Path(__file__).resolve().parents[4]
