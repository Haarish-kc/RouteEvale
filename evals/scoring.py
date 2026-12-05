from __future__ import annotations

import re
from typing import Any

_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?\.?")


def last_number(text: str) -> float | None:
    """Extract the last numeric value from text, stripping commas and trailing periods."""
    matches = _NUMBER_RE.findall(text)
    if not matches:
        return None
    raw = matches[-1].replace(",", "").rstrip(".")
    try:
        return float(raw)
    except ValueError:
        return None


def score(task: dict[str, Any], result: dict[str, Any]) -> dict[str, bool]:
    """Score one agent run on answer accuracy, required tool usage, and step efficiency."""
    # Check 1: Final numeric answer matches expected within tolerance.
    num = last_number(str(result.get("answer", "")))
    answer_ok = num is not None and abs(num - float(task["expected"])) <= 0.01

    # Check 2: Every required tool was actually called (prevents lucky guesses).
    used = result.get("tools_used", [])
    tools_ok = all(tool in used for tool in task["required_tools"])

    # Check 3: Agent finished within the allowed step budget.
    steps = int(result.get("steps", 0))
    steps_ok = result.get("error") is None and steps <= int(task["min_steps"]) + 2

    return {
        "answer_ok": answer_ok,
        "tools_ok": tools_ok,
        "steps_ok": steps_ok,
        "passed": answer_ok and tools_ok and steps_ok,
    }
