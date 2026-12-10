import { api } from '../../shared/api/client'

export type Reaction = 'like' | 'dislike' | null
export const preferencesKey = ['recommendations', 'preferences'] as const
export interface Preference {
  category_id: string; category: string; likes_count: number; dislikes_count: number
  selected: boolean; base_weight: number; adaptation: number; preference: number
  indicator_percent: number; influence: 'positive' | 'negative' | 'neutral'
}
export interface Ranking extends Preference {
  age_hours: number; freshness: number; score: number; freshness_points: number; preference_points: number
  display_score: number; display_freshness_points: number; display_preference_points: number
  diversity_promoted: boolean; explanations: string[]
}
export interface Preferences {
  categories: Preference[]; adaptation_epoch: number
  highlights: { category_id: string; category: string; icon: string; explanation: string }[]
  summary: string; equal_priority_note: string | null
}
export async function fetchPreferences(signal?: AbortSignal): Promise<Preferences> {
  return (await api.get<Preferences>('/recommendations/preferences', { signal })).data
}
