import { useQuery } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { weekLabels } from '../../shared/lib/dates'
import type { Summary } from '../calendar/api'

export interface Schedule { effective_from: string; weekdays: number[] }
export interface HabitInput { title: string; description: string | null; weekdays: number[] }
export interface Habit extends Omit<HabitInput, 'weekdays'> {
  id: string; starts_on: string; archived_on: string | null
  schedule: Schedule; pending_schedule: Schedule | null
}
export interface DayHabit extends HabitInput { id: string; completed: boolean; can_complete: boolean; archived: boolean }
export interface Day extends Summary { today: string; has_habits: boolean; habits: DayHabit[] }
export const habitKey = ['habits'] as const
export const useDay = (day: string) => useQuery({ queryKey: [...habitKey, 'day', day],
  queryFn: async ({ signal }) => (await api.get<Day>(`/habits/day/${day}`, { signal })).data,
})
export const useHabits = () => useQuery({ queryKey: [...habitKey, 'active'],
  queryFn: async ({ signal }) => (await api.get<Habit[]>('/habits', { signal })).data,
})
export const scheduleLabel = (days: number[]) => days.length === 7 ? 'Каждый день' : days.map(day => weekLabels[day - 1]).join(', ')
