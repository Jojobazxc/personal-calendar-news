import { QueryClient } from '@tanstack/react-query'
import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { ReactionQueue } from './reactionQueue'
import { newsKey } from '../news/api'
import { preferencesKey } from './api'

let queue: ReactionQueue
let client: QueryClient
function deferred() {
  let resolve!: (value: unknown) => void, reject!: (error: unknown) => void
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
beforeEach(() => {
  vi.useFakeTimers()
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  queue = new ReactionQueue(client)
  vi.spyOn(api, 'get').mockResolvedValue({ data: { items: [], next_cursor: null, snapshot_id: 'new', adaptation_epoch: 0 } })
})
afterEach(() => { queue.dispose(); client.clear(); vi.restoreAllMocks(); vi.useRealTimers() })

it('debounces each article independently and sends only the last desired state', async () => {
  const put = vi.spyOn(api, 'put').mockResolvedValue({ data: { reaction: 'like', adaptation_epoch: 0 } })
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(100)
  queue.set('a', 'dislike', null)
  queue.set('a', null, null)
  queue.set('b', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  expect(put).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenCalledWith('/recommendations/reactions/b', { reaction: 'like' }, { headers: { 'X-Adaptation-Epoch': 0 } })
  expect(queue.pending).toBe(false)
})

it('serializes writes while retaining a newer optimistic intent', async () => {
  const one = deferred(), two = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(one.promise as never).mockReturnValueOnce(two.promise as never)
  const invalid = vi.spyOn(client, 'invalidateQueries')
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('a', 'dislike', null)
  await vi.advanceTimersByTimeAsync(300)
  expect(put).toHaveBeenCalledTimes(1)
  one.resolve({ data: { reaction: 'like', adaptation_epoch: 0 } })
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.state('a')).toBe('dislike')
  expect(put).toHaveBeenCalledTimes(2)
  expect(invalid).not.toHaveBeenCalled()
  two.resolve({ data: { reaction: 'dislike', adaptation_epoch: 0 } })
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.pending).toBe(false)
  expect(invalid).toHaveBeenCalledWith({ queryKey: preferencesKey })
  expect(api.get).not.toHaveBeenCalled()
})

it('does not suppress concurrent actions on different articles', async () => {
  const one = deferred(), two = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValueOnce(one.promise as never).mockReturnValueOnce(two.promise as never)
  queue.set('a', 'like', null); queue.set('b', 'dislike', null)
  await vi.advanceTimersByTimeAsync(300)
  expect(put).toHaveBeenCalledTimes(2)
  one.resolve({ data: { reaction: 'like', adaptation_epoch: 0 } })
  two.resolve({ data: { reaction: 'dislike', adaptation_epoch: 0 } })
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.pending).toBe(false)
})

it('saves reactions without ever requesting or rearranging a new feed', async () => {
  const data={pages:[{snapshot_id:'stable',through:1,items:[{id:'a',reaction:null}]}],pageParams:[null]}
  client.setQueryData(newsKey,data)
  vi.spyOn(api,'put').mockResolvedValue({data:{reaction:'like',adaptation_epoch:0}})
  queue.set('a','like',null)
  await vi.advanceTimersByTimeAsync(10000)
  expect(api.get).not.toHaveBeenCalled()
  expect(queue.updateAvailable).toBe(true)
  expect(client.getQueryData<{pages:{snapshot_id:string}[]}>(newsKey)!.pages[0]!.snapshot_id).toBe('stable')
})

it('replaces loaded pages atomically and keeps the old snapshot while fetching', async () => {
  const old = { pages: [{ snapshot_id: 'old', items: [{id:'a'}, {id:'b'}] }, { snapshot_id:'old', items:[{id:'c'}] }], pageParams:[null,'cursor'] }
  client.setQueryData(newsKey, old)
  const response = deferred()
  vi.mocked(api.get).mockReturnValue(response.promise as never)
  queue.invalidate()
  await vi.advanceTimersByTimeAsync(0)
  expect(client.getQueryData(newsKey)).toEqual(old)
  response.resolve({data:{snapshot_id:'new',items:[{id:'b'},{id:'a'},{id:'c'}],next_cursor:null}})
  await vi.advanceTimersByTimeAsync(0)
  const data = client.getQueryData<{pages:{snapshot_id:string;items:{id:string}[]}[]}>(newsKey)!
  expect(data.pages.map(page=>page.snapshot_id)).toEqual(['new'])
  expect(data.pages[0]!.items.map(item=>item.id)).toEqual(['b','a','c'])
})

