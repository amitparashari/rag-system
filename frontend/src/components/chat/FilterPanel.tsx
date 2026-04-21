import React, { useState } from 'react'
import { X, Calendar, FolderOpen, Tag } from 'lucide-react'
import { useChatStore } from '@/stores'
import './FilterPanel.css'

const COLLECTIONS = ['reports', 'contracts', 'research', 'financial', 'legal']
const COMMON_TAGS = ['2024', '2023', 'Q1', 'Q2', 'Q3', 'Q4', 'finance', 'risk', 'strategy']

export default function FilterPanel() {
  const { filters, setFilters } = useChatStore()
  const [tagInput, setTagInput] = useState('')

  const update = (patch: Partial<typeof filters>) =>
    setFilters({ ...filters, ...patch })

  const addTag = (tag: string) => {
    const t = tag.trim().toLowerCase()
    if (!t) return
    const existing = filters.tags ?? []
    if (!existing.includes(t)) update({ tags: [...existing, t] })
    setTagInput('')
  }

  const removeTag = (tag: string) =>
    update({ tags: (filters.tags ?? []).filter(t => t !== tag) })

  const clearAll = () => setFilters({})

  const hasFilters = Object.values(filters).some(v =>
    Array.isArray(v) ? v.length > 0 : Boolean(v)
  )

  return (
    <div className="filter-panel animate-fade-in">
      <div className="filter-panel__header">
        <span className="filter-panel__title">Filters</span>
        {hasFilters && (
          <button className="filter-panel__clear" onClick={clearAll}>
            <X size={12} /> Clear all
          </button>
        )}
      </div>

      <div className="filter-panel__body">
        {/* Collection */}
        <div className="filter-group">
          <label className="filter-label">
            <FolderOpen size={11} /> Collection
          </label>
          <div className="filter-pills">
            <button
              className={`filter-pill ${!filters.collection ? 'filter-pill--active' : ''}`}
              onClick={() => update({ collection: undefined })}
            >
              All
            </button>
            {COLLECTIONS.map(c => (
              <button
                key={c}
                className={`filter-pill ${filters.collection === c ? 'filter-pill--active' : ''}`}
                onClick={() => update({ collection: filters.collection === c ? undefined : c })}
              >
                {c}
              </button>
            ))}
          </div>
        </div>

        {/* Tags */}
        <div className="filter-group">
          <label className="filter-label">
            <Tag size={11} /> Tags
          </label>
          <div className="filter-tags-input">
            <input
              className="filter-input"
              placeholder="Add tag…"
              value={tagInput}
              onChange={e => setTagInput(e.target.value)}
              onKeyDown={e => {
                if (e.key === 'Enter' || e.key === ',') {
                  e.preventDefault()
                  addTag(tagInput)
                }
              }}
            />
          </div>
          <div className="filter-pills">
            {COMMON_TAGS.map(t => (
              <button
                key={t}
                className={`filter-pill ${(filters.tags ?? []).includes(t) ? 'filter-pill--active' : ''}`}
                onClick={() =>
                  (filters.tags ?? []).includes(t) ? removeTag(t) : addTag(t)
                }
              >
                {t}
              </button>
            ))}
          </div>
          {(filters.tags ?? []).length > 0 && (
            <div className="filter-active-tags">
              {filters.tags!.map(t => (
                <span key={t} className="filter-active-tag">
                  {t}
                  <button onClick={() => removeTag(t)}>
                    <X size={10} />
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Date range */}
        <div className="filter-group">
          <label className="filter-label">
            <Calendar size={11} /> Date range
          </label>
          <div className="filter-dates">
            <input
              type="date"
              className="filter-input filter-input--date"
              value={filters.date_from ?? ''}
              onChange={e => update({ date_from: e.target.value || undefined })}
            />
            <span className="filter-dates__sep">to</span>
            <input
              type="date"
              className="filter-input filter-input--date"
              value={filters.date_to ?? ''}
              onChange={e => update({ date_to: e.target.value || undefined })}
            />
          </div>
        </div>
      </div>
    </div>
  )
}
