import React, { useEffect, useState } from 'react'
import { RefreshCw, Cpu, Database, Layers, Zap, Activity, Trash2 } from 'lucide-react'
import { systemApi } from '@/api'
import { useSystemStore } from '@/stores'
import type { SystemStatus } from '@/types'
import { formatDistanceToNow } from 'date-fns'
import './StatusPage.css'

export default function StatusPage() {
  const { status, setStatus } = useSystemStore()
  const [loading, setLoading] = useState(false)
  const [flushScope, setFlushScope] = useState<'queries' | 'embeddings' | 'all'>('queries')
  const [flushing, setFlushing] = useState(false)
  const [flushResult, setFlushResult] = useState<string | null>(null)

  const load = async () => {
    setLoading(true)
    try {
      const data = await systemApi.status()
      setStatus(data)
    } catch {
      // graceful degradation
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const handleFlush = async () => {
    setFlushing(true)
    setFlushResult(null)
    try {
      const res = await systemApi.flushCache(flushScope)
      setFlushResult(`Flushed ${res.flushed_keys.toLocaleString()} keys`)
    } catch {
      setFlushResult('Flush failed')
    } finally {
      setFlushing(false)
    }
  }

  return (
    <div className="status-page">
      <header className="status-header">
        <span className="status-header__title">System</span>
        <button className="status-refresh" onClick={load} disabled={loading}>
          <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
          <span>Refresh</span>
        </button>
      </header>

      <div className="status-content">
        {!status ? (
          <div className="status-skeleton">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 80, borderRadius: 8 }} />
            ))}
          </div>
        ) : (
          <>
            {/* Index stats */}
            <section className="status-section">
              <h2 className="status-section__title">
                <Database size={13} /> Index
              </h2>
              <div className="stat-grid">
                <StatCard
                  label="Documents"
                  value={status.index_stats.total_documents.toLocaleString()}
                  sub="indexed"
                />
                <StatCard
                  label="Chunks"
                  value={status.index_stats.total_chunks.toLocaleString()}
                  sub="vector entries"
                />
                <StatCard
                  label="Dimensions"
                  value={status.index_stats.vector_dimensions.toString()}
                  sub={status.index_stats.index_type}
                />
                <StatCard
                  label="Last optimized"
                  value={formatDistanceToNow(new Date(status.index_stats.last_optimized), { addSuffix: true })}
                  sub="HNSW index"
                />
              </div>
            </section>

            {/* Agents */}
            <section className="status-section">
              <h2 className="status-section__title">
                <Cpu size={13} /> Agents
              </h2>
              <div className="agents-grid">
                {Object.entries(status.agents).map(([name, info]) => (
                  <AgentCard key={name} name={name} health={info} />
                ))}
              </div>
            </section>

            {/* Queue */}
            <section className="status-section">
              <h2 className="status-section__title">
                <Layers size={13} /> Ingestion queue
              </h2>
              <div className="stat-grid">
                <StatCard
                  label="Pending"
                  value={status.queue.ingestion_pending.toString()}
                  sub="waiting"
                  accent="amber"
                />
                <StatCard
                  label="Processing"
                  value={status.queue.ingestion_processing.toString()}
                  sub="active workers"
                  accent="teal"
                />
                <StatCard
                  label="Failed"
                  value={status.queue.ingestion_failed.toString()}
                  sub="needs retry"
                  accent={status.queue.ingestion_failed > 0 ? 'red' : undefined}
                />
              </div>
            </section>

            {/* Cache */}
            <section className="status-section">
              <h2 className="status-section__title">
                <Zap size={13} /> Cache management
              </h2>
              <div className="cache-panel">
                <div className="cache-panel__controls">
                  <div className="cache-scope-group">
                    {(['queries', 'embeddings', 'all'] as const).map(s => (
                      <button
                        key={s}
                        className={`cache-scope-btn ${flushScope === s ? 'cache-scope-btn--active' : ''}`}
                        onClick={() => setFlushScope(s)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                  <button
                    className="cache-flush-btn"
                    onClick={handleFlush}
                    disabled={flushing}
                  >
                    {flushing
                      ? <><RefreshCw size={13} className="animate-spin" /> Flushing…</>
                      : <><Trash2 size={13} /> Flush {flushScope} cache</>
                    }
                  </button>
                </div>
                {flushResult && (
                  <p className="cache-panel__result animate-fade-in">{flushResult}</p>
                )}
                <p className="cache-panel__hint">
                  Query cache TTL: 1 hour · Embedding cache TTL: 24 hours
                </p>
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  )
}

function StatCard({
  label, value, sub, accent
}: {
  label: string; value: string; sub?: string; accent?: 'amber' | 'teal' | 'red'
}) {
  return (
    <div className={`stat-card ${accent ? `stat-card--${accent}` : ''}`}>
      <span className="stat-card__label">{label}</span>
      <span className="stat-card__value">{value}</span>
      {sub && <span className="stat-card__sub">{sub}</span>}
    </div>
  )
}

function AgentCard({ name, health }: { name: string; health: { status: string; active_tasks: number } }) {
  const isHealthy = health.status === 'healthy'
  return (
    <div className={`agent-card ${isHealthy ? '' : 'agent-card--degraded'}`}>
      <div className="agent-card__header">
        <span className={`agent-card__dot ${isHealthy ? 'agent-card__dot--ok' : 'agent-card__dot--warn'}`} />
        <span className="agent-card__name">{name}</span>
        <span className={`agent-card__status ${isHealthy ? '' : 'agent-card__status--warn'}`}>
          {health.status}
        </span>
      </div>
      <div className="agent-card__tasks">
        <Activity size={10} />
        {health.active_tasks} active
      </div>
    </div>
  )
}
