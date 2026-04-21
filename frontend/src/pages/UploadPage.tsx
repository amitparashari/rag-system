import React, { useState, useCallback, useEffect } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, FileText, X, CheckCircle, AlertCircle, Loader2, Tag, FolderOpen } from 'lucide-react'
import { documentsApi } from '@/api'
import { useDocumentsStore } from '@/stores'
import type { TaskProgress } from '@/types'
import './UploadPage.css'

interface FileEntry {
  file: File
  id: string
  taskId?: string
  status: 'queued' | 'uploading' | 'processing' | 'done' | 'error'
  progress: number
  step?: string
  error?: string
}

export default function UploadPage() {
  const [files, setFiles] = useState<FileEntry[]>([])
  const [tags, setTags] = useState('')
  const [collection, setCollection] = useState('')
  const [isUploading, setIsUploading] = useState(false)
  const setUploadProgress = useDocumentsStore(s => s.setUploadProgress)

  const onDrop = useCallback((accepted: File[]) => {
    const newEntries: FileEntry[] = accepted
      .filter(f => f.type === 'application/pdf')
      .map(f => ({
        file: f,
        id: Math.random().toString(36).slice(2),
        status: 'queued',
        progress: 0,
      }))
    setFiles(prev => [...prev, ...newEntries])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'application/pdf': ['.pdf'] },
    multiple: true,
  })

  const removeFile = (id: string) => {
    setFiles(prev => prev.filter(f => f.id !== id))
  }

  const upload = async () => {
    const queued = files.filter(f => f.status === 'queued')
    if (!queued.length) return
    setIsUploading(true)

    // Mark all as uploading
    setFiles(prev => prev.map(f =>
      f.status === 'queued' ? { ...f, status: 'uploading' } : f
    ))

    try {
      const resp = await documentsApi.upload(
        queued.map(f => f.file),
        tags || undefined,
        collection || undefined,
      )

      // Assign task IDs
      setFiles(prev => prev.map((f, i) => {
        const qi = queued.findIndex(q => q.id === f.id)
        if (qi === -1) return f
        return { ...f, status: 'processing', taskId: resp.task_ids[qi], progress: 0.1 }
      }))

      // Poll task progress
      resp.task_ids.forEach(taskId => pollTask(taskId))
    } catch {
      setFiles(prev => prev.map(f =>
        f.status === 'uploading' ? { ...f, status: 'error', error: 'Upload failed' } : f
      ))
    } finally {
      setIsUploading(false)
    }
  }

  const pollTask = async (taskId: string) => {
    const interval = setInterval(async () => {
      try {
        const prog: TaskProgress = await documentsApi.taskStatus(taskId)
        setFiles(prev => prev.map(f => {
          if (f.taskId !== taskId) return f
          if (prog.status === 'SUCCESS') {
            clearInterval(interval)
            return { ...f, status: 'done', progress: 1 }
          }
          if (prog.status === 'FAILURE') {
            clearInterval(interval)
            return { ...f, status: 'error', error: 'Processing failed' }
          }
          return {
            ...f,
            progress: prog.progress,
            step: prog.current_step,
            status: 'processing',
          }
        }))
        setUploadProgress(taskId, prog.progress)
      } catch {
        clearInterval(interval)
      }
    }, 2000)
  }

  const queuedCount = files.filter(f => f.status === 'queued').length
  const doneCount = files.filter(f => f.status === 'done').length

  return (
    <div className="upload-page">
      <header className="upload-header">
        <span className="upload-header__title">Upload</span>
      </header>

      <div className="upload-content">
        {/* Drop zone */}
        <div
          {...getRootProps()}
          className={`dropzone ${isDragActive ? 'dropzone--active' : ''}`}
        >
          <input {...getInputProps()} />
          <div className="dropzone__icon">
            <Upload size={28} />
          </div>
          {isDragActive ? (
            <p className="dropzone__primary">Drop PDFs here</p>
          ) : (
            <>
              <p className="dropzone__primary">Drag PDFs here or click to browse</p>
              <p className="dropzone__secondary">PDF files only · Max 200 MB per file</p>
            </>
          )}
        </div>

        {/* Metadata */}
        {files.length > 0 && (
          <div className="upload-meta animate-fade-in">
            <div className="upload-meta__field">
              <label className="upload-meta__label">
                <Tag size={12} /> Tags
              </label>
              <input
                className="upload-meta__input"
                placeholder="finance, 2024, quarterly (comma-separated)"
                value={tags}
                onChange={e => setTags(e.target.value)}
              />
            </div>
            <div className="upload-meta__field">
              <label className="upload-meta__label">
                <FolderOpen size={12} /> Collection
              </label>
              <input
                className="upload-meta__input"
                placeholder="e.g. annual-reports"
                value={collection}
                onChange={e => setCollection(e.target.value)}
              />
            </div>
          </div>
        )}

        {/* File list */}
        {files.length > 0 && (
          <div className="upload-files animate-fade-in">
            <div className="upload-files__header">
              <span>{files.length} file{files.length !== 1 ? 's' : ''}</span>
              {doneCount > 0 && (
                <span className="upload-files__done">{doneCount} indexed</span>
              )}
            </div>
            {files.map(f => (
              <FileRow key={f.id} entry={f} onRemove={() => removeFile(f.id)} />
            ))}
          </div>
        )}

        {/* Submit */}
        {queuedCount > 0 && (
          <button
            className="upload-btn animate-fade-in"
            onClick={upload}
            disabled={isUploading}
          >
            {isUploading
              ? <><Loader2 size={15} className="animate-spin" /> Uploading…</>
              : <><Upload size={15} /> Ingest {queuedCount} file{queuedCount !== 1 ? 's' : ''}</>
            }
          </button>
        )}
      </div>
    </div>
  )
}

function FileRow({ entry, onRemove }: { entry: FileEntry; onRemove: () => void }) {
  const sizeKB = (entry.file.size / 1024).toFixed(0)

  return (
    <div className="file-row">
      <div className="file-row__icon">
        <FileText size={16} />
      </div>
      <div className="file-row__info">
        <span className="file-row__name">{entry.file.name}</span>
        <div className="file-row__sub">
          <span>{sizeKB} KB</span>
          {entry.step && <span className="file-row__step">{entry.step.replace(/_/g, ' ')}</span>}
        </div>
        {(entry.status === 'processing' || entry.status === 'uploading') && (
          <div className="file-row__bar">
            <div
              className="file-row__bar-fill"
              style={{ width: `${entry.progress * 100}%` }}
            />
          </div>
        )}
      </div>
      <div className="file-row__status">
        {entry.status === 'queued'      && <span className="file-row__badge file-row__badge--queued">queued</span>}
        {entry.status === 'uploading'   && <Loader2 size={14} className="animate-spin" style={{ color: 'var(--accent)' }} />}
        {entry.status === 'processing'  && <Loader2 size={14} className="animate-spin" style={{ color: 'var(--teal)' }} />}
        {entry.status === 'done'        && <CheckCircle size={15} style={{ color: 'var(--green)' }} />}
        {entry.status === 'error'       && <AlertCircle size={15} style={{ color: 'var(--red)' }} title={entry.error} />}
      </div>
      {entry.status === 'queued' && (
        <button className="file-row__remove" onClick={onRemove} title="Remove">
          <X size={13} />
        </button>
      )}
    </div>
  )
}
