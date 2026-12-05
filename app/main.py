from __future__ import annotations

import csv
import hmac
import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import config, gateway, store

app = FastAPI(title="RouteEval")

STATIC_DIR = Path(__file__).parent / "static"
RESULTS_DIR = Path(__file__).resolve().parent.parent / "evals" / "results"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    policy: str = "rules"


@app.get("/")
async def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, bool]:
    return {"ok": True}


@app.get("/stats")
async def stats() -> dict[str, list[dict[str, Any]]]:
    return {"summary": store.summary()}


@app.get("/evals/latest")
async def latest_eval() -> dict[str, Any]:
    json_files = sorted(RESULTS_DIR.glob("exam_*.json"))
    if not json_files:
        return {"available": False}

    latest_json = json_files[-1]
    summary = json.loads(latest_json.read_text(encoding="utf-8"))
    stem = latest_json.stem

    tasks: list[dict[str, str]] = []
    csv_path = RESULTS_DIR / f"{stem}.csv"
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8") as f:
            tasks = list(csv.DictReader(f))

    png_path = RESULTS_DIR / f"{stem}.png"
    return {
        "available": True,
        "summary": summary,
        "tasks": tasks,
        "has_chart": png_path.exists(),
    }


@app.get("/evals/latest/chart")
async def latest_eval_chart() -> FileResponse:
    png_files = sorted(RESULTS_DIR.glob("exam_*.png"))
    if not png_files:
        raise HTTPException(status_code=404, detail="No exam chart found")
    return FileResponse(png_files[-1], media_type="image/png")


@app.post("/v1/chat")
async def chat(
    req: ChatRequest,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> dict[str, Any]:
    if config.GATEWAY_API_KEY:
        if not x_api_key or not hmac.compare_digest(x_api_key, config.GATEWAY_API_KEY):
            raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")

    messages = [m.model_dump() for m in req.messages]
    try:
        result = await gateway.complete(messages, strategy=req.policy)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail="Provider call failed") from exc

    return {
        "text": result["text"],
        "usage": {
            "prompt_tokens": result["tokens_in"],
            "completion_tokens": result["tokens_out"],
        },
        "route": {
            "tier": result["tier"],
            "model": result["model"],
            "reason": result["reason"],
            "cached": result["cached"],
            "fallback": result["fallback"],
            "attempts": result["attempts"],
            "latency_ms": result["latency_ms"],
            "cost_usd": result["cost_usd"],
        },
    }
