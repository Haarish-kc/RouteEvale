from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class ModelCfg:
    tier: str
    base_url: str
    model: str
    api_key: str
    price_in: float
    price_out: float
    min_interval: float


def _load_tier(
    tier: str,
    default_model: str,
    default_price_in: float,
    default_price_out: float,
) -> ModelCfg:
    prefix = tier.upper()
    return ModelCfg(
        tier=tier,
        base_url=os.getenv(f"{prefix}_BASE_URL", "mock").strip() or "mock",
        model=os.getenv(f"{prefix}_MODEL", default_model).strip() or default_model,
        api_key=os.getenv(f"{prefix}_API_KEY", "").strip(),
        price_in=float(os.getenv(f"{prefix}_PRICE_IN", str(default_price_in))),
        price_out=float(os.getenv(f"{prefix}_PRICE_OUT", str(default_price_out))),
        min_interval=float(os.getenv(f"{prefix}_MIN_INTERVAL", "0")),
    )


def get_tiers() -> dict[str, ModelCfg]:
    return {
        "cheap": _load_tier("cheap", "cheap-model", 0.075, 0.30),
        "strong": _load_tier("strong", "strong-model", 0.15, 0.60),
    }


DB_PATH: str = os.getenv("DB_PATH", "routeeval.db")
MAX_ATTEMPTS: int = int(os.getenv("MAX_ATTEMPTS", "3"))
RETRY_BASE_DELAY: float = float(os.getenv("RETRY_BASE_DELAY", "1.0"))
GATEWAY_API_KEY: str = os.getenv("GATEWAY_API_KEY", "").strip()
