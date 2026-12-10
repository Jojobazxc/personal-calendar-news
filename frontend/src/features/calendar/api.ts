import { useQuery } from '@tanstack/react-query'
import { api } from '../../shared/api/client'

export interface Summary {
  date: string; total: number; completed: number; percent: number | null
  state: 'empty' | 'none_completed' | 'partial' | 'complete' | 'future'; is_future: boolean
}
export interface Month { today: string; timezone: string; days: Summary[] }
export const calendarKey = ['calendar'] as const
export const useToday = (enabled = true) => useQuery({ queryKey: [...calendarKey, 'today'], enabled,
  queryFn: async ({ signal }) => (await api.get<{ today: string; timezone: string }>('/calendar/today', { signal })).data,
  staleTime: 0, refetchInterval: 60_000,
})
export const useMonth = (year: number, month: number) => useQuery({
  queryKey: [...calendarKey, 'month', year, month],
  queryFn: async ({ signal }) => (await api.get<Month>('/calendar/month', { signal, params: { year, month } })).data,
})
