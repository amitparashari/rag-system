import React, { useState, useRef, useEffect, useCallback } from 'react'
import { Send, Sparkles, RefreshCw, X, SlidersHorizontal } from 'lucide-react'
import { useChatStore } from '@/stores'
import { queryApi } from '@/api'
import type { QueryResponse, InsufficientEvidenceError } from '@/types'
import MessageBubble from '@/components/chat/MessageBubble'
import FilterPanel from '@/components/chat/FilterPanel'
import './ChatPage.css'

const SUGGESTIONS = [
  'What are the key findings in the uploaded reports?',
  'Summarise the executive summary of the latest document',
  'What risks are identified across all documents?',
  'Compare the methodology sections',
]

export default function ChatPage() {
  const [input, setInput] = useState('')
  const [showFilters, setShowFilters] = useState(false)
  const { messages, isLoading, filters, addMessage, updateMessage, setLoading } = useChatStore()
  const bottomRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  // Auto-scroll on new messages
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Auto-resize textarea
  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = Math.min(el.scrollHeight, 160) + 'px'
  }, [input])

  const submit = useCallback(async () => {
    const q = input.trim()
    if (!q || isLoading) return
    setInput('')

    // Add user message
    addMessage({ role: 'user', content: q, status: 'done' })

    // Add assistant placeholder
    const assistantId = addMessage({ role: 'assistant', content: '', status: 'sending' })
    setLoading(true)

    try {
      updateMessage(assistantId, { status: 'streaming' })
      const resp: QueryResponse = await queryApi.query({
        query: q,
        filters,
        options: { rerank: true, use_cache: true },
      })
      updateMessage(assistantId, {
        content: resp.answer,
        response: resp,
        status: 'done',
      })
    } catch (err: unknown) {
      const axiosErr = err as { response?: { status: number; data: InsufficientEvidenceError } }
      if (axiosErr?.response?.status === 503) {
        updateMessage(assistantId, {
          status: 'insufficient_evidence',
          error: axiosErr.response.data,
          content: axiosErr.response.data.message,
        })
      } else {
        updateMessage(assistantId, {
          status: 'error',
          content: 'An error occurred. Please try again.',
        })
      }
    } finally {
      setLoading(false)
    }
  }, [input, isLoading, filters, addMessage, updateMessage, setLoading])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  const isEmpty = messages.length === 0

  return (
    <div className="chat-page">
      {/* Header */}
      <header className="chat-header">
        <div className="chat-header__left">
          <span className="chat-header__title">Query</span>
          {Object.keys(filters).some(k => (filters as Record<string, unknown>)[k]) && (
            <span className="chat-header__filter-badge">filters active</span>
          )}
        </div>
        <div className="chat-header__actions">
          <button
            className={`chat-header__btn ${showFilters ? 'chat-header__btn--active' : ''}`}
            onClick={() => setShowFilters(v => !v)}
            title="Toggle filters"
          >
            <SlidersHorizontal size={14} />
            <span>Filters</span>
          </button>
        </div>
      </header>

      {/* Filter panel */}
      {showFilters && <FilterPanel />}

      {/* Messages area */}
      <div className="chat-messages">
        {isEmpty ? (
          <div className="chat-empty animate-fade-in">
            <div className="chat-empty__icon">
              <Sparkles size={24} />
            </div>
            <h2 className="chat-empty__title">Ask anything about your documents</h2>
            <p className="chat-empty__sub">
              Every answer is grounded in your indexed PDFs with source citations.
            </p>
            <div className="chat-empty__suggestions">
              {SUGGESTIONS.map(s => (
                <button
                  key={s}
                  className="chat-suggestion"
                  onClick={() => { setInput(s); textareaRef.current?.focus() }}
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <>
            {messages.map((msg, i) => (
              <div
                key={msg.id}
                className="animate-fade-in"
                style={{ animationDelay: `${i * 0.03}s` }}
              >
                <MessageBubble message={msg} />
              </div>
            ))}
            {isLoading && (
              <div className="chat-thinking">
                <span className="chat-thinking__dot" />
                <span className="chat-thinking__dot" />
                <span className="chat-thinking__dot" />
              </div>
            )}
          </>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div className="chat-input-area">
        <div className="chat-input-wrap">
          <textarea
            ref={textareaRef}
            className="chat-input"
            placeholder="Ask a question about your documents…"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            rows={1}
            disabled={isLoading}
          />
          <button
            className="chat-send"
            onClick={submit}
            disabled={!input.trim() || isLoading}
            title="Send (Enter)"
          >
            {isLoading
              ? <RefreshCw size={15} className="animate-spin" />
              : <Send size={15} />
            }
          </button>
        </div>
        <p className="chat-input-hint">
          Enter to send · Shift+Enter for new line · Answers grounded with citations
        </p>
      </div>
    </div>
  )
}
