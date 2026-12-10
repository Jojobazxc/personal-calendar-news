import axios from 'axios'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../shared/api/client'

export interface ProfileInput { name: string | null; birth_date: string; interests: string[] }
export interface Profile extends ProfileInput {
  age: number; zodiac: string; created_at: string; updated_at: string
}
export interface Category { id: string; label: string }
export const profileKey = ['profile'] as const
export const isMissingProfile = (error: unknown) => axios.isAxiosError(error) && error.response?.status === 401
export const useProfile = () => useQuery({
  queryKey: profileKey,
  queryFn: async ({ signal }) => (await api.get<Profile>('/profile', { signal })).data,
  retry: (count, error) => !isMissingProfile(error) && count < 1,
  staleTime: 0,
})
export const useCategories = () => useQuery({
  queryKey: ['interest-categories'],
  queryFn: async ({ signal }) => (await api.get<Category[]>('/interest-categories', { signal })).data,
  staleTime: Infinity,
})

export function errorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    if (!error.response) return 'Не удалось связаться с сервером. Проверьте соединение и попробуйте ещё раз.'
    if (error.response.status === 429) return `Слишком много запросов. Повторите через ${error.response.headers?.['retry-after'] || 60} с.`
    if (error.response.status === 401) return 'Сессия закончилась. Обновите страницу, чтобы настроить профиль.'
    if (error.response.status >= 500) return 'Сервер временно недоступен. Попробуйте ещё раз чуть позже.'
    return error.response.data?.error?.message || 'Не удалось сохранить изменения.'
  }
  return 'Не удалось выполнить запрос. Попробуйте ещё раз.'
}
