from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from app.config import ModelCfg

_last_call_at: dict[str, float] = {}
_tier_locks: dict[str, asyncio.Lock] = {}


def _get_lock(tier: str) -> asyncio.Lock:
    lock = _tier_locks.get(tier)
    if lock is None:
        lock = asyncio.Lock()
        _tier_locks[tier] = lock
    return lock


def compute_cost(tokens_in: int, tokens_out: int, cfg: ModelCfg) -> float:
    return (tokens_in * cfg.price_in + tokens_out * cfg.price_out) / 1_000_000


async def _throttle(cfg: ModelCfg) -> None:
    if cfg.min_interval <= 0:
        return
    async with _get_lock(cfg.tier):
        now = time.monotonic()
        last = _last_call_at.get(cfg.tier)
        if last is not None:
            wait = cfg.min_interval - (now - last)
            if wait > 0:
                await asyncio.sleep(wait)
        _last_call_at[cfg.tier] = time.monotonic()


async def call_model(
    cfg: ModelCfg,
    messages: list[dict[str, Any]],
    timeout: float = 60.0,
) -> dict[str, Any]:
    await _throttle(cfg)
    start = time.perf_counter()

    if cfg.base_url == "mock":
        last_content = str(messages[-1].get("content", "")) if messages else ""
        text = f"[mock:{cfg.tier}] {last_content[:80]}"
        tokens_in = sum(len(str(m.get("content", ""))) for m in messages) // 4
        tokens_out = len(text) // 4
        latency_ms = (time.perf_counter() - start) * 1000.0
        return {
            "text": text,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "latency_ms": latency_ms,
            "cost_usd": compute_cost(tokens_in, tokens_out, cfg),
        }

    url = f"{cfg.base_url.rstrip('/')}/chat/completions"
    headers = {"Authorization": f"Bearer {cfg.api_key}"}
    payload = {
        "model": cfg.model,
        "messages": messages,
        "temperature": 0,
    }

    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    latency_ms = (time.perf_counter() - start) * 1000.0
    content = data["choices"][0]["message"].get("content")
    text = "" if content is None else str(content)
    usage = data.get("usage") or {}
    tokens_in = int(usage.get("prompt_tokens", 0))
    tokens_out = int(usage.get("completion_tokens", 0))

    return {
        "text": text,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "latency_ms": latency_ms,
        "cost_usd": compute_cost(tokens_in, tokens_out, cfg),
    }
