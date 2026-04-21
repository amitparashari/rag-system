"""Integration tests for FastAPI endpoints."""
import pytest
from httpx import AsyncClient
from app.main import app

@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

@pytest.mark.asyncio
async def test_query_too_short():
    async with AsyncClient(app=app, base_url="http://test") as client:
        response = await client.post("/api/v1/query", json={"query": "hi"})
        assert response.status_code == 422
