from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Any

import httpx

from app import config, router, store
from app.providers import call_model

_cache: dict[str, dict[str, Any]] = {}


def reset_cache() -> None:
    _cache.clear()


def _cache_key(tier: str, messages: list[dict[str, Any]]) -> str:
    payload = json.dumps([tier, messages], sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _is_recoverable(exc: Exception) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.TransportError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or 500 <= code < 600
    return False


def _retry_delay(exc: Exception, attempt_index: int) -> float:
    delay = config.RETRY_BASE_DELAY * (2**attempt_index)
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        retry_after_raw = exc.response.headers.get("Retry-After")
        if retry_after_raw is not None:
            try:
                retry_after = min(float(retry_after_raw), 30.0)
                if retry_after > delay:
                    delay = retry_after
            except ValueError:
                pass
    return delay


async def complete(
    messages: list[dict[str, Any]],
    strategy: str = "rules",
    has_tools: bool = False,
    log: bool = True,
    use_cache: bool = True,
    allow_fallback: bool = True,
) -> dict[str, Any]:
    chosen_tier, reason = router.choose(strategy, messages, has_tools)
    tiers = config.get_tiers()

    tier_order = [chosen_tier]
    if allow_fallback:
        other_tier = "strong" if chosen_tier == "cheap" else "cheap"
        tier_order.append(other_tier)

    last_exc: Exception | None = None
    total_attempts = 0

    for tier in tier_order:
        cfg = tiers[tier]
        is_fallback = tier != chosen_tier
        key = _cache_key(tier, messages)

        if use_cache and key in _cache:
            cached_val = _cache[key]
            result = {
                "text": cached_val["text"],
                "tokens_in": cached_val["tokens_in"],
                "tokens_out": cached_val["tokens_out"],
                "latency_ms": 0.0,
                "cost_usd": 0.0,
                "strategy": strategy,
                "reason": reason,
                "tier": tier,
                "model": cfg.model,
                "status": "ok",
                "cached": True,
                "fallback": is_fallback,
                "attempts": 0,
            }
            if log:
                store.log_run(
                    strategy=strategy,
                    tier=tier,
                    model=cfg.model,
                    reason=reason,
                    status="ok",
                    cached=True,
                    fallback=is_fallback,
                    attempts=0,
                    tokens_in=cached_val["tokens_in"],
                    tokens_out=cached_val["tokens_out"],
                    latency_ms=0.0,
                    cost_usd=0.0,
                )
            return result

        max_attempts = max(1, config.MAX_ATTEMPTS)
        for attempt_idx in range(max_attempts):
            total_attempts += 1
            attempts_on_tier = attempt_idx + 1
            try:
                provider_res = await call_model(cfg, messages)
                if use_cache:
                    _cache[key] = {
                        "text": provider_res["text"],
                        "tokens_in": provider_res["tokens_in"],
                        "tokens_out": provider_res["tokens_out"],
                    }
                result = {
                    **provider_res,
                    "strategy": strategy,
                    "reason": reason,
                    "tier": tier,
                    "model": cfg.model,
                    "status": "ok",
                    "cached": False,
                    "fallback": is_fallback,
                    "attempts": attempts_on_tier,
                }
                if log:
                    store.log_run(
                        strategy=strategy,
                        tier=tier,
                        model=cfg.model,
                        reason=reason,
                        status="ok",
                        cached=False,
                        fallback=is_fallback,
                        attempts=attempts_on_tier,
                        tokens_in=provider_res["tokens_in"],
                        tokens_out=provider_res["tokens_out"],
                        latency_ms=provider_res["latency_ms"],
                        cost_usd=provider_res["cost_usd"],
                    )
                return result
            except Exception as exc:
                last_exc = exc
                if not _is_recoverable(exc) or attempts_on_tier >= max_attempts:
                    break
                delay = _retry_delay(exc, attempt_idx)
                if delay > 0:
                    await asyncio.sleep(delay)

    error_detail = str(last_exc) if last_exc else "Unknown error"
    if isinstance(last_exc, httpx.HTTPStatusError) and last_exc.response.text:
        error_detail = f"{error_detail} | body: {last_exc.response.text[:300]}"

    if log:
        chosen_cfg = tiers[chosen_tier]
        store.log_run(
            strategy=strategy,
            tier=chosen_tier,
            model=chosen_cfg.model,
            reason=reason,
            status="error",
            cached=False,
            fallback=len(tier_order) > 1,
            attempts=total_attempts,
            tokens_in=0,
            tokens_out=0,
            latency_ms=0.0,
            cost_usd=0.0,
            error=error_detail,
        )
    raise RuntimeError(f"All provider attempts failed: {error_detail}") from last_exc
