import { api } from './client'

export async function getHealth(): Promise<{ status: 'ok' }> {
  const { data } = await api.get<{ status: 'ok' }>('/health')
  return data
}
