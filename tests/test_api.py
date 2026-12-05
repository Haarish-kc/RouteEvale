from __future__ import annotations

import httpx
import pytest

from app import config
from app.main import app


@pytest.mark.asyncio
async def test_health():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"ok": True}


@pytest.mark.asyncio
async def test_dashboard_and_latest_eval():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        dash = await client.get("/")
        latest = await client.get("/evals/latest")
    assert dash.status_code == 200
    assert "RouteEval" in dash.text
    assert latest.status_code == 200
    assert "available" in latest.json()


@pytest.mark.asyncio
async def test_chat_mock_and_stats():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "What is 2+2?"}], "policy": "always_cheap"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["text"].startswith("[mock:cheap]")
        assert data["route"]["tier"] == "cheap"
        assert data["route"]["reason"]

        stats_resp = await client.get("/stats")
        assert stats_resp.status_code == 200
        summary = stats_resp.json()["summary"]
        assert len(summary) == 1
        assert summary[0]["strategy"] == "always_cheap"
        assert summary[0]["tier"] == "cheap"
        assert summary[0]["requests"] == 1


@pytest.mark.asyncio
async def test_chat_unknown_policy_returns_400():
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hi"}], "policy": "unknown"},
        )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_chat_requires_x_api_key_when_configured(monkeypatch):
    monkeypatch.setattr(config, "GATEWAY_API_KEY", "secret-token")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        denied = await client.post(
            "/v1/chat",
            json={"messages": [{"role": "user", "content": "Hi"}], "policy": "always_cheap"},
        )
        allowed = await client.post(
            "/v1/chat",
            headers={"X-API-Key": "secret-token"},
            json={"messages": [{"role": "user", "content": "Hi"}], "policy": "always_cheap"},
        )
    assert denied.status_code == 401
    assert allowed.status_code == 200
