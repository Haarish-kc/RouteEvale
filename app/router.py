from __future__ import annotations

from typing import Any

# Code markers indicate programming or SQL tasks where a stronger model is safer.
CODE_MARKERS = (
    "```",
    "def ",
    "import ",
    "select * from",
    "=> ",
    "traceback",
)

# Keywords that signal multi-step reasoning, synthesis, or debugging.
HARD_KEYWORDS = (
    "step by step",
    "plan",
    "analyze",
    "analyse",
    "compare",
    "design",
    "debug",
    "prove",
    "optimize",
    "trade-off",
    "why",
    "total",
    "combined",
    "including",
    " then ",
)


def _extract_task_text(messages: list[dict[str, Any]]) -> str:
    """Return the first user message so routing ignores system prompts and later observations."""
    for msg in messages:
        if msg.get("role") == "user":
            return str(msg.get("content", ""))
    return ""


def route_rules(messages: list[dict[str, Any]]) -> tuple[str, str]:
    """Choose cheap or strong tier from the initial user task."""
    task = _extract_task_text(messages)
    lower = task.lower()

    # Rule 1: Long inputs usually carry dense context or multi-part instructions.
    if len(task) > 1500:
        return "strong", "long prompt"

    # Rule 2: Code snippets and stack traces benefit from stronger reasoning.
    for marker in CODE_MARKERS:
        if marker in lower:
            return "strong", "code present"

    # Rule 3: Reasoning/aggregation keywords suggest a harder task.
    for keyword in HARD_KEYWORDS:
        if keyword in lower:
            return "strong", f"hard keyword: {keyword.strip()}"

    # Rule 4: Default to the cheap tier for short, straightforward prompts.
    return "cheap", "short prompt, no hard keywords"


def choose(
    policy: str,
    messages: list[dict[str, Any]],
    has_tools: bool = False,
) -> tuple[str, str]:
    """Map a routing policy name to (tier, reason)."""
    if policy == "always_cheap":
        return "cheap", "forced"
    if policy == "always_strong":
        return "strong", "forced"
    if policy == "rules":
        return route_rules(messages)
    raise ValueError(f"Unknown policy: {policy}")
