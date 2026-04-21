import React, { useEffect, useState } from 'react'
import { Search, Trash2, FileText, RefreshCw, ChevronLeft, ChevronRight } from 'lucide-react'
import { documentsApi } from '@/api'
import { useDocumentsStore } from '@/stores'
import type { Document, DocumentStatus } from '@/types'
import { formatDistanceToNow } from 'date-fns'
import './DocumentsPage.css'

const STATUS_LABELS: Record<DocumentStatus, string> = {
  pending: 'Pending',
  processing: 'Processing',
  indexed: 'Indexed',
  failed: 'Failed',
}

export default function DocumentsPage() {
  const { documents, total, page, isLoading, setDocuments, removeDocument, setPage, setLoading } =
    useDocumentsStore()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState<DocumentStatus | ''>('')

  const load = async (p = page) => {
    setLoading(true)
    try {
      const data = await documentsApi.list({
        page: p,
        page_size: 20,
        ...(search ? { search } : {}),
        ...(statusFilter ? { status: statusFilter } : {}),
      })
      setDocuments(data.documents, data.total)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load(1) }, [search, statusFilter])

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this document and all its chunks?')) return
    await documentsApi.delete(id)
    removeDocument(id)
  }

  const totalPages = Math.ceil(total / 20)

  return (
    <div className="docs-page">
      <header className="docs-header">
        <span className="docs-header__title">Documents</span>
        <span className="docs-header__count">{total.toLocaleString()} total</span>
      </header>

      {/* Toolbar */}
      <div className="docs-toolbar">
        <div className="docs-search">
          <Search size={14} className="docs-search__icon" />
          <input
            className="docs-search__input"
            placeholder="Search documents…"
            value={search}
            onChange={e => setSearch(e.target.value)}
          />
        </div>
        <div className="docs-filters">
          {(['', 'indexed', 'processing', 'pending', 'failed'] as const).map(s => (
            <button
              key={s}
              className={`docs-filter-btn ${statusFilter === s ? 'docs-filter-btn--active' : ''}`}
              onClick={() => setStatusFilter(s)}
            >
              {s === '' ? 'All' : STATUS_LABELS[s]}
            </button>
          ))}
        </div>
        <button className="docs-refresh" onClick={() => load()} disabled={isLoading} title="Refresh">
          <RefreshCw size={13} className={isLoading ? 'animate-spin' : ''} />
        </button>
      </div>

      {/* Table */}
      <div className="docs-table-wrap">
        {isLoading && documents.length === 0 ? (
          <div className="docs-loading">
            {Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 44, borderRadius: 6 }} />
            ))}
          </div>
        ) : documents.length === 0 ? (
          <div className="docs-empty">
            <FileText size={32} />
            <p>No documents found</p>
            <p className="docs-empty__sub">Upload PDFs to get started</p>
          </div>
        ) : (
          <table className="docs-table">
            <thead>
              <tr>
                <th>Document</th>
                <th>Collection</th>
                <th>Chunks</th>
                <th>Status</th>
                <th>Indexed</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {documents.map(doc => (
                <DocumentRow key={doc.id} doc={doc} onDelete={handleDelete} />
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="docs-pagination">
          <button
            className="docs-page-btn"
            disabled={page <= 1}
            onClick={() => { setPage(page - 1); load(page - 1) }}
          >
            <ChevronLeft size={14} />
          </button>
          <span className="docs-page-info">
            {page} / {totalPages}
          </span>
          <button
            className="docs-page-btn"
            disabled={page >= totalPages}
            onClick={() => { setPage(page + 1); load(page + 1) }}
          >
            <ChevronRight size={14} />
          </button>
        </div>
      )}
    </div>
  )
}

function DocumentRow({ doc, onDelete }: { doc: Document; onDelete: (id: string) => void }) {
  return (
    <tr className="docs-row">
      <td className="docs-row__main">
        <div className="docs-row__name">{doc.title || doc.filename}</div>
        {doc.author && <div className="docs-row__author">{doc.author}</div>}
      </td>
      <td>
        {doc.collection
          ? <span className="docs-tag">{doc.collection}</span>
          : <span className="docs-na">—</span>}
      </td>
      <td className="docs-row__num">
        {doc.chunk_count != null ? doc.chunk_count.toLocaleString() : '—'}
      </td>
      <td>
        <StatusBadge status={doc.status} />
      </td>
      <td className="docs-row__date">
        {doc.indexed_at
          ? formatDistanceToNow(new Date(doc.indexed_at), { addSuffix: true })
          : '—'}
      </td>
      <td>
        <button
          className="docs-delete"
          onClick={() => onDelete(doc.id)}
          title="Delete document"
        >
          <Trash2 size={13} />
        </button>
      </td>
    </tr>
  )
}

function StatusBadge({ status }: { status: DocumentStatus }) {
  return (
    <span className={`status-badge status-badge--${status}`}>
      {STATUS_LABELS[status]}
    </span>
  )
}
