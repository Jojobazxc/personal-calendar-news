import { QueryClient } from '@tanstack/react-query'
import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { CompletionQueue } from './completionQueue'
import type { Day } from './api'

let client: QueryClient
let queue: CompletionQueue
const day = '2026-12-09'
function deferred() {
  let resolve!: (value: unknown) => void
  let reject!: (error: unknown) => void
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
beforeEach(() => {
  vi.useFakeTimers()
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  queue = new CompletionQueue(client)
})
afterEach(() => { queue.dispose(); client.clear(); vi.restoreAllMocks(); vi.useRealTimers() })

it('debounces the last desired state independently for each habit/date', async () => {
  const put = vi.spyOn(api, 'put').mockResolvedValue({ data: {} })
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(100)
  queue.set('a', day, false, false)
  queue.set('b', day, true, false)
  queue.set('a', '2026-12-08', true, false)
  await vi.advanceTimersByTimeAsync(299)
  expect(put).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(1)
  expect(put).toHaveBeenCalledTimes(2)
  expect(put).toHaveBeenCalledWith('/habits/b/completions/2026-12-09', { completed: true })
  expect(put).toHaveBeenCalledWith('/habits/a/completions/2026-12-08', { completed: true })
  expect(queue.pending).toBe(false)
})

it('serializes in-flight changes and keeps newer intent visible across stale responses', async () => {
  const first = deferred(), second = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(first.promise as never).mockReturnValueOnce(second.promise as never)
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('a', day, false, false)
  await vi.advanceTimersByTimeAsync(300)
  expect(put).toHaveBeenCalledTimes(1)
  first.resolve({ data: { completed: 1, percent: 100 } })
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.state('a', day)).toBe(false)
  expect(put).toHaveBeenCalledTimes(2)
  expect(put.mock.calls[1][1]).toEqual({ completed: false })
  second.resolve({ data: {} })
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.pending).toBe(false)
})

it('waits for the debounce if an in-flight request finishes during new clicks', async () => {
  const first = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(first.promise as never).mockResolvedValue({ data: {} })
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('a', day, false, false)
  first.resolve({ data: {} })
  await vi.advanceTimersByTimeAsync(299)
  expect(put).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(1)
  expect(put).toHaveBeenCalledTimes(2)
})

it('updates only confirmed checkmarks and refetches aggregate data after the whole series', async () => {
  client.setQueryData(['habits', 'day', day], { completed: 0, percent: 0,
    habits: [{ id: 'a', completed: false }, { id: 'b', completed: false }] } as Day)
  const invalidate = vi.spyOn(client, 'invalidateQueries')
  const first = deferred(), second = deferred()
  vi.spyOn(api, 'put').mockReturnValueOnce(first.promise as never).mockReturnValueOnce(second.promise as never)
  queue.set('a', day, true, false); queue.set('b', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  first.resolve({ data: { percent: 50 } })
  await vi.advanceTimersByTimeAsync(0)
  const cached = client.getQueryData<Day>(['habits', 'day', day])!
  expect(cached.habits[0].completed).toBe(true)
  expect(cached.percent).toBe(0)
  expect(invalidate).not.toHaveBeenCalled()
  second.resolve({ data: {} })
  await vi.advanceTimersByTimeAsync(0)
  expect(invalidate).toHaveBeenCalledTimes(2)
})

it('reconciles unknown network results and does not replay intermediate intent', async () => {
  const request = deferred()
  vi.spyOn(api, 'put').mockReturnValue(request.promise as never)
  const invalidate = vi.spyOn(client, 'invalidateQueries')
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('a', day, false, false)
  request.reject(new AxiosError('network'))
  await vi.advanceTimersByTimeAsync(500)
  expect(queue.state('a', day)).toBeUndefined()
  expect(queue.errors.get(`a:${day}`)).toContain('Не удалось связаться')
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ['habits'] })
})

it('respects Retry-After with no automatic retry, including other queued pairs', async () => {
  const error = new AxiosError('limit', undefined, undefined, undefined,
    { status: 429, headers: { 'retry-after': '12' } } as unknown as AxiosResponse)
  const put = vi.spyOn(api, 'put').mockRejectedValue(error)
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(200)
  queue.set('b', day, true, false)
  await vi.advanceTimersByTimeAsync(100)
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(5000)
  expect(put).toHaveBeenCalledTimes(1)
  expect(queue.errors.get(`a:${day}`)).toContain('Лимит')
  expect(queue.pending).toBe(false)
})

it('pauses queued writes, waits for existing writes and resumes only after failed logout', async () => {
  const first = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(first.promise as never).mockResolvedValue({ data: {} })
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('b', day, true, false)
  let drained = false
  const pause = queue.pause().then(() => { drained = true })
  await vi.advanceTimersByTimeAsync(500)
  expect(drained).toBe(false)
  expect(put).toHaveBeenCalledTimes(1)
  first.resolve({ data: {} }); await pause
  expect(drained).toBe(true)
  queue.resume()
  await vi.advanceTimersByTimeAsync(300)
  expect(put).toHaveBeenCalledTimes(2)
})

it('disposes timers and prevents old-session responses from reaching a new cache', async () => {
  const first = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(first.promise as never)
  queue.set('a', day, true, false)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('b', day, true, false)
  queue.dispose(); client.clear()
  first.resolve({ data: {} })
  await vi.advanceTimersByTimeAsync(500)
  expect(put).toHaveBeenCalledTimes(1)
  expect(client.getQueryCache().getAll()).toHaveLength(0)
})
