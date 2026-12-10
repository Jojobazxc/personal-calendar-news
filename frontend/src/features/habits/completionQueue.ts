import axios from 'axios'
import type { QueryClient } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { errorMessage } from '../profile/api'
import { habitKey, type Day } from './api'
import { calendarKey } from '../calendar/api'

interface Entry {
  id: string; day: string; desired: boolean; confirmed: boolean
  timer?: ReturnType<typeof setTimeout>; running: boolean
}

/** Session-owned intent queue. Each habit/date has its own debounce and serial writer. */
export class CompletionQueue {
  private entries = new Map<string, Entry>()
  private listeners = new Set<() => void>()
  private requests = new Set<Promise<unknown>>()
  private version = 0
  private paused = false
  private disposed = false
  private cooldown = 0
  private dirty = false
  errors = new Map<string, string>()
  constructor(private client: QueryClient) {}
  activate() { this.disposed = false }
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener) } }
  snapshot = () => this.version
  dismissErrors() { this.errors.clear(); this.emit() }
  private emit() { this.version++; this.listeners.forEach(listener => listener()) }
  state(id: string, day: string) { return this.entries.get(`${id}:${day}`)?.desired }
  get pending() { return this.entries.size > 0 || this.requests.size > 0 }
  set(id: string, day: string, desired: boolean, confirmed: boolean) {
    if (this.disposed || this.paused) return
    const key = `${id}:${day}`
    if (Date.now() < this.cooldown) {
      this.errors.set(key, `Лимит запросов. Повторите через ${Math.ceil((this.cooldown - Date.now()) / 1000)} с.`)
      this.emit(); return
    }
    this.errors.delete(key)
    const cached = this.client.getQueryData<Day>([...habitKey, 'day', day])?.habits.find(habit => habit.id === id)?.completed
    const entry = this.entries.get(key) ?? { id, day, desired, confirmed: cached ?? confirmed, running: false }
    entry.desired = desired
    this.entries.set(key, entry)
    clearTimeout(entry.timer)
    entry.timer = setTimeout(() => { entry.timer = undefined; void this.send(key, entry) }, 300)
    this.emit()
  }
  private async send(key: string, entry: Entry) {
    if (this.disposed || this.paused || entry.running || entry.timer) return
    if (Date.now() < this.cooldown) {
      this.entries.delete(key); this.errors.set(key, 'Достигнут лимит запросов. Повторите позже.')
      this.emit(); this.refresh(); return
    }
    if (entry.desired === entry.confirmed) { this.entries.delete(key); this.emit(); this.refresh(); return }
    entry.running = true
    const sent = entry.desired
    try {
      await this.track(api.put(`/habits/${entry.id}/completions/${entry.day}`, { completed: sent }))
      if (this.disposed) return
      entry.confirmed = sent
      // Only the concrete checkmark is updated here. Counts and percentages remain server-owned.
      this.client.setQueryData<Day>([...habitKey, 'day', entry.day], previous => previous ? {
        ...previous, habits: previous.habits.map(habit => habit.id === entry.id ? { ...habit, completed: sent } : habit),
      } : previous)
      this.dirty = true
    } catch (error) {
      if (this.disposed) return
      if (axios.isAxiosError(error) && error.response?.status === 429) {
        const seconds = Math.max(1, Number(error.response.headers['retry-after']) || 60)
        this.cooldown = Date.now() + seconds * 1000
        // Other pending pairs must also respect the server's cooldown. No automatic retries.
        for (const [otherKey, other] of this.entries) if (!other.running) {
          clearTimeout(other.timer); this.entries.delete(otherKey)
        }
        this.errors.set(key, `Лимит запросов. Несохранённые отметки сброшены. Повторите через ${seconds} с.`)
      } else this.errors.set(key, errorMessage(error))
      // A failed response may follow a committed write. Refetch instead of assuming rollback.
      clearTimeout(entry.timer)
      this.entries.delete(key)
      this.dirty = true
    } finally {
      entry.running = false
      if (!this.disposed && this.entries.get(key) === entry) {
        if (entry.desired === entry.confirmed) { clearTimeout(entry.timer); this.entries.delete(key) }
        else if (!entry.timer && !this.paused) void this.send(key, entry)
      }
      if (!this.disposed) { this.emit(); this.refresh() }
    }
  }
  async track<T>(promise: Promise<T>): Promise<T> {
    this.requests.add(promise)
    try { return await promise } finally { this.requests.delete(promise) }
  }
  invalidate() { this.dirty = true; this.refresh() }
  private refresh() {
    if (!this.disposed && !this.paused && !this.pending && this.dirty) {
      this.dirty = false
      void this.client.invalidateQueries({ queryKey: habitKey })
      void this.client.invalidateQueries({ queryKey: calendarKey })
    }
  }
  async pause() {
    this.paused = true
    for (const entry of this.entries.values()) { clearTimeout(entry.timer); entry.timer = undefined }
    await Promise.allSettled([...this.requests])
  }
  resume() {
    if (this.disposed) return
    this.paused = false
    for (const [key, entry] of this.entries) {
      entry.timer = setTimeout(() => { entry.timer = undefined; void this.send(key, entry) }, 300)
    }
    this.refresh()
  }
  dispose() {
    this.disposed = true
    for (const entry of this.entries.values()) clearTimeout(entry.timer)
    this.entries.clear(); this.listeners.clear()
  }
}
