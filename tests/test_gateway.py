from __future__ import annotations

import httpx
import pytest

from app import gateway, store


def _http_error(status_code: int, headers: dict[str, str] | None = None) -> httpx.HTTPStatusError:
    req = httpx.Request("POST", "https://example.com/v1/chat/completions")
    resp = httpx.Response(status_code, headers=headers or {}, request=req)
    return httpx.HTTPStatusError(f"HTTP {status_code}", request=req, response=resp)


@pytest.mark.asyncio
async def test_two_429s_then_success(monkeypatch):
    calls = 0

    async def fake_call_model(cfg, messages, timeout=60.0):
        nonlocal calls
        calls += 1
        if calls < 3:
            raise _http_error(429)
        return {
            "text": "ok after retries",
            "tokens_in": 10,
            "tokens_out": 5,
            "latency_ms": 12.0,
            "cost_usd": 0.0001,
        }

    monkeypatch.setattr(gateway, "call_model", fake_call_model)
    res = await gateway.complete(
        [{"role": "user", "content": "hi"}],
        strategy="always_cheap",
    )
    assert res["attempts"] == 3
    assert res["text"] == "ok after retries"
    assert res["fallback"] is False


@pytest.mark.asyncio
async def test_503_cheap_falls_back_to_strong(monkeypatch):
    seen_tiers: list[str] = []

    async def fake_call_model(cfg, messages, timeout=60.0):
        seen_tiers.append(cfg.tier)
        if cfg.tier == "cheap":
            raise _http_error(503)
        return {
            "text": "from strong",
            "tokens_in": 10,
            "tokens_out": 5,
            "latency_ms": 20.0,
            "cost_usd": 0.0002,
        }

    monkeypatch.setattr(gateway, "call_model", fake_call_model)
    res = await gateway.complete(
        [{"role": "user", "content": "hi"}],
        strategy="always_cheap",
    )
    assert res["tier"] == "strong"
    assert res["fallback"] is True
    assert res["text"] == "from strong"
    assert seen_tiers == ["cheap", "cheap", "cheap", "strong"]


@pytest.mark.asyncio
async def test_401_not_retried_and_logged_as_error(monkeypatch):
    calls = 0

    async def fake_call_model(cfg, messages, timeout=60.0):
        nonlocal calls
        calls += 1
        raise _http_error(401)

    monkeypatch.setattr(gateway, "call_model", fake_call_model)
    with pytest.raises(RuntimeError):
        await gateway.complete(
            [{"role": "user", "content": "hi"}],
            strategy="always_cheap",
            allow_fallback=False,
        )

    assert calls == 1
    rows = store.summary()
    assert len(rows) == 1
    assert rows[0]["errors"] == 1
    assert rows[0]["requests"] == 1


@pytest.mark.asyncio
async def test_repeated_request_is_cache_hit_with_zero_cost(monkeypatch):
    calls = 0

    async def fake_call_model(cfg, messages, timeout=60.0):
        nonlocal calls
        calls += 1
        return {
            "text": "cached reply",
            "tokens_in": 12,
            "tokens_out": 6,
            "latency_ms": 15.0,
            "cost_usd": 0.0003,
        }

    monkeypatch.setattr(gateway, "call_model", fake_call_model)
    msgs = [{"role": "user", "content": "hello cache"}]

    first = await gateway.complete(msgs, strategy="always_cheap")
    second = await gateway.complete(msgs, strategy="always_cheap")

    assert calls == 1
    assert first["cached"] is False
    assert second["cached"] is True
    assert second["cost_usd"] == 0.0
    assert second["latency_ms"] == 0.0
    assert second["attempts"] == 0

    rows = store.summary()
    assert rows[0]["requests"] == 2
    assert rows[0]["cache_hits"] == 1
