import { useQuery } from '@tanstack/react-query'
import { systemApi } from '@/api'
export function useSystemStatus() {
  return useQuery({ queryKey: ['system-status'], queryFn: () => systemApi.status(), refetchInterval: 30_000, retry: false })
}
