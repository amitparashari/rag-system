# Frontend Documentation

## Overview

The frontend is a React + TypeScript single-page application that provides a chat interface for querying the RAG system, document management, file uploads, and system monitoring.

**Entry point:** `frontend/src/main.tsx`
**Framework:** React 18 + TypeScript 5
**Build tool:** Vite

---

## Tech Stack

| Concern | Library | Version |
|---|---|---|
| UI Framework | React | 18.3.1 |
| Language | TypeScript | 5.5.3 |
| Routing | React Router | 6.24.0 |
| State management | Zustand | 4.5.2 |
| Data fetching | TanStack React Query | 5.45.1 |
| HTTP client | Axios | 1.7.2 |
| Styling | Tailwind CSS + CSS files | 3.4.4 |
| Icons | Lucide React | 0.400.0 |
| Markdown rendering | react-markdown + remark-gfm | 9.0.1 |
| File upload | react-dropzone | 14.2.3 |
| Animation | framer-motion | 11.2.12 |
| Date formatting | date-fns | 3.6.0 |
| Class utilities | clsx | 2.1.1 |

---

## Directory Structure

```
frontend/src/
├── App.tsx                        # Root component — router, React Query, system polling
├── main.tsx                       # ReactDOM entry point
│
├── pages/
│   ├── ChatPage.tsx               # Main query/chat interface
│   ├── DocumentsPage.tsx          # Document listing and management
│   ├── UploadPage.tsx             # PDF upload with progress tracking
│   └── StatusPage.tsx             # System health dashboard
│
├── components/
│   ├── chat/
│   │   ├── MessageBubble.tsx      # Chat message with citations and agent trace
│   │   └── FilterPanel.tsx        # Query filters (collection, tags, dates)
│   ├── layout/
│   │   └── Sidebar.tsx            # Navigation sidebar
│   └── common/
│       ├── Badge.tsx              # Status badge
│       ├── Spinner.tsx            # Loading spinner
│       └── Toast.tsx              # Auto-dismissing notification
│
├── hooks/
│   ├── useDocuments.ts            # React Query hook — fetch documents list
│   ├── useTaskStatus.ts           # React Query hook — poll upload task status
│   └── useSystemStatus.ts         # React Query hook — fetch system health
│
├── stores/
│   └── index.ts                   # Zustand stores (chat, documents, system)
│
├── api/
│   └── index.ts                   # Axios client and all API endpoint functions
│
├── types/
│   └── index.ts                   # TypeScript interfaces and types
│
└── utils/
    ├── cn.ts                      # clsx wrapper for conditional class names
    └── format.ts                  # formatBytes, formatDate, truncate helpers
```

---

## Routes

Defined in `App.tsx`:

| Path | Page | Description |
|---|---|---|
| `/` | ChatPage | Main RAG query interface |
| `/documents` | DocumentsPage | Browse, search, and delete documents |
| `/upload` | UploadPage | Upload PDFs for ingestion |
| `/status` | StatusPage | System health and cache management |
| `*` | Redirect → `/` | Any unknown route redirects to chat |

---

## Pages

### ChatPage (`/`)

The main interface for querying the RAG system.

**Features:**
- Auto-resizing textarea for query input
- Streaming response via Server-Sent Events
- Markdown rendering of answers
- Expandable citations (document title, section, page, relevance score, text excerpt)
- Collapsible agent trace (shows each pipeline step with duration)
- Confidence badge and latency/cache indicators
- Query suggestion prompts on empty state
- Insufficient evidence (503) error handling
- Collapsible filter panel

**Flow:**
```
User types query → submit
      │
      ▼
POST /api/v1/query  (or /query/stream for SSE)
      │
      ▼
Response renders with answer + citations + agent trace
```

---

### DocumentsPage (`/documents`)

Paginated table of all indexed documents.

**Features:**
- Search by filename or title
- Filter by status (All / Indexed / Processing / Pending / Failed)
- 20 documents per page with pagination controls
- Document metadata: filename, collection, chunk count, status badge, indexed date
- Delete with confirmation dialog
- Refresh button

---

### UploadPage (`/upload`)

PDF upload interface with real-time progress tracking.