it('only an explicit reset replaces the feed', async () => {
  vi.spyOn(api,'put').mockResolvedValue({data:{reaction:'like',adaptation_epoch:0}})
  vi.spyOn(api,'post').mockResolvedValue({data:{adaptation_epoch:1}})
  queue.set('a','like',null)
  await vi.advanceTimersByTimeAsync(300)
  expect(api.get).not.toHaveBeenCalled()
  await queue.reset()
  await vi.advanceTimersByTimeAsync(0)
  expect(api.get).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(2000)
  expect(api.get).toHaveBeenCalledTimes(1)
})

it('late status cannot overwrite a newly confirmed reaction or change snapshot',async()=>{
  client.setQueryData(newsKey,{pages:[{snapshot_id:'original',through:1,items:[{id:'a',reaction:null}]}],pageParams:[null]})
  const old=deferred()
  vi.mocked(api.get).mockReturnValueOnce(old.promise as never)
  vi.spyOn(api,'put').mockResolvedValue({data:{reaction:'like',adaptation_epoch:0}})
  queue.set('a','like',null)
  const polling=queue.poll()
  await vi.advanceTimersByTimeAsync(300)
  old.resolve({data:{snapshot_id:'original',allowed_ids:['a'],reactions:{a:null},valid_for_ms:60000,state:{status:'available'},adaptation_epoch:0}})
  await polling
  const page=client.getQueryData<{pages:{snapshot_id:string;items:{reaction:string}[]}[]}>(newsKey)!.pages[0]!
  expect(page.snapshot_id).toBe('original')
  expect(page.items[0]!.reaction).toBe('like')
})

it('manual update flushes pending writes before fetching a new snapshot',async()=>{
  const write=deferred()
  vi.spyOn(api,'put').mockReturnValue(write.promise as never)
  queue.set('a','like',null)
  queue.invalidate()
  expect(api.get).not.toHaveBeenCalled()
  write.resolve({data:{reaction:'like',adaptation_epoch:0}})
  await vi.advanceTimersByTimeAsync(0)
  expect(api.get).toHaveBeenCalledWith('/recommendations/feed',expect.anything())
})

it('interest changes supersede an older in-flight selection response',async()=>{
  const old=deferred()
  vi.mocked(api.get).mockReturnValueOnce(old.promise as never).mockResolvedValue({data:{items:[],next_cursor:null,snapshot_id:'new-interests'}})
  queue.invalidate()
  await vi.advanceTimersByTimeAsync(0)
  queue.invalidate()
  await vi.advanceTimersByTimeAsync(0)
  old.resolve({data:{items:[],next_cursor:null,snapshot_id:'old-interests'}})
  await vi.advanceTimersByTimeAsync(0)
  expect(client.getQueryData<{pages:{snapshot_id:string}[]}>(newsKey)!.pages[0]!.snapshot_id).toBe('new-interests')
})

it('unified refresh reconciles an unknown reaction before reading sources and replacing the feed',async()=>{
  const put=vi.spyOn(api,'put').mockRejectedValueOnce(new AxiosError('offline'))
    .mockResolvedValue({data:{reaction:'like',adaptation_epoch:0}})
  const get=vi.mocked(api.get).mockRejectedValue(new AxiosError('offline'))
  queue.set('a','like',null)
  await vi.advanceTimersByTimeAsync(300)
  expect(queue.pending).toBe(true)
  get.mockImplementation(async url=>({data:url.includes('/reactions/')?{reaction:null,adaptation_epoch:0}:url==='/news/status'?{updating:false,can_refresh:false}:{items:[],next_cursor:null,snapshot_id:'new'}}))
  queue.refreshFeed()
  await vi.advanceTimersByTimeAsync(0)
  expect(put).toHaveBeenCalledTimes(2)
  expect(get).toHaveBeenCalledWith('/news/status',expect.anything())
  expect(get).toHaveBeenCalledWith('/recommendations/feed',expect.anything())
  expect(queue.pending).toBe(false)
  expect(queue.settling).toBe(false)
})

it('expired cursor status keeps allowed loaded articles and never creates another snapshot',async()=>{
  client.setQueryData(newsKey,{pages:[{snapshot_id:'original',through:2,items:[{id:'a'},{id:'b'}]}],pageParams:[null]})
  vi.mocked(api.get).mockResolvedValue({data:{snapshot_id:'original',allowed_ids:['a'],reactions:{a:'like'},valid_for_ms:60000,state:{status:'available'},adaptation_epoch:0,refresh_required:true,cursor_expired:true,update_available:true}})
  await queue.poll()
  expect(queue.refreshRequired).toBe(true)
  expect(api.get).toHaveBeenCalledTimes(1)
  expect(api.get).toHaveBeenCalledWith('/recommendations/status',expect.anything())
  const data=client.getQueryData<{pages:{snapshot_id:string;items:{id:string}[]}[]}>(newsKey)!
  expect(data.pages[0]!.snapshot_id).toBe('original')
  expect(data.pages[0]!.items.map(i=>i.id)).toEqual(['a'])
})

