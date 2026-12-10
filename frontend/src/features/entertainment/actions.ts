import axios from 'axios'
import type { QueryClient } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { errorMessage } from '../profile/api'
import { diceKey, entertainmentKey, type DiceState, type EntertainmentDay, type RollResponse, type TarotState } from './api'

export interface ActionState { pending: boolean; error: string; operationId?: string; uncertain: boolean }
const empty: ActionState = { pending: false, error: '', uncertain: false }

/** Holds only UI action state/operation IDs, never a copy of server results. Lives across page changes. */
export class EntertainmentActions {
  private states = new Map<string, ActionState>()
  private cooldowns = new Map<string, number>()
  private timers = new Set<ReturnType<typeof setTimeout>>()
  private requests = new Set<Promise<void>>()
  private listeners = new Set<() => void>()
  private paused = false
  private disposed = false
  private version = 0
  constructor(private client: QueryClient) {}
  activate() { this.disposed = false }
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener) } }
  snapshot = () => this.version
  notify = () => { if (!this.disposed) { this.version++; this.listeners.forEach(listener => listener()) } }
  state(key: string) { return this.states.get(key) ?? empty }
  confirmTarot(day: string) {
    const key = `tarot:${day}`, state = this.state(key)
    if (!state.pending && (state.uncertain || state.error)) this.update(key, { uncertain: false, error: '' })
  }
  confirmRoll(operationId: string) {
    const state = this.state('dice')
    if (!state.pending && state.operationId === operationId) this.update('dice', { operationId: undefined, uncertain: false, error: '' })
  }
  otherDateErrors(day: string) {
    return [...this.states].filter(([key, state]) => key.startsWith('tarot:') && key !== `tarot:${day}` && state.error)
      .map(([key, state]) => ({ day: key.slice(6), message: state.error }))
  }
  retryAt(key: string) { return this.cooldowns.get(key.split(':')[0]) ?? 0 }
  private update(key: string, patch: Partial<ActionState>) {
    if (this.disposed) return
    this.states.set(key, { ...this.state(key), ...patch }); this.notify()
  }
  private async start(key: string, action: () => Promise<void>, duration: number) {
    if (this.disposed || this.paused || this.state(key).pending || this.retryAt(key) > Date.now()) return
    this.update(key, { pending: true, error: '' })
    const started = Date.now()
    const task = (async () => {
      try { await action() }
      catch (error) {
        if (this.disposed) return
        if (axios.isAxiosError(error) && error.response?.status === 429) {
          const seconds = Math.max(1, Number(error.response.headers['retry-after']) || 60)
          const scope = key.split(':')[0]
          const deadline = Date.now() + seconds * 1000
          this.cooldowns.set(scope, deadline)
          const timer = setTimeout(() => {
            this.timers.delete(timer)
            if (this.cooldowns.get(scope) === deadline) { this.cooldowns.delete(scope); this.notify() }
          }, seconds * 1000)
          this.timers.add(timer)
          this.update(key, { error: `Лимит запросов. Повторите через ${seconds} с.` })
        } else this.update(key, { error: errorMessage(error) })
      } finally {
        const remaining = duration - (Date.now() - started)
        if (remaining > 0) await new Promise(resolve => setTimeout(resolve, remaining))
        this.update(key, { pending: false })
      }
    })()
    this.requests.add(task)
    try { await task } finally { this.requests.delete(task) }
  }
  private async saveTarot(day: string, tarot: TarotState) {
    const prefix = [...entertainmentKey, 'day', day]
    await this.client.cancelQueries({ queryKey: prefix })
    if (this.disposed) return
    for (const [key, previous] of this.client.getQueriesData<EntertainmentDay>({ queryKey: prefix })) {
      if (previous) this.client.setQueryData(key, { ...previous, tarot })
    }
  }
  draw(day: string, position: number, duration = 550) {
    const key = `tarot:${day}`
    return this.start(key, async () => {
      try {
        const response = await api.post<TarotState>(`/entertainment/tarot/${day}/draw`, { position })
        if (this.disposed) return
        await this.saveTarot(day, response.data)
        this.update(key, { uncertain: false })
      } catch (error) {
        if (this.disposed) return
        if (axios.isAxiosError(error) && (!error.response || error.response.status >= 500 || error.response.status === 409)) {
          this.update(key, { uncertain: !error.response || error.response.status >= 500 })
          try {
            const response = await api.get<EntertainmentDay>(`/entertainment/day/${day}`)
            if (this.disposed) return
            await this.saveTarot(day, response.data.tarot)
            this.update(key, { uncertain: false })
            if (response.data.tarot.card) return
          } catch { /* Keep the unknown result visible. Repeating selection is server-idempotent. */ }
        }
        throw error
      }
    }, duration)
  }
  roll(duration = 550) {
    return this.start('dice', async () => {
      const operationId = this.state('dice').operationId ?? crypto.randomUUID()
      this.update('dice', { operationId })
      try {
        const response = await api.post<RollResponse>('/entertainment/dice/roll', { operation_id: operationId })
        if (this.disposed) return
        await this.client.cancelQueries({ queryKey: diceKey })
        if (this.disposed) return
        this.client.setQueryData<DiceState>(diceKey, { roll: response.data.latest_roll })
        this.update('dice', { operationId: undefined, uncertain: false })
      } catch (error) {
        if (axios.isAxiosError(error) && (!error.response || error.response.status >= 500)) {
          this.update('dice', { uncertain: true })
        }
        // Retain operationId on every failure. Manual retry is the SAME roll, never a new one.
        throw error
      }
    }, duration)
  }
  async pause() { this.paused = true; await Promise.allSettled([...this.requests]) }
  resume() { this.paused = false }
  dispose() { this.disposed = true; this.listeners.clear(); this.timers.forEach(clearTimeout); this.timers.clear() }
}
