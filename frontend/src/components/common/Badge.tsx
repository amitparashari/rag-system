import React from 'react'
import type { DocumentStatus } from '@/types'
const S: Record<DocumentStatus, React.CSSProperties> = {
  indexed:    { background:'var(--color-background-success)', color:'var(--color-text-success)' },
  processing: { background:'var(--color-background-info)',    color:'var(--color-text-info)' },
  pending:    { background:'var(--color-background-secondary)',color:'var(--color-text-secondary)' },
  failed:     { background:'var(--color-background-danger)',  color:'var(--color-text-danger)' },
}
export default function Badge({ status }: { status: DocumentStatus }) {
  return <span style={{ ...S[status], padding:'2px 8px', borderRadius:10, fontSize:11 }}>{status}</span>
}
