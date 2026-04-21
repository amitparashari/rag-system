import React, { useEffect } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Sidebar from '@/components/layout/Sidebar'
import ChatPage from '@/pages/ChatPage'
import DocumentsPage from '@/pages/DocumentsPage'
import UploadPage from '@/pages/UploadPage'
import StatusPage from '@/pages/StatusPage'
import { systemApi } from '@/api'
import { useSystemStore } from '@/stores'
import './App.css'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1 },
  },
})

function AppShell() {
  const setStatus = useSystemStore(s => s.setStatus)

  // Poll system status every 30s
  useEffect(() => {
    const poll = async () => {
      try {
        const data = await systemApi.status()
        setStatus(data)
      } catch { /* backend may not be running in dev */ }
    }
    poll()
    const id = setInterval(poll, 30_000)
    return () => clearInterval(id)
  }, [setStatus])

  return (
    <div className="app-shell">
      <Sidebar />
      <main className="app-main">
        <Routes>
          <Route path="/"          element={<ChatPage />} />
          <Route path="/documents" element={<DocumentsPage />} />
          <Route path="/upload"    element={<UploadPage />} />
          <Route path="/status"    element={<StatusPage />} />
          <Route path="*"          element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  )
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AppShell />
      </BrowserRouter>
    </QueryClientProvider>
  )
}
