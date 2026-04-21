"""
FastAPI application entry point and query router.
"""
from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form, Query as QParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Optional
from sqlalchemy import select, func, delete
import json
import asyncio

from app.core.config import settings
from app.core.database import init_db, get_db
from app.agents.orchestrator import FilterParams
from app.models.models import Document, DocumentChunk, DocumentStatus
import app.models.models  # noqa: F401 — registers ORM models with Base.metadata


# ─── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup():
    await init_db()


# ─── Schemas ───────────────────────────────────────────────────────────────────

class QueryFilters(BaseModel):
    collection: Optional[str] = None
    tags: Optional[list[str]] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    document_ids: Optional[list[str]] = None


class QueryOptions(BaseModel):
    top_k: int = Field(default=5, ge=1, le=20)
    hybrid_alpha: float = Field(default=0.7, ge=0.0, le=1.0)
    rerank: bool = True
    use_cache: bool = True
    language: str = "en"


class QueryRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    filters: QueryFilters = Field(default_factory=QueryFilters)
    options: QueryOptions = Field(default_factory=QueryOptions)


# ─── Routes ────────────────────────────────────────────────────────────────────

@app.get("/api/v1/health")
async def health():
    return {"status": "healthy", "version": settings.APP_VERSION}


@app.post("/api/v1/query")
async def query(request: QueryRequest, db=Depends(get_db)):
    """
    Full RAG query: hybrid search → rerank → MMR → multi-agent → cited answer.
    Returns 503 if confidence below threshold (anti-hallucination gate).
    """
    from app.services.embeddings import EmbeddingService
    from app.services.hybrid_search import HybridSearchService
    from app.services.reranker import RerankerService, MMRSelector
    from app.agents.orchestrator import OrchestratorAgent
    from app.agents.agents import RetrievalAgent, GroundingAgent, SynthesisAgent, CritiqueAgent
    import redis.asyncio as aioredis
    from elasticsearch import AsyncElasticsearch

    redis_client = aioredis.from_url(settings.REDIS_URL)
    es = AsyncElasticsearch([settings.ELASTICSEARCH_URL])

    embedding_svc = EmbeddingService(redis_client)
    hybrid_search = HybridSearchService(db, es)
    reranker = RerankerService()
    mmr = MMRSelector()

    # Check query cache
    if request.options.use_cache:
        cache_key = f"query:{hash(request.query + str(request.filters.dict()))}"
        cached = await redis_client.get(cache_key)
        if cached:
            result = json.loads(cached)
            result["cached"] = True
            return result

    # Wire agents
    retrieval_agent = RetrievalAgent(hybrid_search, reranker, mmr, embedding_svc)
    grounding_agent = GroundingAgent(db)

    # Pluggable LLM client (GPT-4o or Claude)
    llm_client = _get_llm_client()
    synthesis_agent = SynthesisAgent(llm_client)
    critique_agent = CritiqueAgent(llm_client)

    orchestrator = OrchestratorAgent(
        retrieval_agent, grounding_agent, synthesis_agent, critique_agent, embedding_svc
    )

    filters = FilterParams(
        collection=request.filters.collection,
        tags=request.filters.tags,
        date_from=request.filters.date_from,
        date_to=request.filters.date_to,
        document_ids=request.filters.document_ids,
    )

    ctx = await orchestrator.process_query(
        query=request.query,
        filters=filters,
        options=request.options.dict(),
    )

    # Anti-hallucination gate: return 503 if confidence too low
    if ctx.confidence_score < settings.CONFIDENCE_THRESHOLD or not ctx.final_answer:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "insufficient_evidence",
                "message": "The retrieved context does not contain enough information to answer confidently.",
                "confidence": ctx.confidence_score,
                "suggestion": "Try broadening your filters or rephrasing the query.",
            },
        )

    result = {
        "query_id": ctx.query_id,
        "answer": ctx.final_answer,
        "confidence": round(ctx.confidence_score, 3),
        "citations": [
            {
                "index": c.index,
                "document_id": c.document_id,
                "document_title": c.document_title,
                "chunk_id": c.chunk_id,
                "section": c.section,
                "page": c.page,
                "text_excerpt": c.text_excerpt,
                "relevance_score": round(c.relevance_score, 3),
            }
            for c in ctx.citations
        ],
        "agent_trace": [
            {
                "agent": t.agent,
                "action": t.action,
                "duration_ms": round(t.duration_ms, 1),
                **t.metadata,
            }
            for t in ctx.agent_trace
        ],
        "latency_ms": round(ctx.latency_breakdown.get("total_ms", 0)),
        "cached": False,
    }

    # Cache the result
    if request.options.use_cache:
        await redis_client.setex(cache_key, settings.CACHE_TTL_SECONDS, json.dumps(result))

    await redis_client.aclose()
    await es.close()

    return result


