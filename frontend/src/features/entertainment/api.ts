import { useQuery } from '@tanstack/react-query'
import { api } from '../../shared/api/client'

export interface Card { id: number; number: number; name: string; interpretation: string; image_url: string }
export interface TarotState {
  status: 'available' | 'drawn' | 'past' | 'future'; can_draw: boolean; message: string
  card: Card | null; selected_position: number | null
}
export interface EntertainmentDay {
  date: string; today: string; affirmation: { id: string; text: string }
  horoscope: { id: string; text: string; sign: string; sign_id: string; symbol: string }
  tarot: TarotState
}
export interface Roll { operation_id: string; result: number; created_at: string }
export interface DiceState { roll: Roll | null }
export interface RollResponse { roll: Roll; latest_roll: Roll }
export const entertainmentKey = ['entertainment'] as const
export const dayKey = (day: string, birth: string) => [...entertainmentKey, 'day', day, birth] as const
export const diceKey = [...entertainmentKey, 'dice'] as const
export const useEntertainmentDay = (day: string, birth: string) => useQuery({
  queryKey: dayKey(day, birth),
  queryFn: async ({ signal }) => (await api.get<EntertainmentDay>(`/entertainment/day/${day}`, { signal })).data,
  staleTime: 0,
})
export const useDice = () => useQuery({ queryKey: diceKey,
  queryFn: async ({ signal }) => (await api.get<DiceState>('/entertainment/dice', { signal })).data,
})
