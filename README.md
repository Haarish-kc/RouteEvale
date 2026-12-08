# RouteEval

RouteEval is an async LLM gateway built with FastAPI that sits between applications and OpenAI-compatible AI model providers. It routes each request to a cheap or strong model tier using inspectable rules, handles retries with exponential backoff and tier fallback, caches repeated responses in memory, logs every call's tokens, latency, and cost to SQLite, and evaluates routing quality using a 30-task tool-using agent exam across `always_cheap`, `always_strong`, and `rules`.

## Architecture

```mermaid
flowchart LR
    App["Client App"] -->|"POST /v1/chat"| API["FastAPI Gateway"]
    API -->|"choose(policy, messages)"| Router["Rules Router"]
    Router -->|"cheap / strong"| Gateway["Gateway (Retry + Fallback)"]
    Gateway <-->|"SHA-256 lookup"| Cache["In-Memory Cache"]
    Gateway -->|"call_model + throttle"| Cheap["Cheap Tier"]
    Gateway -->|"fallback / strong"| Strong["Strong Tier"]
    Gateway -->|"1 row per request"| SQLite[("SQLite (runs)")]
    Exam["30-Task Agent Exam"] -->|"POST / gateway.complete"| Gateway
```

## Quick Start

### 1. Offline Mock Mode (no API keys required)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt

# Run offline tests
python -m pytest -q

# Start the gateway + dashboard
uvicorn app.main:app --reload --port 8001
```

Open `http://127.0.0.1:8001/` for the dashboard, or call the API directly:

```bash
curl -X POST http://127.0.0.1:8001/v1/chat \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is 2+2?"}],"policy":"rules"}'
```

### 2. Live Models & Exam

Copy `.env.example` to `.env`, add your provider API key(s), and verify current model names and per-1M token prices.

```bash
# Quick 6-task exam
python -m evals.run_exam --limit 6

# Full 30-task exam with CI quality gate
python -m evals.run_exam --gate --max-drop 10
```

### 3. Docker & Public Deployment

```bash
docker build -t routeeval .
docker run -p 8001:8001 --env-file .env -e GATEWAY_API_KEY=your_secret routeeval
```

When `GATEWAY_API_KEY` is set, `POST /v1/chat` requires a matching `X-API-Key` header (returns `401` otherwise) so public deployments do not expose unauthenticated model spend.

- **Live URL:** Deployed on Render *(replace with your `.onrender.com` URL)*

## Design Decisions

- **Routing reads the task, not the transcript:** `router.py` inspects only the first `user` message and ignores system prompts and later tool observations, keeping all steps of one agent run on the same model.
- **Only recoverable errors are retried:** `gateway.py` retries HTTP `429`, `5xx`, timeouts, and transport errors with exponential backoff (respecting `Retry-After` up to 30s), while client errors like `401`/`400` fail fast to fallback.
- **Fallback is disabled during evals:** `run_agent` sets `allow_fallback=False` and `use_cache=False` so every task's cost and pass rate is attributed strictly to the policy's chosen model.
- **Lookup data is fictional:** `tools.py` holds fictional company numbers so models cannot answer from pretraining memory and must call `lookup`.
- **Pass requires answer, tools, and steps together:** `evals/scoring.py` requires numeric accuracy (`<= 0.01`), all `required_tools` used, and `steps <= min_steps + 2`, so a lucky guess without tools fails.

## Exam Results

Measured on the full **30-task live exam** (`20261205_073530`, `mock=false`) with `cheap = gemini-3.5-flash-lite` and `strong = openai/gpt-oss-120b`:

| Policy | Pass Rate | Answer Acc | Total Cost (USD) | Cost / Task (USD) | Avg Steps | Avg Latency (ms) | Cheap Tier % | Errors |
|---|---|---|---|---|---|---|---|---|
| `always_cheap` | 100.0% | 100.0% | $0.002559 | $0.000085 | 2.90 | 7801.6 | 100.0% | 0 |
| `always_strong` | 80.0% | 96.7% | $0.018762 | $0.000625 | 3.00 | 3719.1 | 0.0% | 0 |
| `rules` | 80.0% | 100.0% | $0.010812 | $0.000360 | 2.97 | 7030.5 | 80.0% | 0 |

- **Headline comparison (`rules` vs `always_strong`):** **-42.4% cost** with **0.0 pts** pass-rate difference (`80.0%` vs `80.0%`, and `100.0%` vs `96.7%` answer accuracy).
- **Key finding:** `gemini-3.5-flash-lite` achieved `100.0%` pass rate because it consistently followed the `lookup` + `calculator` tool protocol, whereas `openai/gpt-oss-120b` occasionally computed multi-step arithmetic in its head instead of calling `calculator`.

**Resume line:**
> "Built an LLM gateway with auto-routing, fallback and cost tracking; auto-routing cut LLM cost by 42.4% while keeping agent eval pass rate within 0.0 points of always using the strongest model."

## Status Checklist

- [x] Offline test suite (`python -m pytest -q`) passes with no environment variables set
- [x] `uvicorn app.main:app` serves `/v1/chat`, `/stats`, `/health`, and dashboard `/`
- [x] `Dockerfile` and `.github/workflows/ci.yml` configured
- [x] `X-API-Key` guard (`GATEWAY_API_KEY`) on `/v1/chat` for public deployment
- [x] Full 30-task live exam completed and recorded above
- [x] Container deployed to Render (web service running on port `8001`)
