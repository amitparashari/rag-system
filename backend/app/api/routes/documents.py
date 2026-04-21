"""Document routes — upload, list, get, delete."""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from app.core.database import get_db
from app.core.config import settings

router = APIRouter(prefix="/documents", tags=["documents"])

@router.post("/upload", status_code=202)
async def upload_documents(
    files: list[UploadFile] = File(...),
    tags: Optional[str] = Form(None),
    collection: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
):
    from app.services.ingestion import ingest_document_task
    import tempfile, os
    task_ids = []
    for file in files:
        if not file.filename.endswith(".pdf"):
            raise HTTPException(400, "Only PDF files accepted")
        content = await file.read()
        if len(content) > settings.MAX_PDF_SIZE_MB * 1024 * 1024:
            raise HTTPException(400, f"File exceeds {settings.MAX_PDF_SIZE_MB}MB")
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp.write(content)
            tmp_path = tmp.name
        tag_list = tags.split(",") if tags else []
        task = ingest_document_task.delay(tmp_path, file.filename, tag_list, collection)
        task_ids.append(task.id)
    return {"task_ids": task_ids, "message": f"Queued {len(task_ids)} file(s)", "estimated_duration_seconds": len(task_ids) * 30}

@router.get("")
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    collection: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import text, select, func
    from app.models.models import Document
    # Build query with filters
    conditions = []
    params = {"limit": page_size, "offset": (page - 1) * page_size}
    if collection:
        conditions.append("collection = :collection")
        params["collection"] = collection
    if status:
        conditions.append("status = :status")
        params["status"] = status
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    result = await db.execute(text(f"SELECT * FROM documents {where} ORDER BY created_at DESC LIMIT :limit OFFSET :offset"), params)
    count_result = await db.execute(text(f"SELECT COUNT(*) FROM documents {where}"), {k:v for k,v in params.items() if k not in ('limit','offset')})
    total = count_result.scalar()
    docs = [dict(row._mapping) for row in result.fetchall()]
    return {"items": docs, "total": total, "page": page, "page_size": page_size}

@router.get("/{document_id}")
async def get_document(document_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import text
    result = await db.execute(text("SELECT * FROM documents WHERE id = :id"), {"id": document_id})
    doc = result.fetchone()
    if not doc:
        raise HTTPException(404, "Document not found")
    chunks_result = await db.execute(text("SELECT id, text, section, page_start, page_end, chunk_index FROM document_chunks WHERE document_id = :id ORDER BY chunk_index"), {"id": document_id})
    chunks = [dict(row._mapping) for row in chunks_result.fetchall()]
    return {**dict(doc._mapping), "chunks": chunks}

@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: str, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import text
    from elasticsearch import AsyncElasticsearch
    await db.execute(text("DELETE FROM document_chunks WHERE document_id = :id"), {"id": document_id})
    await db.execute(text("DELETE FROM documents WHERE id = :id"), {"id": document_id})
    await db.commit()
    # Also delete from Elasticsearch
    try:
        es = AsyncElasticsearch([settings.ELASTICSEARCH_URL])
        await es.delete_by_query(index=settings.ES_INDEX_NAME, body={"query": {"term": {"document_id": document_id}}})
        await es.close()
    except Exception:
        pass
