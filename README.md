# RAG System

Production-grade Retrieval-Augmented Generation system for millions of PDFs.
React + TypeScript frontend · FastAPI + Python backend · pgvector + Elasticsearch + Redis.

## Features

- **Hybrid search** — dense vectors (BGE-large + HNSW) + sparse BM25 (Elasticsearch) fused with RRF
- **Smart chunking** — section-based splits preserving document structure, not arbitrary token windows
- **Metadata filtering** — pre-filter search space by collection, tags, date range before ANN search
- **Multi-stage retrieval** — retrieve (100) → rerank (cross-encoder, 20) → MMR select (5)
- **Multi-agent pipeline** — Orchestrator → Retrieval → Grounding → Synthesis → Critique
- **Anti-hallucination** — context-only prompting, citation enforcement, confidence gating at 0.7
- **Redis caching** — query result cache (1h) + embedding cache (24h)
- **Async ingestion** — Celery + Redis for bulk PDF processing at 500 PDFs/min (horizontal scale)

## Quick start

```bash
# 1. Clone and configure
cp .env.example .env
# Edit .env — add your OPENAI_API_KEY or ANTHROPIC_API_KEY

# 2. Start all services
cd infra/docker
docker compose up --build

# 3. Open the app
open http://localhost:3000
```

## Manual setup (development)

### Backend

```bash
cd backend

# Create virtual environment
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate

# Install dependencies
pip3 install -r requirements.txt

# Start services (Postgres, ES, Redis) via docker
cd ../infra/docker && docker compose up postgres elasticsearch redis -d

# Run API
cd ../../backend
uvicorn app.main:app --reload --port 8000

# Run Celery worker (separate terminal)
celery -A app.services.ingestion.celery_app worker --loglevel=info
```

### Frontend

```bash
cd frontend
npm install
npm run dev          # http://localhost:3000
```

## Architecture

```
frontend (React + TS)
    └── API calls → FastAPI backend (port 8000)
                        ├── OrchestratorAgent
                        │   ├── RetrievalAgent
                        │   │   ├── pgvector HNSW  (ANN vector search)
                        │   │   └── Elasticsearch  (BM25 keyword search)
                        │   ├── GroundingAgent     (source verification)
                        │   ├── SynthesisAgent     (LLM generation)
                        │   └── CritiqueAgent      (fact-check + confidence)
                        ├── Celery workers         (async PDF ingestion)
                        └── Redis                  (cache + broker)
```

## Project structure

```
rag-system/
├── backend/
│   ├── app/
│   │   ├── agents/          # Multi-agent layer
│   │   ├── services/        # Chunker, embeddings, hybrid search, reranker, ingestion
│   │   ├── models/          # SQLAlchemy ORM
│   │   ├── core/            # Config, database, logging
│   │   └── main.py          # FastAPI app + routes
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── pages/           # ChatPage, DocumentsPage, UploadPage, StatusPage
│   │   ├── components/      # MessageBubble, FilterPanel, Sidebar
│   │   ├── stores/          # Zustand state
│   │   ├── api/             # Axios client
│   │   └── types/           # TypeScript interfaces
│   └── Dockerfile
├── infra/
│   └── docker/
│       └── docker-compose.yml
├── docs/
│   └── specs/
│       ├── MASTER_SPEC.md
│       ├── API_SPEC.md
│       └── AGENT_SPEC.md
└── .env.example
```

## Scaling

| Target               | Config                                       |
|----------------------|----------------------------------------------|
| 500 PDFs/min         | `docker compose up --scale worker=50`        |
| 10M+ documents       | Switch pgvector to IVFFlat index; add ES shards |
| < 500ms query p95    | Enable GPU for embeddings + reranker         |
| High availability    | Add replicas for API, workers, Redis Sentinel |

## Spec documents

See `docs/specs/` for full team-shareable specs:

- `MASTER_SPEC.md` — architecture, tech choices, phases, non-functional requirements
- `API_SPEC.md` — complete REST API contract with request/response schemas
- `AGENT_SPEC.md` — agent responsibilities, inputs/outputs, testing patterns

## License

MIT
