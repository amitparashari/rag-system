import axios from 'axios'
import type {
  Document, DocumentsResponse, QueryRequest, QueryResponse,
  UploadResponse, TaskProgress, SystemStatus,
} from '@/types'

const BASE = import.meta.env.VITE_API_BASE_URL || ''

export const api = axios.create({
  baseURL: `${BASE}/api/v1`,
  timeout: 60_000,
})

// ── Documents ────────────────────────────────────────────────────────────────

export const documentsApi = {
  list: (params?: Record<string, unknown>) =>
    api.get<DocumentsResponse>('/documents', { params }).then(r => r.data),

  get: (id: string) =>
    api.get<Document>(`/documents/${id}`).then(r => r.data),

  delete: (id: string) =>
    api.delete(`/documents/${id}`),

  upload: (files: File[], tags?: string, collection?: string) => {
    const form = new FormData()
    files.forEach(f => form.append('files', f))
    if (tags) form.append('tags', tags)
    if (collection) form.append('collection', collection)
    return api.post<UploadResponse>('/documents/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data)
  },

  taskStatus: (taskId: string) =>
    api.get<TaskProgress>(`/agents/tasks/${taskId}`).then(r => r.data),
}

// ── Query ────────────────────────────────────────────────────────────────────

export const queryApi = {
  query: (req: QueryRequest) =>
    api.post<QueryResponse>('/query', req).then(r => r.data),

  stream: (req: QueryRequest, onChunk: (text: string) => void, onDone: (data: unknown) => void) => {
    const ctrl = new AbortController()
    fetch(`${BASE}/api/v1/query/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
      signal: ctrl.signal,
    }).then(async res => {
      const reader = res.body!.getReader()
      const dec = new TextDecoder()
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = dec.decode(value)
        for (const line of chunk.split('\n')) {
          if (line.startsWith('data: ')) {
            try {
              const d = JSON.parse(line.slice(6))
              if (d.token) onChunk(d.token)
              if (d.status === 'complete') onDone(d)
            } catch { /* partial line */ }
          }
        }
      }
    })
    return () => ctrl.abort()
  },
}

// ── System ───────────────────────────────────────────────────────────────────

export const systemApi = {
  status: () => api.get<SystemStatus>('/agents/status').then(r => r.data),
  health: () => api.get('/health').then(r => r.data),
  flushCache: (scope: 'queries' | 'embeddings' | 'all') =>
    api.post('/cache/flush', { scope }).then(r => r.data),
}
