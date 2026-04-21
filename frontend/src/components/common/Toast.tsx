import React, { useEffect } from 'react'
interface Props { message: string; type?: 'success'|'error'; onDismiss: () => void }
export default function Toast({ message, type='success', onDismiss }: Props) {
  useEffect(() => { const t = setTimeout(onDismiss, 3000); return () => clearTimeout(t) }, [onDismiss])
  return (
    <div style={{ background: type==='success'?'var(--color-background-success)':'var(--color-background-danger)', color: type==='success'?'var(--color-text-success)':'var(--color-text-danger)', padding:'10px 16px', borderRadius:8, fontSize:13 }}>
      {message}
    </div>
  )
}
