# Backend Flow

## Query Flow

```
User sends a question
        │
        ▼
┌─────────────────┐
│    Uvicorn      │  ← receives HTTP request on port 8000
│  (ASGI server)  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│    FastAPI      │  ← routes request to correct endpoint
│   app/main.py   │    e.g. POST /query, POST /upload
└────────┬────────┘
         │
         ▼
┌─────────────────────────────────────────────────────┐
│              Orchestrator Agent                      │
│         app/agents/orchestrator.py                  │
│                                                     │
│  coordinates the full pipeline — decides what       │
│  agents to call and in what order                   │
└──────┬──────────────────────────┬───────────────────┘
       │                          │
       ▼                          ▼
┌─────────────┐          ┌─────────────────┐
│  Retrieval  │          │   Grounding     │
│   Agent     │          │    Agent        │
│             │          │                 │
│ finds docs  │          │ validates answer │
│ from store  │          │ against sources  │
└──────┬──────┘          └────────┬────────┘
       │                          │
       ▼                          │
┌─────────────────────────────────┴──────────┐
│              Hybrid Search                  │
│         app/services/hybrid_search.py       │
│                                             │
│  runs TWO searches in parallel:             │
│                                             │
│  ┌──────────────┐    ┌──────────────────┐  │
│  │  Dense Search│    │  Sparse Search   │  │
│  │  (pgvector)  │    │ (Elasticsearch)  │  │
│  │              │    │                  │  │
│  │ semantic     │    │ keyword / BM25   │  │
│  │ similarity   │    │ exact matching   │  │
│  │ via vectors  │    │                  │  │
│  └──────┬───────┘    └──────┬───────────┘  │
│         │                   │              │
│         └────────┬──────────┘              │
│                  ▼                         │
│           Fusion / Ranking                 │
│        (weighted combination)              │
└──────────────────┬─────────────────────────┘
                   │
                   ▼
        ┌──────────────────┐
        │    Reranker       │
        │ app/services/     │
        │  reranker.py      │
        │                   │
        │ cross-encoder     │
        │ picks the best    │
        │ top-K chunks      │
        └────────┬──────────┘
                 │
                 ▼
        ┌──────────────────┐
        │   LLM Call        │
        │                   │
        │  OpenAI / Anthropic│
        │  generates answer  │
        │  from top chunks   │
        └────────┬──────────┘
                 │
                 ▼
        ┌──────────────────┐
        │ Grounding Check   │
        │                   │
        │ is the answer     │
        │ supported by the  │
        │ retrieved chunks? │
        │ confidence score  │
        └────────┬──────────┘
                 │
                 ▼
        Response back to user
        (answer + sources + confidence)
```

## PDF Upload Flow (Async)

```
User uploads PDF
      │
      ▼
  FastAPI          ← saves file, creates DB record
      │
      ▼
  Celery Task      ← pushes job to Redis queue (returns immediately)
      │                 user gets job ID, doesn't wait
      ▼
  Redis Broker     ← holds the task
      │
      ▼
  Celery Worker    ← picks up task in background
      │
      ├── pdfplumber   → extract text
      ├── pytesseract  → OCR for scanned pages
      ├── Chunker      → split into sections
      ├── Embeddings   → BGE-large generates vectors
      ├── pgvector     → store vectors in Postgres
      └── Elasticsearch → index text for BM25
```

User polls `GET /status/{job_id}` to check ingestion progress.
