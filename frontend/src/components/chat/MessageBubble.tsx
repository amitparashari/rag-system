import React, { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ChevronDown, ChevronUp, AlertTriangle, Clock, Zap, BookOpen } from 'lucide-react'
import type { ChatMessage, Citation } from '@/types'
import './MessageBubble.css'

interface Props { message: ChatMessage }

export default function MessageBubble({ message }: Props) {
  const [showTrace, setShowTrace] = useState(false)
  const [expandedCitation, setExpandedCitation] = useState<number | null>(null)

  if (message.role === 'user') {
    return (
      <div className="bubble bubble--user">
        <div className="bubble__user-text">{message.content}</div>
        <span className="bubble__timestamp">{formatTime(message.timestamp)}</span>
      </div>
    )
  }

  // Assistant bubble
  const { response, status, error } = message

  return (
    <div className="bubble bubble--assistant">
      {/* Status: sending */}
      {status === 'sending' && (
        <div className="bubble__skeleton">
          <div className="skeleton" style={{ width: '60%', height: 14 }} />
          <div className="skeleton" style={{ width: '80%', height: 14 }} />
          <div className="skeleton" style={{ width: '45%', height: 14 }} />
        </div>
      )}

      {/* Status: insufficient evidence */}
      {status === 'insufficient_evidence' && error && (
        <div className="bubble__insufficient">
          <div className="bubble__insufficient-icon"><AlertTriangle size={16} /></div>
          <div>
            <p className="bubble__insufficient-title">Insufficient evidence</p>
            <p className="bubble__insufficient-body">{error.message}</p>
            {error.suggestion && (
              <p className="bubble__insufficient-hint">{error.suggestion}</p>
            )}
            <ConfidenceBadge confidence={error.confidence} />
          </div>
        </div>
      )}

      {/* Status: error */}
      {status === 'error' && (
        <div className="bubble__error">{message.content}</div>
      )}

      {/* Done — full response */}
      {(status === 'done' || status === 'streaming') && response && (
        <>
          {/* Confidence + latency bar */}
          <div className="bubble__meta">
            <ConfidenceBadge confidence={response.confidence} />
            <span className="bubble__latency">
              <Clock size={11} />
              {response.latency_ms}ms
            </span>
            {response.cached && (
              <span className="bubble__cached">
                <Zap size={11} />
                cached
              </span>
            )}
          </div>

          {/* Answer text */}
          <div className="bubble__answer">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {message.content}
            </ReactMarkdown>
          </div>

          {/* Citations */}
          {response.citations.length > 0 && (
            <div className="bubble__citations">
              <div className="bubble__citations-title">
                <BookOpen size={12} />
                Sources
              </div>
              {response.citations.map(c => (
                <CitationCard
                  key={c.index}
                  citation={c}
                  expanded={expandedCitation === c.index}
                  onToggle={() => setExpandedCitation(
                    expandedCitation === c.index ? null : c.index
                  )}
                />
              ))}
            </div>
          )}

          {/* Agent trace (collapsible) */}
          {response.agent_trace.length > 0 && (
            <div className="bubble__trace">
              <button
                className="bubble__trace-toggle"
                onClick={() => setShowTrace(v => !v)}
              >
                {showTrace ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                <span>Agent trace ({response.agent_trace.length} steps)</span>
              </button>
              {showTrace && (
                <div className="bubble__trace-steps animate-fade-in">
                  {response.agent_trace.map((step, i) => (
                    <div key={i} className="bubble__trace-step">
                      <span className="bubble__trace-agent">{step.agent}</span>
                      <span className="bubble__trace-action">{step.action}</span>
                      <span className="bubble__trace-ms">{step.duration_ms.toFixed(0)}ms</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}

function CitationCard({
  citation, expanded, onToggle
}: { citation: Citation; expanded: boolean; onToggle: () => void }) {
  return (
    <div className="citation">
      <button className="citation__header" onClick={onToggle}>
        <span className="citation__index">[{citation.index}]</span>
        <span className="citation__title">{citation.document_title}</span>
        <span className="citation__page">p. {citation.page}</span>
        <span className="citation__score">{(citation.relevance_score * 100).toFixed(0)}%</span>
        {expanded ? <ChevronUp size={11} /> : <ChevronDown size={11} />}
      </button>
      {expanded && (
        <div className="citation__body animate-fade-in">
          <p className="citation__section">{citation.section}</p>
          <p className="citation__excerpt">{citation.text_excerpt}</p>
        </div>
      )}
    </div>
  )
}

function ConfidenceBadge({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100)
  const cls = pct >= 80 ? 'high' : pct >= 60 ? 'mid' : 'low'
  return (
    <span className={`confidence confidence--${cls}`}>
      {pct}% confidence
    </span>
  )
}

function formatTime(d: Date) {
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}
