import { create } from 'zustand'
import type { ChatMessage, Document, QueryFilters, SystemStatus } from '@/types'
import { v4 as uuid } from 'crypto'

// ── Chat store ───────────────────────────────────────────────────────────────

interface ChatStore {
  messages: ChatMessage[]
  isLoading: boolean
  filters: QueryFilters
  addMessage: (msg: Omit<ChatMessage, 'id' | 'timestamp'>) => string
  updateMessage: (id: string, patch: Partial<ChatMessage>) => void
  clearMessages: () => void
  setFilters: (f: QueryFilters) => void
  setLoading: (v: boolean) => void
}

export const useChatStore = create<ChatStore>((set) => ({
  messages: [],
  isLoading: false,
  filters: {},

  addMessage: (msg) => {
    const id = Math.random().toString(36).slice(2)
    set(s => ({
      messages: [...s.messages, { ...msg, id, timestamp: new Date() }],
    }))
    return id
  },

  updateMessage: (id, patch) =>
    set(s => ({
      messages: s.messages.map(m => m.id === id ? { ...m, ...patch } : m),
    })),

  clearMessages: () => set({ messages: [] }),
  setFilters: (filters) => set({ filters }),
  setLoading: (isLoading) => set({ isLoading }),
}))

// ── Documents store ──────────────────────────────────────────────────────────

interface DocumentsStore {
  documents: Document[]
  total: number
  page: number
  isLoading: boolean
  uploadProgress: Record<string, number>   // taskId → 0-1
  setDocuments: (docs: Document[], total: number) => void
  upsertDocument: (doc: Document) => void
  removeDocument: (id: string) => void
  setPage: (n: number) => void
  setLoading: (v: boolean) => void
  setUploadProgress: (taskId: string, progress: number) => void
  clearUploadProgress: (taskId: string) => void
}

export const useDocumentsStore = create<DocumentsStore>((set) => ({
  documents: [],
  total: 0,
  page: 1,
  isLoading: false,
  uploadProgress: {},

  setDocuments: (documents, total) => set({ documents, total }),
  upsertDocument: (doc) =>
    set(s => ({
      documents: s.documents.some(d => d.id === doc.id)
        ? s.documents.map(d => d.id === doc.id ? doc : d)
        : [doc, ...s.documents],
    })),
  removeDocument: (id) =>
    set(s => ({ documents: s.documents.filter(d => d.id !== id) })),
  setPage: (page) => set({ page }),
  setLoading: (isLoading) => set({ isLoading }),
  setUploadProgress: (taskId, progress) =>
    set(s => ({ uploadProgress: { ...s.uploadProgress, [taskId]: progress } })),
  clearUploadProgress: (taskId) =>
    set(s => {
      const { [taskId]: _, ...rest } = s.uploadProgress
      return { uploadProgress: rest }
    }),
}))

// ── System store ─────────────────────────────────────────────────────────────

interface SystemStore {
  status: SystemStatus | null
  setStatus: (s: SystemStatus) => void
}

export const useSystemStore = create<SystemStore>((set) => ({
  status: null,
  setStatus: (status) => set({ status }),
}))