it('reconciles a committed write after a lost response', async () => {
  vi.spyOn(api, 'put').mockRejectedValue(new AxiosError('offline'))
  const get = vi.spyOn(api, 'get').mockResolvedValue({ data: { reaction: 'like', adaptation_epoch: 0 } })
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  expect(get).toHaveBeenCalledWith('/recommendations/reactions/a', expect.objectContaining({ signal: expect.any(AbortSignal) }))
  expect(queue.pending).toBe(false)
})

it('preserves uncertainty and sends no automatic write until explicit reconciliation', async () => {
  const put = vi.spyOn(api, 'put').mockRejectedValue(new AxiosError('offline'))
  const get = vi.spyOn(api, 'get').mockRejectedValue(new AxiosError('offline'))
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  await vi.advanceTimersByTimeAsync(5000)
  expect(put).toHaveBeenCalledTimes(1)
  expect(queue.pending).toBe(true)
  get.mockResolvedValue({ data: { reaction: null, adaptation_epoch: 0 } })
  put.mockResolvedValue({ data: { reaction: 'like', adaptation_epoch: 0 } })
  await queue.reconcile()
  await vi.advanceTimersByTimeAsync(0)
  expect(put).toHaveBeenCalledTimes(2)
  expect(queue.pending).toBe(false)
})

it('discards unsent reactions and waits for in-flight writes before reset', async () => {
  const one = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValue(one.promise as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue({ data: { adaptation_epoch: 1 } })
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('a', 'dislike', null); queue.set('b', 'like', null)
  const reset = queue.reset()
  expect(queue.blocked).toBe(true)
  queue.set('c', 'like', null)
  expect(post).not.toHaveBeenCalled()
  one.resolve({ data: { reaction: 'like', adaptation_epoch: 0 } })
  await vi.advanceTimersByTimeAsync(0)
  expect(await reset).toBe(true)
  await vi.advanceTimersByTimeAsync(1000)
  expect(put).toHaveBeenCalledTimes(1)
  expect(post).toHaveBeenCalledTimes(1)
  expect(queue.epoch).toBe(1)
  expect(queue.pending).toBe(false)
})

it('keeps the original reset epoch when retrying an unknown reset outcome', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(new AxiosError('offline'))
    .mockResolvedValueOnce({ data: { adaptation_epoch: 1 } })
  vi.spyOn(api, 'get').mockResolvedValue({ data: { categories: [], adaptation_epoch: 0 } })
  expect(await queue.reset()).toBe(false)
  expect(queue.resetUncertain).toBe(true)
  expect(queue.blocked).toBe(true)
  expect(await queue.reset()).toBe(true)
  expect(post.mock.calls.map(call => call[2])).toEqual([
    { headers: { 'X-Adaptation-Epoch': 0 } }, { headers: { 'X-Adaptation-Epoch': 0 } },
  ])
  await vi.advanceTimersByTimeAsync(0)
  expect(queue.blocked).toBe(false)
})

it('confirms an unknown reset using server generation without repeating the POST', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('offline'))
  vi.spyOn(api, 'get').mockResolvedValue({ data: { categories: [], adaptation_epoch: 1 } })
  expect(await queue.reset()).toBe(true)
  expect(post).toHaveBeenCalledTimes(1)
  expect(queue.epoch).toBe(1)
})

it('honors Retry-After and does not replay pending writes automatically', async () => {
  const error = new AxiosError('limit', undefined, undefined, undefined,
    { status: 429, headers: { 'retry-after': '40' } } as unknown as AxiosResponse)
  const put = vi.spyOn(api, 'put').mockRejectedValue(error)
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('b', 'like', null)
  await vi.advanceTimersByTimeAsync(39000)
  expect(put).toHaveBeenCalledTimes(1)
  await vi.advanceTimersByTimeAsync(2000)
  expect(put).toHaveBeenCalledTimes(1)
  expect(queue.blocked).toBe(false)
})

it('disposes timers and prevents an old response from updating the next session cache', async () => {
  const pending = deferred()
  const put = vi.spyOn(api, 'put').mockReturnValue(pending.promise as never)
  queue.set('a', 'like', null)
  await vi.advanceTimersByTimeAsync(300)
  queue.set('b', 'like', null)
  queue.dispose(); client.clear()
  const write = vi.spyOn(client, 'setQueryData'), invalidate = vi.spyOn(client, 'invalidateQueries')
  pending.resolve({ data: { reaction: 'like', adaptation_epoch: 0 } })
  await vi.advanceTimersByTimeAsync(1000)
  expect(put).toHaveBeenCalledTimes(1)
  expect(write).not.toHaveBeenCalled()
  expect(invalidate).not.toHaveBeenCalled()
})
