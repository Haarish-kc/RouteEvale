from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any

from app import config

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    strategy TEXT NOT NULL,
    tier TEXT NOT NULL,
    model TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL,
    cached INTEGER NOT NULL,
    fallback INTEGER NOT NULL,
    attempts INTEGER NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    latency_ms REAL NOT NULL,
    cost_usd REAL NOT NULL,
    error TEXT
)
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(_CREATE_TABLE_SQL)
    return conn


def log_run(
    *,
    strategy: str,
    tier: str,
    model: str,
    reason: str,
    status: str,
    cached: bool,
    fallback: bool,
    attempts: int,
    tokens_in: int,
    tokens_out: int,
    latency_ms: float,
    cost_usd: float,
    error: str | None = None,
) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO runs (
                ts, strategy, tier, model, reason, status, cached, fallback,
                attempts, tokens_in, tokens_out, latency_ms, cost_usd, error
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ts,
                strategy,
                tier,
                model,
                reason,
                status,
                int(cached),
                int(fallback),
                attempts,
                tokens_in,
                tokens_out,
                latency_ms,
                cost_usd,
                error,
            ),
        )


def summary() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT
                strategy,
                tier,
                COUNT(*) AS requests,
                SUM(CASE WHEN status = 'error' THEN 1 ELSE 0 END) AS errors,
                SUM(cached) AS cache_hits,
                COALESCE(SUM(cost_usd), 0.0) AS total_cost_usd,
                COALESCE(AVG(latency_ms), 0.0) AS avg_latency_ms
            FROM runs
            GROUP BY strategy, tier
            ORDER BY strategy, tier
            """
        ).fetchall()
    return [dict(r) for r in rows]
