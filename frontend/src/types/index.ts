// ── Document types ─────────────────────────────────────────────────────────

export type DocumentStatus = 'pending' | 'processing' | 'indexed' | 'failed'

export interface Document {
  id: string
  filename: string
  title: string
  author?: string
  document_date?: string
  document_type?: string
  language: string
  page_count?: number
  file_size_bytes?: number
  collection?: string
  tags: string[]
  status: DocumentStatus
  chunk_count?: number
  created_at: string
  indexed_at?: string
  error_message?: string
}

export interface DocumentsResponse {
  documents: Document[]
  total: number
  page: number
  page_size: number
}

// ── Query types ─────────────────────────────────────────────────────────────

export interface QueryFilters {
  collection?: string
  tags?: string[]
  date_from?: string
  date_to?: string
  document_ids?: string[]
}

export interface QueryOptions {
  top_k?: number
  hybrid_alpha?: number
  rerank?: boolean
  use_cache?: boolean
  language?: string
}

export interface QueryRequest {
  query: string
  filters?: QueryFilters
  options?: QueryOptions
}

export interface Citation {
  index: number
  document_id: string
  document_title: string
  chunk_id: string
  section: string
  page: number
  text_excerpt: string
  relevance_score: number
}

export interface AgentTraceStep {
  agent: string
  action: string
  duration_ms: number
  candidates?: number
  confidence?: number
  [key: string]: unknown
}

export interface QueryResponse {
  query_id: string
  answer: string
  confidence: number
  citations: Citation[]
  agent_trace: AgentTraceStep[]
  latency_ms: number
  cached: boolean
}

export interface InsufficientEvidenceError {
  error: 'insufficient_evidence'
  message: string
  confidence: number
  suggestion: string
}

// ── Upload types ────────────────────────────────────────────────────────────

export interface UploadResponse {
  task_ids: string[]
  message: string
  estimated_duration_seconds: number
}

export type TaskStatus = 'PENDING' | 'PROGRESS' | 'SUCCESS' | 'FAILURE'

export interface TaskProgress {
  task_id: string
  status: TaskStatus
  progress: number
  document_id?: string
  current_step?: string
  steps_completed?: string[]
  estimated_remaining_seconds?: number
}

// ── Chat types ──────────────────────────────────────────────────────────────

export type MessageRole = 'user' | 'assistant' | 'system'
export type MessageStatus = 'sending' | 'streaming' | 'done' | 'error' | 'insufficient_evidence'

export interface ChatMessage {
  id: string
  role: MessageRole
  content: string
  status: MessageStatus
  response?: QueryResponse
  error?: InsufficientEvidenceError
  timestamp: Date
}

// ── Agent types ─────────────────────────────────────────────────────────────

export interface AgentHealth {
  status: 'healthy' | 'degraded' | 'down'
  active_tasks: number
}

export interface SystemStatus {
  agents: Record<string, AgentHealth>
  queue: {
    ingestion_pending: number
    ingestion_processing: number
    ingestion_failed: number
  }
  index_stats: {
    total_documents: number
    total_chunks: number
    vector_dimensions: number
    index_type: string
    last_optimized: string
  }
}
