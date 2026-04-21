export const formatBytes = (b: number) => b < 1024 ? `${b} B` : b < 1048576 ? `${(b/1024).toFixed(0)} KB` : `${(b/1048576).toFixed(1)} MB`
export const formatDate = (iso: string) => new Date(iso).toLocaleDateString(undefined, { year:'numeric', month:'short', day:'numeric' })
export const truncate = (s: string, max: number) => s.length <= max ? s : s.slice(0, max) + '…'