**Features:**
- Drag-and-drop zone (react-dropzone, PDF only)
- Metadata input: tags (comma-separated), collection name
- File list with individual progress bars
- Status per file: queued → uploading → processing → done / error
- Polls `/agents/tasks/{taskId}` every 2 seconds until completion
- Progress stored in Zustand `uploadProgress` map

**Flow:**
```
Drop PDFs → fill metadata → Upload
      │
      ▼
POST /api/v1/documents/upload
      │
      ▼
Receive task_ids[]
      │
      ▼
Poll GET /agents/tasks/{taskId} every 2s
      │
      ▼
Progress bar updates until SUCCESS or FAILURE
```

---

### StatusPage (`/status`)

System monitoring dashboard.

**Features:**
- Index stats: total documents, chunks, vector dimensions, last optimized
- Agent health cards: status dot (healthy/degraded/down), active task count
- Ingestion queue: pending, processing, failed counts
- Cache flush: by scope (queries / embeddings / all)
- Auto-refreshes every 30 seconds

---

## Components

### MessageBubble

Renders a single chat message with all metadata.

**Props:** `ChatMessage`

**States handled:**
| Status | Display |
|---|---|
| `sending` | Spinner |
| `streaming` | Typing indicator |
| `done` | Full answer + citations + agent trace |
| `error` | Red error message |
| `insufficient_evidence` | Warning with confidence score and suggestion |

**Citations:** Expandable list showing document title, section, page number, relevance score, and text excerpt.

**Agent trace:** Collapsible list of pipeline steps — agent name, action, and duration in ms.

---

### FilterPanel

Query filter controls shown above the chat input.

**Filters available:**
- Collection (reports, contracts, research, financial, legal)
- Tags (free text input + common tag suggestions)
- Date from / Date to

---

### Sidebar

Persistent left navigation.

**Items:**
- Chat (with active highlight)
- Documents (with total document count)
- Upload (with pending upload badge)
- System Status (with health indicator dot)

---

### Common Components

| Component | Props | Description |
|---|---|---|
| `Badge` | `status: DocumentStatus` | Color-coded status pill |
| `Spinner` | `size?` | Rotating Loader2 icon |
| `Toast` | `message, type` | Auto-dismisses after 3s |

---

## State Management (Zustand)

Three stores defined in `stores/index.ts`:

### useChatStore

```typescript
{
  messages: ChatMessage[]          // full conversation history
  isLoading: boolean               // query in progress
  filters: QueryFilters            // active query filters

  addMessage(msg) → id             // add message, returns generated id
  updateMessage(id, patch)         // patch existing message (e.g. update status)
  clearMessages()                  // reset conversation
  setFilters(f)                    // update active filters
  setLoading(v)                    // set loading state
}
```

### useDocumentsStore

```typescript
{
  documents: Document[]            // current page of documents
  total: number                    // total count across all pages
  page: number                     // current page number
  isLoading: boolean
  uploadProgress: Record<string, number>  // taskId → 0.0 to 1.0

  setDocuments(docs, total)        // replace document list
  upsertDocument(doc)              // insert or update a document
  removeDocument(id)               // delete from list
  setPage(n)                       // change page
  setUploadProgress(taskId, n)     // update progress for a task
  clearUploadProgress(taskId)      // remove task from progress map
}
```

### useSystemStore

```typescript
{
  status: SystemStatus | null      // latest system health snapshot
  setStatus(s)                     // update from polling
}
```

---

## API Layer

Defined in `api/index.ts`. Uses Axios with:
- Base URL: `${VITE_API_BASE_URL}/api/v1`
- Timeout: 60 seconds

### documentsApi

| Method | HTTP | Endpoint | Description |
|---|---|---|---|
| `list(params?)` | GET | `/documents` | Paginated document list |
| `get(id)` | GET | `/documents/{id}` | Single document |
| `delete(id)` | DELETE | `/documents/{id}` | Delete document |
| `upload(files, tags?, collection?)` | POST | `/documents/upload` | Multipart upload |
| `taskStatus(taskId)` | GET | `/agents/tasks/{taskId}` | Upload task progress |

### queryApi

| Method | HTTP | Endpoint | Description |
|---|---|---|---|
| `query(req)` | POST | `/query` | Standard query, returns full response |
| `stream(req, onChunk, onDone)` | POST | `/query/stream` | SSE streaming response |

