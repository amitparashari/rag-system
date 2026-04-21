# RAG System — Master Specification

**Version:** 1.0.0  
**Status:** Ready for Development  
**Stack:** React + TypeScript (frontend) · FastAPI + Python (backend) · PostgreSQL + pgvector + Elasticsearch + Redis

---

## 1. Project Overview

A production-grade Retrieval-Augmented Generation (RAG) system capable of indexing and querying **millions of PDFs** with near-zero hallucination rate. The system uses multi-agent orchestration, hybrid search (dense + sparse), ANN indexes, and a multi-stage retrieval pipeline.

### Core Design Goals

| Goal | Approach |
|------|----------|
| Handle millions of PDFs | Async Celery ingestion + ANN indexes (HNSW/IVF) |
| Preserve meaning in chunks | Section-based smart chunking, not fixed token splits |
| Fast search | pgvector HNSW + Elasticsearch BM25, Redis query cache |
| Reduce hallucinations | Grounding agent + critique agent + citation enforcement |
| Multi-agent task isolation | Orchestrator routes to specialist agents |
| Reduce cost | Redis embedding cache + result cache |

---

## 2. Repository Structure

```
rag-system/
├── backend/
│   ├── app/
│   │   ├── api/routes/          # FastAPI routers
│   │   ├── agents/              # Multi-agent layer
│   │   ├── services/            # Core business logic
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── core/                # Config, DB, logging, auth
│   │   └── utils/               # Shared helpers
│   ├── tests/
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/          # React UI components
│   │   ├── pages/               # Route-level pages
│   │   ├── hooks/               # Custom React hooks
│   │   ├── stores/              # Zustand state stores
│   │   ├── api/                 # Axios API client
│   │   └── types/               # TypeScript interfaces
│   ├── package.json
│   └── Dockerfile
├── infra/
│   ├── docker/
│   │   └── docker-compose.yml
│   ├── nginx/
│   │   └── nginx.conf
│   └── scripts/
│       └── init_db.sh
├── docs/
│   └── specs/                   # All spec documents (this folder)
└── scripts/
    └── seed_index.py
```

---

## 3. Architecture Layers

### 3.1 Ingestion Layer
- **PDF Parser Agent** — pdfplumber (text), pytesseract (OCR fallback)
- **Smart Chunker** — splits on detected headings/sections, not fixed tokens
- **Metadata Extractor** — title, author, date, document type, page range
- **Ingestion Queue** — Celery + Redis broker for async bulk processing

### 3.2 Storage & Index Layer
- **pgvector** — stores dense embeddings; HNSW index for ANN search
- **Elasticsearch** — BM25 inverted index for keyword search
- **PostgreSQL** — stores document metadata, chunk text, source references
- **Redis** — caches embeddings and query results (TTL-based)

### 3.3 Query Pipeline
- **Query Analyser** — intent detection, query expansion, HyDE
- **Metadata Filter** — pre-filters search space by doc type/date/author
- **Hybrid Search** — parallel vector + BM25 search
- **RRF Fusion** — Reciprocal Rank Fusion to merge ranked lists

### 3.4 Multi-Stage Retrieval
1. **Stage 1 — Retrieve:** top-100 candidates from ANN + BM25
2. **Stage 2 — Rerank:** cross-encoder scores all candidates
3. **Stage 3 — Select:** MMR selects top-5 diverse, relevant chunks
4. **Context Builder:** assembles prompt with source citations

### 3.5 Multi-Agent Layer
| Agent | Role | Tools |
|-------|------|-------|
| Orchestrator | Classifies query, routes to agents, manages state | All agents |
| Retrieval Agent | Executes hybrid search, fetches chunks | Search services |
| Grounding Agent | Verifies every claim maps to a cited source | Chunk store |
| Synthesis Agent | Drafts LLM answer from verified context | LLM API |
| Critique Agent | Fact-checks answer, scores confidence, flags gaps | LLM + citations |

### 3.6 Response Layer
- LLM (GPT-4o or Claude 3.5) generates grounded answer
- Citation Formatter attaches source + page references
- Confidence Scorer computes hallucination risk; refuses if below threshold

---

## 4. Anti-Hallucination Design

