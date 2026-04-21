# Database Models

## Overview

There are 3 tables in the database, defined in `backend/app/models/models.py`.

```
┌──────────────┐          ┌─────────────────────┐
│  documents   │ 1──────* │   document_chunks   │
└──────────────┘          └─────────────────────┘

┌──────────────┐
│  query_logs  │  (standalone — no foreign keys)
└──────────────┘
```

---

## Table 1 — `documents`

Stores metadata about each uploaded PDF. Acts as the catalogue entry for a document.

| Column | Type | Description |
|---|---|---|
| `id` | UUID (PK) | Auto-generated unique identifier |
| `filename` | String(512) | Original uploaded filename |
| `title` | String(1024) | Extracted or provided document title |
| `author` | String(512) | Document author |
| `document_date` | DateTime | Date of the document |
| `document_type` | String(128) | e.g. "report", "contract", "invoice" |
| `language` | String(16) | Default: "en" |
| `page_count` | Integer | Total pages in the PDF |
| `file_size_bytes` | Integer | File size in bytes |
| `collection` | String(256) | Group label for related documents |
| `tags` | String[] | Array of labels e.g. ["2024", "Q4"] |
| `status` | Enum | Ingestion lifecycle status (see below) |
| `error_message` | Text | Error details if ingestion failed |
| `storage_path` | String(1024) | File path on disk or S3 |
| `created_at` | DateTime | Upload timestamp |
| `indexed_at` | DateTime | When ingestion completed |

### Status Lifecycle

```
Upload arrives  →  PENDING
Celery picks up →  PROCESSING
Embeddings done →  INDEXED     ← document is now queryable
Error occurred  →  FAILED
```

---

## Table 2 — `document_chunks`

Stores the individual text pieces cut from each document along with their vector embeddings. This is the table that gets searched on every query.

| Column | Type | Description |
|---|---|---|
| `id` | UUID (PK) | Auto-generated unique identifier |
| `document_id` | UUID (FK) | Foreign key → `documents.id` |
| `text` | Text | The actual chunk text content |
| `section` | String(512) | Detected section heading |
| `subsection` | String(512) | Detected sub-heading |
| `page_start` | Integer | First page of this chunk |
| `page_end` | Integer | Last page of this chunk |
| `chunk_index` | Integer | Position of chunk within the document |
| `token_count` | Integer | Number of tokens in the chunk |
| `embedding` | Vector(1024) | BGE-large embedding for semantic search |
| `es_doc_id` | String(256) | Elasticsearch document ID for BM25 search |
| `chunk_metadata` | JSON | Additional metadata (e.g. table, figure) |
| `created_at` | DateTime | When chunk was created |

### One Document → Many Chunks

```
annual_report.pdf
      │
      ├── chunk 0  (Executive Summary,       pages 1-2)
      ├── chunk 1  (Revenue section,         pages 3-4)
      ├── chunk 2  (Expenses section,        pages 5-6)
      ├── chunk 3  (Financial Highlights,    pages 5-6)
      └── ...
```

### Dual Search References

Each chunk exists in **two search systems**:
- `embedding` → stored in PostgreSQL with HNSW index for **semantic/vector search**
- `es_doc_id` → stored in Elasticsearch for **keyword/BM25 search**

Both are searched on every query and results are fused together (hybrid search).

---

## Table 3 — `query_logs`

An audit trail of every query made. Completely standalone — no foreign keys to other tables.

| Column | Type | Description |
|---|---|---|
| `id` | UUID (PK) | Auto-generated unique identifier |
| `query_text` | Text | The original user question |
| `expanded_query` | Text | Query after HyDE expansion |
| `filters_applied` | JSON | e.g. `{"collection": "finance"}` |
| `candidates_retrieved` | Integer | Chunks found after hybrid search (e.g. 100) |
| `final_chunks_used` | Integer | Chunks after reranking + MMR (e.g. 5) |
| `answer_text` | Text | The generated answer |
| `confidence_score` | Float | Grounding confidence 0.0 – 1.0 |
| `was_cached` | String | "true" or "false" |
| `latency_ms` | Integer | Total query time in milliseconds |
| `agents_invoked` | String[] | e.g. ["retrieval", "grounding", "synthesis", "critique"] |
| `unsupported_claims` | String[] | Claims in the answer not backed by chunks |
| `created_at` | DateTime | Query timestamp |

---

## Relationships

```
documents (1) ──────────────────── (many) document_chunks
     │                                          │
     │                                          │
     └── Document.chunks              DocumentChunk.document
         (relationship)               (back_populates)

cascade="all, delete-orphan"
→ deleting a document automatically deletes all its chunks
```

### SQLAlchemy Relationship Definition

```python
# In Document model
chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")

# In DocumentChunk model
document = relationship("Document", back_populates="chunks")
```

---

## How Tables Work Together During a Query

```
User asks: "What was the Q4 revenue?"
      │
      ▼
1. Embed query
      │
      ▼
2. Search document_chunks.embedding    ← vector search (pgvector HNSW)
   Search document_chunks via es_doc_id ← keyword search (Elasticsearch BM25)
      │
      ▼
3. Fuse + rerank results → pick best 5 chunks
      │
      ▼
4. Join document_chunks → documents    ← get title, author, page for citations
      │
      ▼
5. LLM generates answer from chunk text
      │
      ▼
6. Write to query_logs                 ← audit trail
      │
      ▼
Response: answer + citations (chunk text + document title + page number)
```

---

## Database Indexes

| Index | Table | Column | Type | Purpose |
|---|---|---|---|---|
| `idx_chunks_embedding_hnsw` | `document_chunks` | `embedding` | HNSW | Fast vector similarity search |
| `idx_documents_status` | `documents` | `status` | B-tree | Fast status filtering |
