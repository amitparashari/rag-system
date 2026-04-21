import { useQuery } from '@tanstack/react-query'
import { documentsApi } from '@/api'
export function useTaskStatus(taskId: string | null) {
  return useQuery({
    queryKey: ['task', taskId],
    queryFn: () => documentsApi.taskStatus(taskId!),
    enabled: !!taskId,
    refetchInterval: (data: any) => data?.status === 'SUCCESS' || data?.status === 'FAILURE' ? false : 2000,
  })
}