1. **Context-only prompting** — LLM instructed to answer only from retrieved context
2. **Grounding agent** — verifies each sentence has a citation before synthesis
3. **Critique agent** — re-reads answer vs. chunks; flags unsupported claims
4. **Confidence threshold** — answers below 0.7 confidence return "insufficient evidence"
5. **Citation enforcement** — every paragraph must include at least one `[source]` tag
6. **HyDE query expansion** — generates hypothetical answer to improve retrieval recall

---

## 5. Technology Choices (Rationale)

| Component | Library | Why |
|-----------|---------|-----|
| PDF parsing | pdfplumber | Preserves layout, tables, columns |
| OCR fallback | pytesseract + pdf2image | Handles scanned PDFs |
| Embeddings | sentence-transformers (BGE-large) | Best open-source recall; no API cost |
| Vector store | pgvector + PostgreSQL | Single DB for metadata + vectors; HNSW O(log n) |
| Keyword search | Elasticsearch | Industry-standard BM25, scalable to billions |
| Reranker | cross-encoder/ms-marco-MiniLM-L-6-v2 | Fast, accurate reranking |
| Async tasks | Celery + Redis | Distributed ingestion at scale |
| LLM | OpenAI GPT-4o / Anthropic Claude | Pluggable via adapter |
| Backend | FastAPI | Async, typed, auto-docs |
| Frontend | React + TypeScript + Vite | Type-safe, fast dev experience |
| State | Zustand | Lightweight, no boilerplate |
| Cache | Redis | Sub-millisecond query/embed cache |

---

## 6. API Contract Summary

See `API_SPEC.md` for full contract.

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/v1/documents/upload` | POST | Upload PDF(s) for ingestion |
| `/api/v1/documents` | GET | List documents with filters |
| `/api/v1/documents/{id}` | GET | Document detail + chunks |
| `/api/v1/query` | POST | Query the RAG system |
| `/api/v1/query/stream` | POST | Streaming query response (SSE) |
| `/api/v1/agents/status` | GET | Agent health + task queue |
| `/api/v1/cache/flush` | POST | Flush Redis cache |

---

## 7. Non-Functional Requirements

| Requirement | Target |
|-------------|--------|
| Query latency (p95) | < 2 seconds |
| Ingestion throughput | 500 PDFs/min (horizontal scale) |
| Hallucination rate | < 2% on benchmark |
| Vector search recall@10 | > 90% |
| System uptime | 99.9% |
| Max document size | 200MB per PDF |

---

## 8. Development Phases

### Phase 1 — Core Pipeline (Week 1–2)
- [ ] Project scaffold (FastAPI + React + Docker Compose)
- [ ] PDF ingestion + smart chunking
- [ ] Embedding generation + pgvector storage
- [ ] Basic vector search endpoint

### Phase 2 — Hybrid Search (Week 3)
- [ ] Elasticsearch integration
- [ ] BM25 keyword indexing
- [ ] RRF score fusion

### Phase 3 — Multi-Stage Retrieval (Week 4)
- [ ] Cross-encoder reranker integration
- [ ] MMR diversity selection
- [ ] Context builder with citations

### Phase 4 — Multi-Agent Layer (Week 5–6)
- [ ] Orchestrator agent
- [ ] Grounding + Critique agents
- [ ] Synthesis agent

### Phase 5 — Anti-Hallucination & Quality (Week 7)
- [ ] Confidence scoring
- [ ] Citation enforcement
- [ ] Benchmark evaluation

### Phase 6 — Performance (Week 8)
- [ ] Redis caching layer
- [ ] ANN index tuning
- [ ] Load testing

---

## 9. Environment Variables

```env
# Backend
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/ragdb
REDIS_URL=redis://localhost:6379/0
ELASTICSEARCH_URL=http://localhost:9200
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
EMBEDDING_MODEL=BAAI/bge-large-en-v1.5
RERANKER_MODEL=cross-encoder/ms-marco-MiniLM-L-6-v2
CELERY_BROKER_URL=redis://localhost:6379/1
SECRET_KEY=...
CONFIDENCE_THRESHOLD=0.7

# Frontend
VITE_API_BASE_URL=http://localhost:8000
VITE_WS_URL=ws://localhost:8000
```