@app.post("/api/v1/query/stream")
async def query_stream(request: QueryRequest, db=Depends(get_db)):
    """
    Streaming query via Server-Sent Events.
    Yields agent_update events as pipeline progresses, then token events.
    """
    async def event_generator():
        yield f"event: agent_update\ndata: {json.dumps({'agent': 'orchestrator', 'status': 'running'})}\n\n"
        await asyncio.sleep(0.1)
        # In production: hook into orchestrator to yield real-time events
        yield f"event: agent_update\ndata: {json.dumps({'agent': 'retrieval', 'status': 'running'})}\n\n"
        await asyncio.sleep(0.5)
        # TODO: stream actual tokens from LLM
        yield f"event: done\ndata: {json.dumps({'status': 'complete'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/api/v1/documents")
async def list_documents(
    page: int = QParam(default=1, ge=1),
    page_size: int = QParam(default=20, ge=1, le=100),
    search: Optional[str] = QParam(default=None),
    status: Optional[str] = QParam(default=None),
    db=Depends(get_db),
):
    stmt = select(Document)
    if search:
        stmt = stmt.where(
            Document.filename.ilike(f"%{search}%") | Document.title.ilike(f"%{search}%")
        )
    if status:
        stmt = stmt.where(Document.status == status)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).scalars().all()

    return {
        "documents": [_doc_to_dict(d) for d in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@app.get("/api/v1/documents/{doc_id}")
async def get_document(doc_id: str, db=Depends(get_db)):
    doc = (await db.execute(select(Document).where(Document.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    return _doc_to_dict(doc)


@app.delete("/api/v1/documents/{doc_id}")
async def delete_document(doc_id: str, db=Depends(get_db)):
    doc = (await db.execute(select(Document).where(Document.id == doc_id))).scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc_id))
    await db.execute(delete(Document).where(Document.id == doc_id))
    await db.commit()
    return {"deleted": doc_id}


@app.get("/api/v1/agents/tasks/{task_id}")
async def get_task_status(task_id: str):
    from app.services.ingestion import celery_app
    from celery.result import AsyncResult

    result = AsyncResult(task_id, app=celery_app)
    info = result.info or {}
    if isinstance(info, Exception):
        info = {"error": str(info)}

    status_map = {"PENDING": "PENDING", "STARTED": "PROGRESS", "SUCCESS": "SUCCESS", "FAILURE": "FAILURE"}
    return {
        "task_id": task_id,
        "status": status_map.get(result.state, result.state),
        "progress": info.get("progress", 1.0 if result.state == "SUCCESS" else 0.0),
        "document_id": info.get("document_id"),
        "current_step": info.get("current_step"),
        "steps_completed": info.get("steps_completed", []),
        "estimated_remaining_seconds": info.get("estimated_remaining_seconds"),
    }


@app.get("/api/v1/agents/status")
async def agents_status(db=Depends(get_db)):
    import redis.asyncio as aioredis

    redis_client = aioredis.from_url(settings.REDIS_URL)

    pending = (
        await db.execute(
            select(func.count()).select_from(Document).where(Document.status == DocumentStatus.PENDING)
        )
    ).scalar_one()
    processing = (
        await db.execute(
            select(func.count()).select_from(Document).where(Document.status == DocumentStatus.PROCESSING)
        )
    ).scalar_one()
    failed = (
        await db.execute(
            select(func.count()).select_from(Document).where(Document.status == "failed")
        )
    ).scalar_one()
    total_docs = (await db.execute(select(func.count()).select_from(Document))).scalar_one()
    total_chunks = (await db.execute(select(func.count()).select_from(DocumentChunk))).scalar_one()

    try:
        await redis_client.ping()
        redis_ok = True
    except Exception:
        redis_ok = False
    finally:
        await redis_client.aclose()

    return {
        "agents": {
            "retrieval": {"status": "healthy", "active_tasks": 0},
            "grounding": {"status": "healthy", "active_tasks": 0},
            "synthesis": {"status": "healthy", "active_tasks": 0},
            "critique": {"status": "healthy", "active_tasks": 0},
        },
        "queue": {
            "ingestion_pending": pending,
            "ingestion_processing": processing,
            "ingestion_failed": failed,
        },
        "index_stats": {
            "total_documents": total_docs,
            "total_chunks": total_chunks,
            "vector_dimensions": 1024,
            "index_type": "hnsw",
            "last_optimized": None,
        },
        "cache": {"redis": "healthy" if redis_ok else "down"},
    }


class CacheFlushRequest(BaseModel):
    scope: str = "all"


@app.post("/api/v1/cache/flush")
async def flush_cache(body: CacheFlushRequest):
    import redis.asyncio as aioredis

    redis_client = aioredis.from_url(settings.REDIS_URL)
    deleted = 0
    if body.scope in ("queries", "all"):
        keys = await redis_client.keys("query:*")
        if keys:
            deleted += await redis_client.delete(*keys)
    if body.scope in ("embeddings", "all"):
        keys = await redis_client.keys("embed:*")
        if keys:
            deleted += await redis_client.delete(*keys)
    await redis_client.aclose()
    return {"flushed": body.scope, "keys_deleted": deleted}


def _doc_to_dict(d: Document) -> dict:
    return {
        "id": str(d.id),
        "filename": d.filename,
        "title": d.title,
        "author": d.author,
        "document_date": d.document_date.isoformat() if d.document_date else None,
        "document_type": d.document_type,
        "language": d.language,
        "page_count": d.page_count,
        "file_size_bytes": d.file_size_bytes,
        "collection": d.collection,
        "tags": d.tags or [],
        "status": d.status.value if hasattr(d.status, "value") else d.status,
        "chunk_count": d.chunk_count,
        "created_at": d.created_at.isoformat() if d.created_at else None,
        "indexed_at": d.indexed_at.isoformat() if d.indexed_at else None,
        "error_message": d.error_message,
    }


@app.post("/api/v1/documents/upload")
async def upload_documents(
    files: list[UploadFile] = File(...),
    tags: Optional[str] = Form(None),
    collection: Optional[str] = Form(None),
    db=Depends(get_db),
):
    """Accepts PDF uploads and queues them for async ingestion via Celery."""
    from app.services.ingestion import ingest_document_task
    import tempfile, os

    task_ids = []
    for file in files:
        if not file.filename.endswith(".pdf"):
            raise HTTPException(400, "Only PDF files are accepted")

        content = await file.read()
        if len(content) > settings.MAX_PDF_SIZE_MB * 1024 * 1024:
            raise HTTPException(400, f"File exceeds {settings.MAX_PDF_SIZE_MB}MB limit")

        # Write to temp file for Celery task
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        tag_list = tags.split(",") if tags else []
        task = ingest_document_task.delay(tmp_path, file.filename, tag_list, collection)
        task_ids.append(task.id)

    return {
        "task_ids": task_ids,
        "message": f"Ingestion queued for {len(task_ids)} file(s)",
        "estimated_duration_seconds": len(task_ids) * 30,
    }


# ─── LLM Client factory ────────────────────────────────────────────────────────

def _get_llm_client():
    """Returns the configured LLM client. Pluggable: swap without touching agents."""
    if settings.DEFAULT_LLM.startswith("gpt"):
        return OpenAILLMClient()
    else:
        return AnthropicLLMClient()


class OpenAILLMClient:
    async def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        from openai import AsyncOpenAI
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        resp = await client.chat.completions.create(
            model=settings.DEFAULT_LLM,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return resp.choices[0].message.content


class AnthropicLLMClient:
    async def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        resp = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return resp.content[0].text
