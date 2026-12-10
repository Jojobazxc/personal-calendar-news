import { api } from '../../shared/api/client'
import type { Ranking, Reaction } from '../recommendations/api'

export interface NewsState {
  status: 'loading' | 'available' | 'partial' | 'unavailable' | 'empty'
  updating: boolean
  total: number
  source_count: number
  failed_sources: number
  last_success_at: string | null
  can_refresh: boolean
  retry_after: number
  poll_after_seconds?: number
}

export interface NewsPage {
  through?: number
  allowed_ids?: string[]
  refresh_required?: boolean
  snapshot_id?: string
  valid_for_ms?: number
  computed_at?: string
  adaptation_epoch?: number
  received_at?: number
  items: { id: string; title: string; url: string; source: string; category: string; category_id: string; published_at: string; reaction?: Reaction; ranking?: Ranking }[]
  next_cursor: string | null
  state: NewsState
}

export interface SelectionStatus {
  snapshot_id: string; state: NewsState; allowed_ids: string[]; reactions: Record<string, Reaction>
  valid_for_ms: number; adaptation_epoch: number; refresh_required: boolean
  cursor_expired: boolean; update_available: boolean
}

export const newsKey = ['recommendations', 'feed'] as const
export async function fetchNews(cursor: string | null, signal: AbortSignal, limit = 12): Promise<NewsPage> {
  const started = Date.now()
  const { data } = await api.get<NewsPage>('/recommendations/feed', { params: { limit, ...(cursor ? { cursor } : {}) }, signal })
  const received = Date.now()
  return { ...data, ...(data.valid_for_ms === undefined ? {} : { valid_for_ms: Math.max(0, data.valid_for_ms - (received - started)) }), received_at: received }
}
