"""System routes — agent status, task progress, cache flush, health."""
from fastapi import APIRouter, Depends
from app.core.config import settings

router = APIRouter(tags=["system"])

@router.get("/health")
async def health():
    return {"status": "healthy", "version": settings.APP_VERSION}

@router.get("/agents/status")
async def agents_status():
    return {
        "agents": {
            "orchestrator": {"status": "healthy", "active_tasks": 0},
            "retrieval":    {"status": "healthy", "active_tasks": 0},
            "grounding":    {"status": "healthy", "active_tasks": 0},
            "synthesis":    {"status": "healthy", "active_tasks": 0},
            "critique":     {"status": "healthy", "active_tasks": 0},
        },
        "queue": {"ingestion_pending": 0, "ingestion_processing": 0, "ingestion_failed": 0},
        "index_stats": {
            "total_documents": 0, "total_chunks": 0,
            "vector_dimensions": settings.EMBEDDING_DIM,
            "index_type": "HNSW",
            "last_optimized": "2024-01-01T00:00:00Z",
        },
    }

@router.get("/agents/tasks/{task_id}")
async def task_status(task_id: str):
    from app.services.ingestion import celery_app
    task = celery_app.AsyncResult(task_id)
    info = task.info or {}
    return {
        "task_id": task_id,
        "status": task.state,
        "progress": info.get("progress", 0),
        "current_step": info.get("step", ""),
    }

@router.post("/cache/flush")
async def flush_cache(body: dict):
    import redis.asyncio as aioredis
    scope = body.get("scope", "queries")
    redis_client = aioredis.from_url(settings.REDIS_URL)
    pattern = "query:*" if scope == "queries" else "embed:*" if scope == "embeddings" else "*"
    keys = await redis_client.keys(pattern)
    if keys:
        await redis_client.delete(*keys)
    await redis_client.aclose()
    return {"flushed_keys": len(keys), "scope": scope}
