from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from app import config  # noqa: E402
from app.agent import run_agent  # noqa: E402
from evals.scoring import score  # noqa: E402

POLICIES = ("always_cheap", "always_strong", "rules")
TASKS_PATH = Path(__file__).parent / "tasks.jsonl"
RESULTS_DIR = Path(__file__).parent / "results"


def load_tasks(limit: int | None = None) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    with TASKS_PATH.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                tasks.append(json.loads(line))

    if limit is None or limit >= len(tasks):
        return tasks

    by_kind: dict[str, list[dict[str, Any]]] = {}
    for t in tasks:
        by_kind.setdefault(t["kind"], []).append(t)

    sampled: list[dict[str, Any]] = []
    kinds = list(by_kind.keys())
    idx = 0
    while len(sampled) < limit:
        added = False
        for k in kinds:
            if idx < len(by_kind[k]) and len(sampled) < limit:
                sampled.append(by_kind[k][idx])
                added = True
        if not added:
            break
        idx += 1
    return sampled


def summarize_policy(policy: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {
            "policy": policy,
            "tasks": 0,
            "pass_rate": 0.0,
            "answer_accuracy": 0.0,
            "total_cost_usd": 0.0,
            "cost_per_task_usd": 0.0,
            "avg_steps": 0.0,
            "avg_latency_ms": 0.0,
            "cheap_share_pct": 0.0,
            "errors": 0,
        }

    passed = sum(1 for r in rows if r["passed"])
    answer_ok = sum(1 for r in rows if r["answer_ok"])
    total_cost = sum(r["cost_usd"] for r in rows)
    total_steps = sum(r["steps"] for r in rows)
    total_latency = sum(r["latency_ms"] for r in rows)
    cheap_count = sum(1 for r in rows if r["tier"] == "cheap")
    errors = sum(1 for r in rows if r["error"])

    return {
        "policy": policy,
        "tasks": n,
        "pass_rate": (passed / n) * 100.0,
        "answer_accuracy": (answer_ok / n) * 100.0,
        "total_cost_usd": total_cost,
        "cost_per_task_usd": total_cost / n,
        "avg_steps": total_steps / n,
        "avg_latency_ms": total_latency / n,
        "cheap_share_pct": (cheap_count / n) * 100.0,
        "errors": errors,
    }


def write_chart(summaries: list[dict[str, Any]], out_path: Path, is_mock: bool) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.5))
    for s in summaries:
        x = s["cost_per_task_usd"]
        y = s["pass_rate"]
        ax.scatter(x, y, s=90)
        ax.annotate(
            s["policy"],
            (x, y),
            textcoords="offset points",
            xytext=(6, 6),
        )

    title = "RouteEval: Cost per Task vs Pass Rate"
    if is_mock:
        title += " (MOCK RUN)"
    ax.set_title(title)
    ax.set_xlabel("Cost per task (USD)")
    ax.set_ylabel("Pass rate (%)")
    ax.set_ylim(-5, 105)
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


async def run_all(limit: int | None, gate: bool, max_drop: float) -> int:
    tiers = config.get_tiers()
    is_mock = tiers["cheap"].base_url == "mock" or tiers["strong"].base_url == "mock"

    if is_mock:
        print("=== MOCK RUN (one or more tiers use mock provider) ===")

    tasks = load_tasks(limit)
    all_rows: list[dict[str, Any]] = []
    summaries: list[dict[str, Any]] = []

    for policy in POLICIES:
        print(f"\n--- Policy: {policy} ({len(tasks)} tasks) ---")
        policy_rows: list[dict[str, Any]] = []
        for idx, task in enumerate(tasks, start=1):
            result = await run_agent(task["task"], policy=policy)
            sc = score(task, result)
            row = {
                "policy": policy,
                "id": task["id"],
                "kind": task["kind"],
                "expected": task["expected"],
                "answer": result["answer"],
                "tier": result["tier"],
                "steps": result["steps"],
                "tools_used": ",".join(result["tools_used"]),
                "cost_usd": result["cost_usd"],
                "latency_ms": result["latency_ms"],
                "answer_ok": sc["answer_ok"],
                "tools_ok": sc["tools_ok"],
                "steps_ok": sc["steps_ok"],
                "passed": sc["passed"],
                "error": result["error"] or "",
            }
            policy_rows.append(row)
            all_rows.append(row)
            status_tag = "PASS" if sc["passed"] else "FAIL"
            print(
                f"[{policy}] {idx}/{len(tasks)} {task['id']} "
                f"tier={row['tier'] or '-'} steps={row['steps']} "
                f"cost=${row['cost_usd']:.6f} {status_tag}"
            )

        summaries.append(summarize_policy(policy, policy_rows))

    print("\n=== Summary Report ===")
    if is_mock:
        print("NOTE: MOCK RUN - numbers are from offline mock responses, not live models.")
    for s in summaries:
        print(
            f"{s['policy']:14s} | pass={s['pass_rate']:5.1f}% | "
            f"ans={s['answer_accuracy']:5.1f}% | total=${s['total_cost_usd']:.6f} | "
            f"per_task=${s['cost_per_task_usd']:.6f} | steps={s['avg_steps']:.2f} | "
            f"lat={s['avg_latency_ms']:.1f}ms | cheap={s['cheap_share_pct']:5.1f}% | "
            f"err={s['errors']}"
        )

    by_policy = {s["policy"]: s for s in summaries}
    strong_s = by_policy["always_strong"]
    rules_s = by_policy["rules"]

    if strong_s["total_cost_usd"] > 0:
        cost_change_pct = (
            (rules_s["total_cost_usd"] - strong_s["total_cost_usd"])
            / strong_s["total_cost_usd"]
        ) * 100.0
    else:
        cost_change_pct = 0.0
    pass_diff_pts = rules_s["pass_rate"] - strong_s["pass_rate"]

    print(
        f"\nHeadline comparison (rules vs always_strong): "
        f"cost change = {cost_change_pct:+.1f}%, "
        f"pass-rate diff = {pass_diff_pts:+.1f} pts"
    )

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    csv_path = RESULTS_DIR / f"exam_{ts}.csv"
    json_path = RESULTS_DIR / f"exam_{ts}.json"
    png_path = RESULTS_DIR / f"exam_{ts}.png"

    if all_rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
            writer.writeheader()
            writer.writerows(all_rows)

    summary_payload = {
        "timestamp": ts,
        "mock": is_mock,
        "models": {
            "cheap": tiers["cheap"].model,
            "strong": tiers["strong"].model,
        },
        "policies": summaries,
        "comparison": {
            "cost_change_pct": cost_change_pct,
            "pass_rate_diff_pts": pass_diff_pts,
        },
    }
    json_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")
    write_chart(summaries, png_path, is_mock)

    print(f"\nSaved results:\n- {csv_path}\n- {json_path}\n- {png_path}")

    if gate and (strong_s["pass_rate"] - rules_s["pass_rate"]) > max_drop:
        print(
            f"GATE FAILED: rules pass rate ({rules_s['pass_rate']:.1f}%) dropped more than "
            f"{max_drop:.1f} pts below always_strong ({strong_s['pass_rate']:.1f}%)."
        )
        return 1
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run RouteEval 3-policy exam.")
    parser.add_argument("--limit", type=int, default=None, help="Limit total tasks per policy.")
    parser.add_argument("--gate", action="store_true", help="Fail if router pass rate drops too much.")
    parser.add_argument("--max-drop", type=float, default=10.0, help="Max allowed pass-rate drop in points.")
    args = parser.parse_args()

    exit_code = asyncio.run(run_all(args.limit, args.gate, args.max_drop))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
