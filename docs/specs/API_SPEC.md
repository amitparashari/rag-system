# API Specification — RAG System

**Version:** 1.0.0  
**Base URL:** `https://api.ragsystem.io/api/v1`  
**Auth:** Bearer token (JWT)

---

## Documents

### POST /documents/upload
Upload one or more PDFs for asynchronous ingestion.

**Request** `multipart/form-data`
```
files: File[]          # One or more PDF files
tags?: string[]        # Optional metadata tags
collection?: string    # Group documents into a named collection
```

**Response 202**
```json
{
  "task_ids": ["task_abc123", "task_def456"],
  "message": "Ingestion queued",
  "estimated_duration_seconds": 45
}
```

**Errors**
- `400` — File not PDF or exceeds 200MB
- `413` — Total upload exceeds 2GB batch limit

---

### GET /documents
List documents with pagination and filters.

**Query Params**
```
page: int = 1
page_size: int = 20          # max 100
collection?: string
tags?: string[]               # filter by tags (AND)
date_from?: ISO8601
date_to?: ISO8601
status?: "pending"|"indexed"|"failed"
search?: string               # metadata search
```

**Response 200**
```json
{
  "items": [
    {
      "id": "doc_xyz",
      "filename": "annual_report_2024.pdf",
      "title": "Annual Report 2024",
      "author": "Acme Corp",
      "page_count": 142,
      "chunk_count": 387,
      "tags": ["finance", "2024"],
      "collection": "reports",
      "status": "indexed",
      "created_at": "2024-01-15T10:30:00Z",
      "indexed_at": "2024-01-15T10:31:23Z"
    }
  ],
  "total": 1250,
  "page": 1,
  "page_size": 20
}
```

---

### GET /documents/{document_id}
Get document details including its chunks.

**Response 200**
```json
{
  "id": "doc_xyz",
  "filename": "annual_report_2024.pdf",
  "title": "Annual Report 2024",
  "metadata": {
    "author": "Acme Corp",
    "date": "2024-01-01",
    "document_type": "financial_report",
    "language": "en"
  },
  "chunks": [
    {
      "id": "chunk_001",
      "text": "Revenue for FY2024 reached $4.2B...",
      "section": "Financial Highlights",
      "page_start": 12,
      "page_end": 13,
      "embedding_id": "emb_001"
    }
  ]
}
```

---

### DELETE /documents/{document_id}
Delete document, its chunks, and vectors.

**Response 204** No content

---

## Query

### POST /query
Query the RAG system. Returns cited answer.

**Request**
```json
{
  "query": "What was the revenue in 2024?",
  "filters": {
    "collection": "reports",
    "tags": ["finance"],
    "date_from": "2024-01-01",
    "date_to": "2024-12-31",
    "document_ids": ["doc_xyz"]
  },
  "options": {
    "top_k": 5,
    "hybrid_alpha": 0.7,
    "rerank": true,
    "use_cache": true,
    "language": "en"
  }
}
```

**Response 200**
```json
{
  "query_id": "qry_abc123",
  "answer": "Revenue for FY2024 reached $4.2 billion, representing a 12% increase year-over-year [1].",
  "confidence": 0.92,
  "citations": [
    {
      "index": 1,
      "document_id": "doc_xyz",
      "document_title": "Annual Report 2024",
      "chunk_id": "chunk_001",
      "section": "Financial Highlights",
      "page": 12,
      "text_excerpt": "Revenue for FY2024 reached $4.2B...",
      "relevance_score": 0.95
    }
  ],
  "agent_trace": {
    "query_expansion": "What was total annual revenue in fiscal year 2024?",
    "metadata_filters_applied": ["collection:reports", "date:2024"],
    "candidates_retrieved": 100,
    "candidates_after_rerank": 20,
    "final_chunks_used": 5,
    "agents_invoked": ["orchestrator", "retrieval", "grounding", "synthesis", "critique"]
  },
  "latency_ms": 1240,
  "cached": false
}
```

**Errors**
- `400` — Query too short (< 3 chars) or too long (> 2000 chars)
- `422` — Invalid filter values
- `503` — Confidence below threshold (0.7); answer withheld

**503 Insufficient Evidence Response**
```json
{
  "error": "insufficient_evidence",
  "message": "The retrieved context does not contain enough information to answer this question confidently.",
  "confidence": 0.41,
  "suggestion": "Try broadening your filters or rephrasing the query."
}
```

---

### POST /query/stream
Streaming query via Server-Sent Events.

**Request** — same as POST /query

**Response** `text/event-stream`
```
event: agent_update
data: {"agent": "retrieval", "status": "running", "message": "Searching 1.2M chunks..."}

event: agent_update
data: {"agent": "rerank", "status": "done", "candidates": 100, "selected": 20}

event: token
data: {"token": "Revenue"}

event: token
data: {"token": " for FY2024"}

event: citation
data: {"index": 1, "document_id": "doc_xyz", "page": 12}

event: done
data: {"confidence": 0.92, "query_id": "qry_abc123"}
```

---

## Agents

### GET /agents/status
Get status of all agents and task queue.

**Response 200**
```json
{
  "agents": {
    "orchestrator": {"status": "healthy", "active_tasks": 3},
    "retrieval": {"status": "healthy", "active_tasks": 7},
    "grounding": {"status": "healthy", "active_tasks": 2},
    "synthesis": {"status": "healthy", "active_tasks": 2},
    "critique": {"status": "healthy", "active_tasks": 1}
  },
  "queue": {
    "ingestion_pending": 142,
    "ingestion_processing": 8,
    "ingestion_failed": 1
  },
  "index_stats": {
    "total_documents": 1250000,
    "total_chunks": 45000000,
    "vector_dimensions": 1024,
    "index_type": "HNSW",
    "last_optimized": "2024-01-15T08:00:00Z"
  }
}
```

---

### GET /agents/tasks/{task_id}
Poll ingestion task status.

**Response 200**
```json
{
  "task_id": "task_abc123",
  "status": "processing",
  "progress": 0.65,
  "document_id": "doc_xyz",
  "current_step": "embedding_generation",
  "steps_completed": ["pdf_parse", "smart_chunk", "metadata_extract"],
  "estimated_remaining_seconds": 15
}
```

---

## Cache

### POST /cache/flush
Flush Redis cache (admin only).

**Request**
```json
{
  "scope": "queries" | "embeddings" | "all"
}
```

**Response 200**
```json
{
  "flushed_keys": 45231,
  "scope": "queries"
}
```

---

## Health

### GET /health
System health check.

**Response 200**
```json
{
  "status": "healthy",
  "services": {
    "postgres": "up",
    "elasticsearch": "up",
    "redis": "up",
    "celery": "up"
  },
  "version": "1.0.0"
}
```

---

## Error Format

All errors follow this format:
```json
{
  "error": "snake_case_error_code",
  "message": "Human-readable description",
  "details": {},
  "request_id": "req_xyz"
}
```

## Rate Limits

| Endpoint | Limit |
|----------|-------|
| POST /query | 60/min per user |
| POST /documents/upload | 10/min per user |
| GET /documents | 300/min per user |
