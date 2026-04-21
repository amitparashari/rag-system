import React, { useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import {
  MessageSquare, FileText, Upload, Activity,
  ChevronLeft, ChevronRight, Layers
} from 'lucide-react'
import { useSystemStore } from '@/stores'
import './Sidebar.css'

const NAV = [
  { to: '/',          icon: MessageSquare, label: 'Chat' },
  { to: '/documents', icon: FileText,      label: 'Documents' },
  { to: '/upload',    icon: Upload,         label: 'Upload' },
  { to: '/status',    icon: Activity,       label: 'System' },
]

export default function Sidebar() {
  const [collapsed, setCollapsed] = useState(false)
  const status = useSystemStore(s => s.status)
  const location = useLocation()

  const queueCount = status?.queue.ingestion_pending ?? 0

  return (
    <aside className={`sidebar ${collapsed ? 'sidebar--collapsed' : ''}`}>
      {/* Logo */}
      <div className="sidebar__logo">
        <div className="sidebar__logo-icon">
          <Layers size={18} />
        </div>
        {!collapsed && (
          <div className="sidebar__logo-text">
            <span className="sidebar__logo-name">RAG</span>
            <span className="sidebar__logo-sub">system</span>
          </div>
        )}
      </div>

      {/* Nav */}
      <nav className="sidebar__nav">
        {NAV.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) =>
              `sidebar__link ${isActive ? 'sidebar__link--active' : ''}`
            }
          >
            <Icon size={16} className="sidebar__link-icon" />
            {!collapsed && <span className="sidebar__link-label">{label}</span>}
            {!collapsed && label === 'Upload' && queueCount > 0 && (
              <span className="sidebar__badge">{queueCount}</span>
            )}
          </NavLink>
        ))}
      </nav>

      {/* System health dot */}
      {!collapsed && status && (
        <div className="sidebar__health">
          <span
            className={`sidebar__health-dot ${
              Object.values(status.agents).every(a => a.status === 'healthy')
                ? 'sidebar__health-dot--ok'
                : 'sidebar__health-dot--warn'
            }`}
          />
          <span className="sidebar__health-label">
            {status.index_stats.total_documents.toLocaleString()} docs indexed
          </span>
        </div>
      )}

      {/* Collapse toggle */}
      <button
        className="sidebar__collapse"
        onClick={() => setCollapsed(c => !c)}
        title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
      >
        {collapsed ? <ChevronRight size={14} /> : <ChevronLeft size={14} />}
      </button>
    </aside>
  )
}
