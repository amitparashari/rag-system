import { useQuery } from '@tanstack/react-query'
import { documentsApi } from '@/api'
export function useDocuments(params?: Record<string, unknown>) {
  return useQuery({ queryKey: ['documents', params], queryFn: () => documentsApi.list(params), staleTime: 30_000 })
}
