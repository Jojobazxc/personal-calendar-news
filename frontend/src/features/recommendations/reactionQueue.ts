import axios from 'axios'
import type { InfiniteData, QueryClient } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { errorMessage } from '../profile/api'
import { fetchNews, newsKey, type NewsPage, type SelectionStatus } from '../news/api'
import { fetchPreferences, preferencesKey, type Reaction } from './api'
import { refreshSources } from '../news/refresh'

interface Entry {
  id: string; desired: Reaction; confirmed: Reaction; sent?: Reaction
  running: boolean; unknown: boolean; timer?: ReturnType<typeof setTimeout>
}
interface Result { reaction: Reaction; adaptation_epoch: number }

/** Same intent/serial-writer pattern as habits, owned by the whole journal session. */
export class ReactionQueue {
  private entries = new Map<string, Entry>()
  private listeners = new Set<() => void>()
  private requests = new Set<Promise<unknown>>()
  private controllers = new Set<AbortController>()
  private version = 0
  private disposed = false
  private paused = false
  private dirty = false
  private cooldown = 0
  private resetEpoch: number | undefined
  private resetTask: Promise<boolean> | undefined
  private feedController?: AbortController
  private feedGeneration = 0
  private refreshRequested = false
  private statusController?: AbortController
  private intentVersion = 0
  private withSources = false
  private sourceBlockedUntil = 0
  private reconciling = false
  updateAvailable = false
  refreshRequired = false
  private replacementListeners = new Set<() => (() => void)>()
  refreshing = false
  feedError = ''
  statusError = ''
  epoch = 0
  resetting = false
  resetUncertain = false
  resetError = ''
  errors = new Map<string, string>()
  constructor(private client: QueryClient) {}
  activate() { this.disposed = false }
  subscribe = (listener: () => void) => { this.listeners.add(listener); return () => { this.listeners.delete(listener) } }
  snapshot = () => this.version
  private emit() { this.version++; this.listeners.forEach(listener => listener()) }
  get pending() { return this.entries.size > 0 || this.requests.size > 0 }
  get blocked() { return this.paused || this.resetting || this.resetUncertain || this.refreshing || this.refreshRequested || Date.now() < this.cooldown }
  get settling() { return this.refreshing || this.refreshRequested }
  onReplacement(listener: () => (() => void)) { this.replacementListeners.add(listener); return () => { this.replacementListeners.delete(listener) } }
  state(id: string) { return this.entries.get(id)?.desired }
  observeEpoch(epoch: number) {
    if (this.disposed || epoch <= this.epoch) return
    this.epoch = epoch
    for (const entry of this.entries.values()) clearTimeout(entry.timer)
    this.entries.clear()
    this.dirty = true
    this.updateAvailable = true
    this.emit(); this.refresh()
  }
  set(id: string, desired: Reaction, confirmed: Reaction) {
    if (this.disposed || this.blocked) return
    this.intentVersion++
    this.errors.delete(id)
    const entry = this.entries.get(id) ?? { id, desired, confirmed, running: false, unknown: false }
    entry.desired = desired
    this.entries.set(id, entry)
    clearTimeout(entry.timer)
    entry.timer = setTimeout(() => { entry.timer = undefined; this.start(entry) }, 300)
    this.emit()
  }
  private start(entry: Entry) {
    if (this.disposed || this.paused || entry.running || entry.timer || entry.unknown) return
    if (Date.now() < this.cooldown) { this.entries.delete(entry.id); this.emit(); this.refresh(); return }
    if (entry.desired === entry.confirmed) { this.entries.delete(entry.id); this.emit(); this.refresh(); return }
    const task = this.send(entry)
    this.requests.add(task)
    void task.finally(() => { this.requests.delete(task); if (!this.disposed) { this.emit(); this.refresh() } })
  }
  private async read(entry: Entry) {
    const controller = new AbortController()
    this.controllers.add(controller)
    try {
      const { data } = await api.get<Result>(`/recommendations/reactions/${entry.id}`, { signal: controller.signal })
      if (!this.disposed && data.adaptation_epoch === this.epoch) {
        if (entry.confirmed !== data.reaction) this.updateAvailable = true
        entry.confirmed = data.reaction
        entry.unknown = false
        this.writeReaction(entry.id, data.reaction)
      } else if (!this.disposed) this.observeEpoch(data.adaptation_epoch)
    } catch (error) {
      if (axios.isAxiosError(error) && error.response?.status === 410 && !this.disposed) {
        this.entries.delete(entry.id); entry.unknown = false; this.dirty = true
        this.errors.set(entry.id, errorMessage(error))
      } else throw error
    } finally { this.controllers.delete(controller) }
  }
  private writeReaction(id: string, reaction: Reaction) {
    this.intentVersion++
    this.client.setQueryData<InfiniteData<NewsPage>>(newsKey, old => old ? { ...old, pages: old.pages.map(page => ({ ...page,
      items: page.items.map(item => item.id === id ? { ...item, reaction } : item) })) } : old)
  }
  private async send(entry: Entry) {
    entry.running = true
    const sent = entry.desired, epoch = this.epoch
    entry.sent = sent
    try {
      const { data } = await api.put<Result>(`/recommendations/reactions/${entry.id}`, { reaction: sent }, { headers: { 'X-Adaptation-Epoch': epoch } })
      if (this.disposed || epoch !== this.epoch) return
      if (data.adaptation_epoch !== epoch) { this.observeEpoch(data.adaptation_epoch); return }
      entry.confirmed = data.reaction
      // Optimistic state changes only the concrete reaction, never scores or category weights.
      this.writeReaction(entry.id, data.reaction)
      this.dirty = true
      this.updateAvailable = true
    } catch (error) {
      if (this.disposed || epoch !== this.epoch) return
      const status = axios.isAxiosError(error) ? error.response?.status : undefined
      this.errors.set(entry.id, errorMessage(error))
      this.dirty = true
      if (status === 429) {
        this.cooldown = Date.now() + Math.max(1, Number((error as import('axios').AxiosError).response?.headers['retry-after']) || 60) * 1000
        for (const [id, other] of this.entries) if (!other.running) { clearTimeout(other.timer); this.entries.delete(id) }
        entry.desired = entry.confirmed
      } else if (status === 410 || status === 409) {
        this.entries.delete(entry.id)
      } else {
        entry.unknown = true
        try {
          await this.read(entry)
          if (!entry.unknown && entry.desired === sent) entry.desired = entry.confirmed
        } catch { /* Preserve the intent and uncertainty until an explicit reconciliation. */ }
      }
    } finally {
      entry.running = false
      if (!this.disposed && this.entries.get(entry.id) === entry) {
        if (!entry.unknown && entry.desired === entry.confirmed) {
          clearTimeout(entry.timer); this.entries.delete(entry.id)
        } else if (!entry.unknown && !entry.timer && !this.paused) this.start(entry)
      }
    }
  }
  async reconcile() {
    if (Date.now() < this.cooldown) return
    for (const id of this.errors.keys()) if (!this.entries.has(id)) this.errors.delete(id)
    for (const entry of [...this.entries.values()]) if (entry.unknown && !entry.running) {
      try { await this.read(entry); this.start(entry) } catch { /* Keep the visible recovery action. */ }
    }
    if (!this.disposed) { this.dirty = true; this.emit(); this.refresh() }
  }
  async pause(discard = false) {
    this.paused = true
    this.cancelFeed()
    for (const [id, entry] of this.entries) {
      clearTimeout(entry.timer); entry.timer = undefined
      if (discard) {
        if (!entry.running) this.entries.delete(id)
        else entry.desired = entry.sent ?? null
      }
    }
    await Promise.allSettled([...this.requests, ...(!discard && this.resetTask ? [this.resetTask] : [])])
  }
  resume() {
    if (this.disposed || this.resetUncertain) return
    this.paused = false
    for (const entry of this.entries.values()) {
      entry.timer = setTimeout(() => { entry.timer = undefined; this.start(entry) }, 300)
    }
    this.emit(); this.refresh()
  }
  reset(): Promise<boolean> {
    if (this.resetTask) return Promise.resolve(false)
    const task = this.performReset()
    this.resetTask = task
    void task.finally(() => { this.resetTask = undefined })
    return task
  }
  private async performReset() {
    if (this.disposed || this.resetting || Date.now() < this.cooldown) return false
    this.resetting = true; this.resetError = ''; this.emit()
    await this.pause(true)
    if (this.disposed) return false
    this.resetEpoch ??= this.epoch
    try {
      const { data } = await api.post<{ adaptation_epoch: number }>('/recommendations/reset', undefined, { headers: { 'X-Adaptation-Epoch': this.resetEpoch } })
      if (this.disposed) return false
      this.finishReset(data.adaptation_epoch)
      return true
    } catch (error) {
      if (this.disposed) return false
      this.resetError = errorMessage(error)
      const status = axios.isAxiosError(error) ? error.response?.status : undefined
      if (status === 429) {
        this.cooldown = Date.now() + Math.max(1, Number((error as import('axios').AxiosError).response?.headers['retry-after']) || 60) * 1000
        this.resetEpoch = undefined; this.resetUncertain = false; this.paused = false
      } else {
        this.resetUncertain = true
        try {
          const current = await fetchPreferences()
          if (!this.disposed && current.adaptation_epoch > this.resetEpoch!) {
            this.finishReset(current.adaptation_epoch)
            return true
          }
        } catch { /* Block new reactions until reset is confirmed or explicitly retried. */ }
      }
      return false
    } finally { this.resetting = false; if (!this.disposed) this.emit() }
  }
  private finishReset(epoch: number) {
    this.epoch = epoch; this.entries.clear(); this.errors.clear()
    this.resetEpoch = undefined; this.resetUncertain = false; this.resetError = ''; this.paused = false
    this.dirty = true; this.emit(); this.invalidate()
  }
  invalidate(withSources = false) {
    if (this.disposed || this.paused) return
    this.cancelFeed(); this.withSources = withSources; this.refreshRequested = true
    for (const entry of this.entries.values()) {
      clearTimeout(entry.timer); entry.timer = undefined; this.start(entry)
    }
    this.refresh(); this.emit()
  }
  refreshFeed() {
    if (this.disposed || this.paused || this.resetting || this.settling) return
    this.invalidate(true)
  }
  async poll() {
    if (this.disposed || this.paused || this.refreshing || this.statusController) return
    const old = this.client.getQueryData<InfiniteData<NewsPage>>(newsKey)
    const last = old?.pages.at(-1), snapshot = old?.pages[0]?.snapshot_id
    if (!snapshot || !last) return
    const through = last.through ?? old.pages.reduce((n,p)=>n+p.items.length,0)
    const version = this.intentVersion, epoch = this.epoch
    const controller = new AbortController(); this.statusController = controller
    const started = Date.now()
    try {
      const {data} = await api.get<SelectionStatus>('/recommendations/status', {params:{snapshot_id:snapshot,through},signal:controller.signal})
      if (data.snapshot_id !== snapshot || !Array.isArray(data.allowed_ids) || !data.state) throw new Error('Не удалось подтвердить состояние подборки.')
      const received = Date.now()
      if (this.disposed || controller.signal.aborted || epoch !== this.epoch) return
      const current = this.client.getQueryData<InfiniteData<NewsPage>>(newsKey)
      if (current?.pages[0]?.snapshot_id !== snapshot || current.pages.at(-1)?.through !== last.through) return
      this.refreshRequired = data.refresh_required
      this.updateAvailable ||= data.update_available || data.refresh_required
      this.statusError = ''
      const allowed = new Set(data.allowed_ids)
      this.client.setQueryData<InfiniteData<NewsPage>>(newsKey, value => value ? {...value,pages:value.pages.map(page=>({...page,
        state:data.state, adaptation_epoch:data.adaptation_epoch, received_at:received,
        valid_for_ms:Math.max(0,data.valid_for_ms-(received-started)),allowed_ids:data.allowed_ids,
        items:page.items.filter(item=>allowed.has(item.id)).map(item=>version===this.intentVersion ? {...item,reaction:data.reactions[item.id] ?? null}:item),
      }))}:value)
      this.observeEpoch(data.adaptation_epoch)
    } catch(error) {
      if (!controller.signal.aborted && !this.disposed) this.statusError = errorMessage(error)
    } finally { if(this.statusController===controller)this.statusController=undefined; if(!this.disposed)this.emit() }
  }
  private cancelFeed() {
    this.withSources = false
    this.feedGeneration++
    this.feedController?.abort(); this.feedController = undefined
    this.statusController?.abort(); this.statusController = undefined
    this.refreshRequested = false
    this.refreshing = false
  }
  private refresh() {
    if (this.disposed || this.paused || this.refreshing) return
    if (this.refreshRequested && [...this.entries.values()].some(e=>e.unknown)) {
      if (this.reconciling) return
      this.reconciling = true
      void this.reconcile().finally(() => {
        this.reconciling = false
        if (this.disposed || this.paused) return
        if ([...this.entries.values()].some(e=>e.unknown)) {
          this.refreshRequested=false; this.withSources=false
          this.feedError='Не удалось подтвердить сохранение реакций. Проверьте соединение и повторите обновление.'
        }
        this.emit(); this.refresh()
      })
      return
    }
    if (this.pending) return
    if (this.dirty) { this.dirty=false; void this.client.invalidateQueries({queryKey:preferencesKey}) }
    if (this.refreshRequested) { this.refreshRequested=false; void this.replaceFeed() }
  }
  private async replaceFeed() {
    if (this.disposed || this.paused || this.pending) return
    this.dirty = false; this.refreshing = true; this.feedError = ''; this.emit()
    const generation = ++this.feedGeneration
    const controller = new AbortController()
    this.feedController = controller
    try {
      await this.client.cancelQueries({ queryKey: newsKey, exact: true })
      if (controller.signal.aborted || this.disposed) return
      const sources = this.withSources
      this.withSources = false
      if (sources) this.sourceBlockedUntil = await refreshSources(controller.signal, this.sourceBlockedUntil)
      if (controller.signal.aborted || this.disposed || generation !== this.feedGeneration) return
      const old = this.client.getQueryData<InfiniteData<NewsPage>>(newsKey)
      // Retain the loaded length, but publish only complete pages from ONE new snapshot.
      const wanted = Math.max(12, old?.pages.reduce((n, page) => n + page.items.length, 0) ?? 12)
      const pages: NewsPage[] = [], pageParams: (string | null)[] = []
      let cursor: string | null = null, count = 0
      do {
        const page = await fetchNews(cursor, controller.signal, Math.min(50, wanted - count))
        if (pages.length && page.snapshot_id !== pages[0]?.snapshot_id) throw new Error('Подборка изменилась. Обновите новости.')
        pages.push(page); pageParams.push(cursor); count += page.items.length; cursor = page.next_cursor
      } while (cursor && count < wanted)
      if (this.disposed || generation !== this.feedGeneration || controller.signal.aborted) return
      const restore = [...this.replacementListeners].map(listener => listener())
      this.client.setQueryData<InfiniteData<NewsPage>>(newsKey, { pages, pageParams })
      this.updateAvailable = false; this.refreshRequired = false
      restore.forEach(callback => callback())
      void this.client.invalidateQueries({ queryKey: preferencesKey })
    } catch (error) {
      if (!controller.signal.aborted && !this.disposed && generation === this.feedGeneration) this.feedError = errorMessage(error)
    } finally {
      if (!this.disposed && generation === this.feedGeneration) { this.refreshing = false; this.feedController = undefined; this.emit(); this.refresh() }
    }
  }
  dispose() {
    this.disposed = true
    this.cancelFeed()
    for (const entry of this.entries.values()) clearTimeout(entry.timer)
    for (const controller of this.controllers) controller.abort()
    this.entries.clear(); this.listeners.clear()
  }
}
