from __future__ import annotations

import pytest

from app import gateway
from app.agent import parse_action, run_agent


def test_parse_action_with_surrounding_text():
    reply = 'Sure, let me check that.\n```json\n{"tool": "lookup", "input": "price_widget"}\n```\nThanks!'
    assert parse_action(reply) == {"tool": "lookup", "input": "price_widget"}
    assert parse_action("no json here") is None


@pytest.mark.asyncio
async def test_agent_scripted_sequence_and_invalid_json_recovery(monkeypatch):
    replies = iter(
        [
            "not valid json at all",
            '{"tool": "lookup", "input": "price_widget"}',
            '{"tool": "calculator", "input": "25 * 4"}',
            '{"answer": "100"}',
        ]
    )

    async def fake_call_model(cfg, messages, timeout=60.0):
        return {
            "text": next(replies),
            "tokens_in": 20,
            "tokens_out": 10,
            "latency_ms": 5.0,
            "cost_usd": 0.0001,
        }

    monkeypatch.setattr(gateway, "call_model", fake_call_model)
    result = await run_agent("What do 4 widgets cost?", policy="rules")

    assert result["error"] is None
    assert result["answer"] == "100"
    assert result["tools_used"] == ["lookup", "calculator"]
    assert result["steps"] == 4
    assert result["tier"] == "cheap"
    assert result["cost_usd"] == pytest.approx(0.0004)
