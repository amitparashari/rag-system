"""
Celery Ingestion Task

Why Celery?
- PDF processing (parsing, chunking, embedding 512-token batches) takes 10-60s per document.
- Synchronous processing would block the API.
- Celery + Redis broker distributes work across N workers.
- Workers can run on separate machines for horizontal scaling.
- Built-in retry logic for transient failures (network, GPU OOM).
- Progress tracking via task.update_state().

Scale math: 500 PDFs/min target
- 1 worker can process ~10 PDFs/min (embedding bottleneck)
- Need 50 workers for target; add more workers as needed.
"""
from celery import Celery
from app.core.config import settings
import logging
import asyncio

logger = logging.getLogger(__name__)

celery_app = Celery(
    "rag_ingestion",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    task_track_started=True,
    task_acks_late=True,               # re-queue if worker dies mid-task
    worker_prefetch_multiplier=1,      # one task per worker at a time (CPU-heavy tasks)
    task_max_retries=3,
    task_default_retry_delay=60,       # 60s backoff on retry
)


@celery_app.task(bind=True, name="ingest_document")
def ingest_document_task(self, pdf_path: str, filename: str, tags: list, collection: str | None):
    """
    Full ingestion pipeline for one PDF document.
    Runs in a Celery worker (separate process).
    """
    try:
        asyncio.run(_ingest_async(self, pdf_path, filename, tags, collection))
    except Exception as exc:
        logger.error(f"Ingestion failed for {filename}: {exc}")
        raise self.retry(exc=exc, countdown=60)


async def _ingest_async(task, pdf_path: str, filename: str, tags: list, collection: str | None):
    from app.core.database import AsyncSessionLocal
    from app.services.chunker import SmartChunker
    from app.services.embeddings import EmbeddingService
    from app.services.metadata_extractor import MetadataExtractor
    from app.models.models import Document, DocumentChunk, DocumentStatus
    import redis.asyncio as aioredis
    import uuid

    async with AsyncSessionLocal() as db:
        # Create document record
        doc = Document(
            id=uuid.uuid4(),
            filename=filename,
            collection=collection,
            tags=tags,
            status=DocumentStatus.PROCESSING,
        )
        db.add(doc)
        await db.commit()

        task.update_state(state="PROGRESS", meta={"step": "pdf_parse", "progress": 0.1})

        try:
            # Step 1: Parse PDF and extract metadata
            extractor = MetadataExtractor()
            metadata = extractor.extract(pdf_path)
            doc.title = metadata.get("title", filename)
            doc.author = metadata.get("author")
            doc.page_count = metadata.get("page_count")
            doc.document_type = metadata.get("document_type", "document")

            task.update_state(state="PROGRESS", meta={"step": "smart_chunk", "progress": 0.25})

            # Step 2: Smart chunking (section-based)
            chunker = SmartChunker()
            raw_chunks = chunker.chunk_pdf(pdf_path)

            task.update_state(state="PROGRESS", meta={"step": "embedding_generation", "progress": 0.5})

            # Step 3: Generate embeddings in batches
            redis_client = aioredis.from_url(settings.REDIS_URL)
            embed_svc = EmbeddingService(redis_client)
            texts = [c.text for c in raw_chunks]
            embeddings = await embed_svc.embed_chunks(texts)

            task.update_state(state="PROGRESS", meta={"step": "indexing", "progress": 0.75})

            # Step 4: Save chunks to PostgreSQL (with embeddings)
            for i, (raw_chunk, embedding) in enumerate(zip(raw_chunks, embeddings)):
                chunk = DocumentChunk(
                    id=uuid.uuid4(),
                    document_id=doc.id,
                    text=raw_chunk.text,
                    section=raw_chunk.section,
                    page_start=raw_chunk.page_start,
                    page_end=raw_chunk.page_end,
                    chunk_index=i,
                    embedding=embedding.tolist(),
                )
                db.add(chunk)

            # Step 5: Index in Elasticsearch (BM25)
            await _index_in_elasticsearch(doc, raw_chunks)

            doc.status = DocumentStatus.INDEXED
            from datetime import datetime
            doc.indexed_at = datetime.utcnow()
            await db.commit()

            task.update_state(state="SUCCESS", meta={"progress": 1.0, "chunk_count": len(raw_chunks)})
            logger.info(f"Indexed {filename}: {len(raw_chunks)} chunks")

        except Exception as e:
            doc.status = DocumentStatus.FAILED
            doc.error_message = str(e)
            await db.commit()
            raise


async def _index_in_elasticsearch(doc, chunks):
    """Index chunks in Elasticsearch for BM25 keyword search."""
    from elasticsearch import AsyncElasticsearch
    es = AsyncElasticsearch([settings.ELASTICSEARCH_URL])

    actions = []
    for chunk in chunks:
        actions.append({
            "_index": settings.ES_INDEX_NAME,
            "_source": {
                "chunk_id": str(chunk.chunk_index),
                "document_id": str(doc.id),
                "text": chunk.text,
                "section": chunk.section,
                "page_start": chunk.page_start,
                "page_end": chunk.page_end,
                "collection": doc.collection,
                "tags": doc.tags or [],
            },
        })

    from elasticsearch.helpers import async_bulk
    await async_bulk(es, actions)
    await es.close()
