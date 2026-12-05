from __future__ import annotations

import json
from typing import Any

from app import gateway
from app.tools import KB, TOOLS


def _system_prompt() -> str:
    valid_keys = ", ".join(KB.keys())
    return (
        "You are a precise assistant with access to two tools:\n"
        "- calculator: evaluates arithmetic expressions (+ - * / ** % //).\n"
        f"- lookup: looks up company facts. Valid keys: {valid_keys}\n\n"
        "Always use lookup for company facts (prices, stock, employees, salaries, tax, shipping) "
        "and calculator for arithmetic. Do not guess or say data is missing without calling lookup.\n"
        "Output plain text JSON only. Do NOT use native function calling or tool-call syntax.\n"
        "Reply with EXACTLY ONE JSON object per turn, using one of these formats:\n"
        '{"tool": "calculator", "input": "2+2"}\n'
        '{"tool": "lookup", "input": "price_widget"}\n'
        '{"answer": "final answer as a plain number"}\n'
    )


def parse_action(text: str) -> dict[str, Any] | None:
    """Extract and parse the first JSON object from a model reply."""
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(text):
        if ch == "{":
            try:
                obj, _ = decoder.raw_decode(text, idx)
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                continue
    return None


async def run_agent(
    task: str,
    policy: str = "rules",
    max_steps: int = 8,
) -> dict[str, Any]:
    messages: list[dict[str, str]] = [
        {"role": "system", "content": _system_prompt()},
        {"role": "user", "content": task},
    ]

    tools_used: list[str] = []
    steps = 0
    cost_usd = 0.0
    latency_ms = 0.0
    tier = ""

    for _ in range(max_steps):
        try:
            res = await gateway.complete(
                messages,
                strategy=policy,
                has_tools=True,
                use_cache=False,
                allow_fallback=False,
            )
        except Exception as exc:
            return {
                "answer": "",
                "tools_used": tools_used,
                "steps": steps,
                "cost_usd": cost_usd,
                "latency_ms": latency_ms,
                "tier": tier,
                "error": str(exc),
            }

        steps += 1
        cost_usd += float(res["cost_usd"])
        latency_ms += float(res["latency_ms"])
        tier = str(res["tier"])
        reply = str(res["text"])

        action = parse_action(reply)
        if action is None:
            messages.append({"role": "assistant", "content": reply})
            messages.append(
                {
                    "role": "user",
                    "content": "Observation: invalid reply. Send one JSON object.",
                }
            )
            continue

        if "answer" in action:
            return {
                "answer": str(action["answer"]),
                "tools_used": tools_used,
                "steps": steps,
                "cost_usd": cost_usd,
                "latency_ms": latency_ms,
                "tier": tier,
                "error": None,
            }

        if "tool" in action:
            tool_name = str(action["tool"]).strip()
            tool_input = str(action.get("input", ""))
            if tool_name in TOOLS:
                tools_used.append(tool_name)
                obs = TOOLS[tool_name](tool_input)
            else:
                obs = f"error: unknown tool '{tool_name}'. Valid tools: calculator, lookup"
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"Observation: {obs}"})
            continue

        messages.append({"role": "assistant", "content": reply})
        messages.append(
            {
                "role": "user",
                "content": "Observation: invalid reply. Send one JSON object.",
            }
        )

    return {
        "answer": "",
        "tools_used": tools_used,
        "steps": steps,
        "cost_usd": cost_usd,
        "latency_ms": latency_ms,
        "tier": tier,
        "error": "max_steps exceeded",
    }
