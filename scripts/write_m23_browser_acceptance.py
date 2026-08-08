"""Validate measured browser observations and write canonical M23 evidence."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, cast

from alphalens_eval import (
    load_m23_operations_report,
    require_release_execution_commit,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT / "data" / "eval" / "runs" / "m23-browser-acceptance-v1.json"
OPERATIONS_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-document-operations-acceptance-v1.json"
)
EMPTY_COMPOSE_PATH = (
    ROOT / "data" / "eval" / "runs" / "m23-empty-compose-acceptance-v1.json"
)
REQUIRED_ROUTES = (
    "/research",
    "/tasks/",
    "/corrections",
    "/multimodal",
    "/foundation",
    "/eval",
    "/operations",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write or verify the measured M23 browser acceptance report."
    )
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument(
        "--executed-on",
        help="Execution date in YYYY-MM-DD; defaults to the current local date.",
    )
    arguments = parser.parse_args()

    if not arguments.write:
        payload = OUTPUT_PATH.read_bytes()
        existing_report = _mapping(json.loads(payload))
        _validate_report(existing_report)
        _require(
            payload == _canonical_bytes(existing_report),
            "canonical report bytes",
        )
        print(payload.decode("utf-8"), end="")
        return

    if arguments.input is None:
        raise SystemExit("--write requires --input")
    operations = load_m23_operations_report(OPERATIONS_PATH)
    empty = _mapping(json.loads(EMPTY_COMPOSE_PATH.read_text(encoding="utf-8")))
    git_commit = require_release_execution_commit(
        ROOT,
        allowed_dirty_paths={
            "data/eval/runs/m23-document-operations-acceptance-v1.json",
            "data/eval/runs/m23-empty-compose-acceptance-v1.json",
            "data/eval/runs/m23-browser-acceptance-v1.json",
        },
    )
    _require(operations.git_commit == git_commit, "operations Git identity")
    _require(empty.get("git_commit") == git_commit, "empty Compose Git identity")
    _require(empty.get("status") == "M23_EMPTY_COMPOSE_ACCEPTED", "empty Compose")

    source = _mapping(json.loads(arguments.input.read_text(encoding="utf-8")))
    raw_observations = _sequence(source.get("observations"))
    observations = tuple(
        sorted(
            (_validate_observation(_mapping(value)) for value in raw_observations),
            key=lambda value: (str(value["route"]), int(value["viewport_width"])),
        )
    )
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "report_id": "m23_browser_acceptance",
        "report_version": "m23_browser_acceptance_v1",
        "executed_on": _execution_date(arguments.executed_on).isoformat(),
        "git_commit": git_commit,
        "status": "M23_BROWSER_ACCEPTED",
        "all_routes_passed": True,
        "observations": observations,
        "production_approved": False,
        "limitations": [
            (
                "Browser acceptance covers the local Compose deployment and measured "
                "viewports, not every browser or production network condition."
            ),
            (
                "Protected Admin pages use the local signed Admin session and are not "
                "enterprise IAM evidence."
            ),
        ],
    }
    _validate_report(report)
    payload = _canonical_bytes(report)
    if OUTPUT_PATH.is_file() and OUTPUT_PATH.read_bytes() != payload:
        raise RuntimeError(f"Existing browser report conflicts with {OUTPUT_PATH}")
    if not OUTPUT_PATH.is_file():
        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_bytes(payload)
    print(payload.decode("utf-8"), end="")


def _validate_observation(value: Mapping[str, Any]) -> dict[str, Any]:
    route = _string(value, "route")
    width = _integer(value, "viewport_width")
    height = _integer(value, "viewport_height")
    document_width = _integer(value, "document_scroll_width")
    viewport_width = _integer(value, "viewport_client_width")
    _require(route.startswith("/"), "route shape")
    _require(width >= 320 and height >= 568, "viewport dimensions")
    _require(document_width <= viewport_width, f"measured overflow {route}/{width}")
    _require(value.get("horizontal_overflow") is False, "overflow flag")
    _require(_integer(value, "console_error_count") == 0, "console errors")
    _require(value.get("api_connected") is True, "API connectivity")
    return {
        "route": route,
        "viewport_width": width,
        "viewport_height": height,
        "document_scroll_width": document_width,
        "viewport_client_width": viewport_width,
        "horizontal_overflow": False,
        "console_error_count": 0,
        "api_connected": True,
        "page_title": _string(value, "page_title"),
        "page_marker": _string(value, "page_marker"),
    }


def _validate_report(value: Mapping[str, Any]) -> None:
    _require(value.get("status") == "M23_BROWSER_ACCEPTED", "report status")
    _require(value.get("all_routes_passed") is True, "aggregate status")
    _require(value.get("production_approved") is False, "production boundary")
    observations = tuple(
        _validate_observation(_mapping(item))
        for item in _sequence(value.get("observations"))
    )
    _require(len(observations) >= 14, "observation count")
    for required in REQUIRED_ROUTES:
        selected = tuple(
            item
            for item in observations
            if (
                str(item["route"]).startswith(required)
                if required == "/tasks/"
                else item["route"] == required
            )
        )
        widths = {int(item["viewport_width"]) for item in selected}
        _require(390 in widths, f"390px route {required}")
        _require(any(width >= 1200 for width in widths), f"desktop route {required}")


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode("utf-8")


def _mapping(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("Expected a JSON object")
    return cast(Mapping[str, Any], value)


def _sequence(value: object) -> tuple[object, ...]:
    if isinstance(value, list):
        return tuple(cast(list[object], value))
    if isinstance(value, tuple):
        return cast(tuple[object, ...], value)
    raise TypeError("Expected a JSON array")


def _string(value: Mapping[str, Any], key: str) -> str:
    nested = value.get(key)
    if not isinstance(nested, str) or not nested:
        raise TypeError(f"Expected non-empty string field {key}")
    return nested


def _integer(value: Mapping[str, Any], key: str) -> int:
    nested = value.get(key)
    if not isinstance(nested, int) or isinstance(nested, bool):
        raise TypeError(f"Expected integer field {key}")
    return nested


def _require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(f"M23 browser acceptance failed: {label}")


def _execution_date(value: str | None) -> date:
    if value is None:
        return date.today()
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise SystemExit("--executed-on must use YYYY-MM-DD") from error


if __name__ == "__main__":
    main()