**Streaming implementation:**
```
fetch /query/stream (POST)
      │
      ▼
ReadableStream → TextDecoder
      │
      ▼
Parse SSE lines starting with "data: "
      │
      ├── d.token → onChunk(token)       ← append to message content
      └── d.status === 'complete' → onDone(d)
```

### systemApi

| Method | HTTP | Endpoint | Description |
|---|---|---|---|
| `status()` | GET | `/agents/status` | System health and queue metrics |
| `health()` | GET | `/health` | Simple health check |
| `flushCache(scope)` | POST | `/cache/flush` | Flush query/embedding/all cache |

---

## Custom Hooks

### useDocuments(params?)
```typescript
// Wraps documentsApi.list() with React Query
// staleTime: 30s
// Returns: { data, isLoading, error, refetch }
```

### useTaskStatus(taskId)
```typescript
// Polls documentsApi.taskStatus() every 2s
// Stops polling when status is SUCCESS or FAILURE
// Returns: { data: TaskProgress, isLoading }
```

### useSystemStatus()
```typescript
// Polls systemApi.status() every 30s
// retry: 0 (backend may not be running in dev)
// Returns: { data: SystemStatus, isLoading }
```

---

## TypeScript Types

### Document Types
```typescript
type DocumentStatus = 'pending' | 'processing' | 'indexed' | 'failed'

interface Document {
  id, filename, title, author?, document_date?, document_type?
  language, page_count?, file_size_bytes?, collection?, tags[]
  status, chunk_count?, created_at, indexed_at?, error_message?
}
```

### Query Types
```typescript
interface QueryRequest {
  query: string
  filters?: { collection?, tags?, date_from?, date_to?, document_ids? }
  options?: { top_k?, hybrid_alpha?, rerank?, use_cache?, language? }
}

interface QueryResponse {
  query_id, answer, confidence, citations[]
  agent_trace[], latency_ms, cached
}

interface Citation {
  index, document_id, document_title, chunk_id
  section, page, text_excerpt, relevance_score
}
```

### Chat Types
```typescript
type MessageRole   = 'user' | 'assistant' | 'system'
type MessageStatus = 'sending' | 'streaming' | 'done' | 'error' | 'insufficient_evidence'

interface ChatMessage {
  id, role, content, status
  response?: QueryResponse
  error?: InsufficientEvidenceError
  timestamp: Date
}
```

### Upload Types
```typescript
type TaskStatus = 'PENDING' | 'PROGRESS' | 'SUCCESS' | 'FAILURE'

interface TaskProgress {
  task_id, status, progress  // 0.0 to 1.0
  document_id?, current_step?, steps_completed?[]
  estimated_remaining_seconds?
}
```

### System Types
```typescript
interface SystemStatus {
  agents: Record<string, { status: 'healthy'|'degraded'|'down', active_tasks: number }>
  queue: { ingestion_pending, ingestion_processing, ingestion_failed }
  index_stats: { total_documents, total_chunks, vector_dimensions, index_type, last_optimized }
}
```

---

## Data Flow Summary

```
App.tsx
  │
  ├── QueryClientProvider (React Query)
  ├── BrowserRouter (React Router)
  └── AppShell
        │
        ├── Sidebar          ← reads useSystemStore, useDocumentsStore
        │
        └── Routes
              │
              ├── ChatPage
              │     ├── useChatStore       (messages, filters, loading)
              │     ├── queryApi.query()   (POST /query)
              │     └── MessageBubble      (renders each message)
              │
              ├── DocumentsPage
              │     ├── useDocuments()     (GET /documents)
              │     ├── useDocumentsStore  (pagination, delete)
              │     └── documentsApi.delete()
              │
              ├── UploadPage
              │     ├── documentsApi.upload()    (POST /documents/upload)
              │     ├── useTaskStatus(taskId)    (polls every 2s)
              │     └── useDocumentsStore.setUploadProgress()
              │
              └── StatusPage
                    ├── useSystemStatus()   (GET /agents/status every 30s)
                    └── systemApi.flushCache()
```

---

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `VITE_API_BASE_URL` | Backend API base URL | `""` (same origin) |

Set in `.env` or passed at build time:
```bash
VITE_API_BASE_URL=http://localhost:8000
```
