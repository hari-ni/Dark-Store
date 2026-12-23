"""Load the single editable assumptions file."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ASSUMPTIONS_PATH = ROOT / "config" / "assumptions.json"


def load_assumptions(path: Path | str | None = None) -> dict[str, Any]:
    assumptions_path = Path(path) if path else DEFAULT_ASSUMPTIONS_PATH
    with assumptions_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if "label" not in data:
        raise ValueError("Assumptions file must include a placeholder label.")
    return data


def merge_assumptions(base: dict[str, Any], overrides: dict[str, Any] | None) -> dict[str, Any]:
    merged = deepcopy(base)
    if not overrides:
        return merged
    _deep_update(merged, overrides)
    return merged


def _deep_update(target: dict[str, Any], overrides: dict[str, Any]) -> None:
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            _deep_update(target[key], value)
        else:
            target[key] = value


def ride_budget_minutes(assumptions: dict[str, Any]) -> float:
    return (
        float(assumptions["delivery_promise_minutes"])
        - float(assumptions["pick_pack_minutes"])
        - float(assumptions["handover_minutes"])
    )
