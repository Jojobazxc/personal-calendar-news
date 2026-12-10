import { QueryClient } from '@tanstack/react-query'
import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { drawnFixture, entertainmentFixture } from '../../test/entertainment'
import { EntertainmentActions } from './actions'
import { dayKey, diceKey, type EntertainmentDay } from './api'

const date = '2026-12-09', birth = '2000-02-29'
const result = { operation_id: '00000000-0000-4000-8000-000000000001', result: 4, created_at: '2026-12-09T10:00:00Z' }
let client: QueryClient, actions: EntertainmentActions
function deferred() {
  let resolve!: (value: unknown) => void
  let reject!: (error: unknown) => void
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
beforeEach(() => {
  vi.useFakeTimers()
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  client.setQueryData(dayKey(date, birth), entertainmentFixture())
  actions = new EntertainmentActions(client)
})
afterEach(() => { actions.dispose(); client.clear(); vi.restoreAllMocks(); vi.useRealTimers() })

it('blocks repeated dice clicks during the request AND remaining animation', async () => {
  const response = deferred()
  const post = vi.spyOn(api, 'post').mockReturnValue(response.promise as never)
  const first = actions.roll(550)
  void actions.roll(550)
  expect(post).toHaveBeenCalledOnce()
  response.resolve({ data: { roll: result, latest_roll: result } })
  await vi.advanceTimersByTimeAsync(549)
  expect(actions.state('dice').pending).toBe(true)
  void actions.roll(550)
  expect(post).toHaveBeenCalledOnce()
  await vi.advanceTimersByTimeAsync(1); await first
  expect(actions.state('dice').pending).toBe(false)
  expect(client.getQueryData(diceKey)).toEqual({ roll: result })
})

it('retries an unknown dice result with the SAME UUID, then uses a new UUID for a new action', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(new AxiosError('network'))
    .mockResolvedValue({ data: { roll: result, latest_roll: result } })
  await actions.roll(0)
  const operation = actions.state('dice').operationId
  expect(actions.state('dice').uncertain).toBe(true)
  await actions.roll(0)
  expect(post.mock.calls[0][1]).toEqual({ operation_id: operation })
  expect(post.mock.calls[1][1]).toEqual({ operation_id: operation })
  expect(actions.state('dice').operationId).toBeUndefined()
  await actions.roll(0)
  expect(post.mock.calls[2][1]).not.toEqual({ operation_id: operation })
})

it('uses the latest server roll when retrying an older idempotent operation', async () => {
  const latest = { ...result, operation_id: '00000000-0000-4000-8000-000000000002', result: 2 }
  vi.spyOn(api, 'post').mockResolvedValue({ data: { roll: result, latest_roll: latest } })
  await actions.roll(0)
  expect(client.getQueryData(diceKey)).toEqual({ roll: latest })
})

it('keeps a delayed tarot response attached to the original date and leaves horoscope text alone', async () => {
  const response = deferred()
  const post = vi.spyOn(api, 'post').mockReturnValue(response.promise as never)
  client.setQueryData(dayKey('2026-12-10', birth), entertainmentFixture('2026-12-10'))
  const task = actions.draw(date, 2, 0)
  void actions.draw(date, 3, 0)
  expect(post).toHaveBeenCalledOnce()
  response.resolve({ data: drawnFixture }); await task
  expect(post).toHaveBeenCalledWith(`/entertainment/tarot/${date}/draw`, { position: 2 })
  expect(client.getQueryData<EntertainmentDay>(dayKey(date, birth))?.tarot).toEqual(drawnFixture)
  expect(client.getQueryData<EntertainmentDay>(dayKey('2026-12-10', birth))?.tarot.card).toBeNull()
  expect(client.getQueryData<EntertainmentDay>(dayKey(date, birth))?.horoscope).toEqual(entertainmentFixture().horoscope)
})

it('reconciles a lost tarot response by reading the saved card without a second draw', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('network'))
  vi.spyOn(api, 'get').mockResolvedValue({ data: { ...entertainmentFixture(), tarot: drawnFixture } })
  await actions.draw(date, 2, 0)
  expect(post).toHaveBeenCalledOnce()
  expect(actions.state(`tarot:${date}`).error).toBe('')
  expect(client.getQueryData<EntertainmentDay>(dayKey(date, birth))?.tarot.card?.id).toBe(17)
})

it('keeps an explicit unknown tarot state when both write and reconciliation fail', async () => {
  vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('network'))
  vi.spyOn(api, 'get').mockRejectedValue(new AxiosError('network'))
  await actions.draw(date, 1, 0)
  expect(actions.state(`tarot:${date}`).uncertain).toBe(true)
  expect(actions.state(`tarot:${date}`).error).toContain('Не удалось связаться')
  expect(client.getQueryData<EntertainmentDay>(dayKey(date, birth))?.tarot.card).toBeNull()
})

it('clears uncertainty only when a saved card or the exact dice operation is confirmed', async () => {
  vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('network'))
  vi.spyOn(api, 'get').mockRejectedValue(new AxiosError('network'))
  await actions.draw(date, 1, 0)
  actions.confirmTarot(date)
  expect(actions.state(`tarot:${date}`).error).toBe('')
  await actions.roll(0)
  const operation = actions.state('dice').operationId!
  actions.confirmRoll('different-operation')
  expect(actions.state('dice').uncertain).toBe(true)
  actions.confirmRoll(operation)
  expect(actions.state('dice').uncertain).toBe(false)
  expect(actions.state('dice').operationId).toBeUndefined()
})

it('respects Retry-After across tarot dates without automatic retries and leaves dice independent', async () => {
  const error = new AxiosError('limit', undefined, undefined, undefined,
    { status: 429, headers: { 'retry-after': '5' } } as unknown as AxiosResponse)
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(error).mockResolvedValue({ data: { roll: result, latest_roll: result } })
  await actions.draw(date, 1, 0)
  await actions.draw('2026-12-10', 1, 0)
  expect(post).toHaveBeenCalledTimes(1)
  await actions.roll(0)
  expect(post).toHaveBeenCalledTimes(2)
  await vi.advanceTimersByTimeAsync(5001)
  expect(post).toHaveBeenCalledTimes(2)
  expect(actions.retryAt(`tarot:${date}`)).toBeLessThan(Date.now())
})

it('drains requests before logout, blocks new actions, resumes on failure and ignores disposed responses', async () => {
  const response = deferred()
  const post = vi.spyOn(api, 'post').mockReturnValue(response.promise as never)
  void actions.roll(0)
  let drained = false
  const pause = actions.pause().then(() => { drained = true })
  await actions.draw(date, 1, 0)
  expect(post).toHaveBeenCalledTimes(1)
  expect(drained).toBe(false)
  response.resolve({ data: { roll: result, latest_roll: result } }); await pause
  expect(drained).toBe(true)
  actions.resume()
  const late = deferred()
  post.mockReturnValue(late.promise as never)
  const task = actions.draw(date, 1, 0)
  actions.dispose(); client.clear()
  late.resolve({ data: drawnFixture }); await task
  expect(client.getQueryCache().getAll()).toHaveLength(0)
})
