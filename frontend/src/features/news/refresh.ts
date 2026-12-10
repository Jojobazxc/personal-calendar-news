import { isAxiosError } from 'axios'
import { api } from '../../shared/api/client'
import type { NewsState } from './api'

export const RSS_WAIT_MS = 30_000

function pause(ms: number, signal: AbortSignal) {
  return new Promise<void>((resolve, reject) => {
    if (signal.aborted) { reject(new DOMException('Aborted', 'AbortError')); return }
    const abort = () => { clearTimeout(timer); reject(new DOMException('Aborted', 'AbortError')) }
    const timer = setTimeout(() => { signal.removeEventListener('abort', abort); resolve() }, ms)
    signal.addEventListener('abort', abort, { once: true })
  })
}

/** UI orchestration only: availability and source state are decided by the backend. */
export async function refreshSources(signal: AbortSignal, blockedUntil: number): Promise<number> {
  let state = (await api.get<NewsState>('/news/status', { signal })).data
  if (!state.updating && state.can_refresh && Date.now() >= blockedUntil) {
    try {
      const response = await api.post<{ updating: boolean }>('/news/refresh', undefined, { signal })
      state = { ...state, updating: response.data.updating }
    } catch (error) {
      if (!isAxiosError(error) || error.response?.status !== 429) throw error
      // The source budget never imposes a cooldown on cached recommendations.
      return Date.now() + Math.max(1, Number(error.response.headers['retry-after']) || 60) * 1000
    }
  }
  const deadline = Date.now() + RSS_WAIT_MS
  while (state.updating && Date.now() < deadline) {
    state = (await api.get<NewsState>('/news/status', { signal, timeout: Math.min(10_000, Math.max(1, deadline - Date.now())) })).data
    if (state.updating && Date.now() < deadline) await pause(Math.min(1000, deadline - Date.now()), signal)
  }
  return blockedUntil
}
