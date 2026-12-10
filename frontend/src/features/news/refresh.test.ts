import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { refreshSources, RSS_WAIT_MS } from './refresh'

const state = { updating: false, can_refresh: true }
beforeEach(()=>vi.useFakeTimers())
afterEach(()=>{vi.restoreAllMocks();vi.useRealTimers()})

it('starts available RSS refresh and waits for the shared cycle to finish',async()=>{
  const get=vi.spyOn(api,'get').mockResolvedValueOnce({data:state})
    .mockResolvedValueOnce({data:{...state,updating:true}}).mockResolvedValue({data:state})
  const post=vi.spyOn(api,'post').mockResolvedValue({data:{updating:true}})
  const task=refreshSources(new AbortController().signal,0)
  await vi.advanceTimersByTimeAsync(1000)
  await task
  expect(post).toHaveBeenCalledTimes(1)
  expect(get).toHaveBeenCalledTimes(3)
})

it('reuses an already running cycle without another POST',async()=>{
  vi.spyOn(api,'get').mockResolvedValueOnce({data:{...state,updating:true}}).mockResolvedValue({data:state})
  const post=vi.spyOn(api,'post')
  await refreshSources(new AbortController().signal,0)
  expect(post).not.toHaveBeenCalled()
})

it('does not wait for a global cooldown',async()=>{
  vi.spyOn(api,'get').mockResolvedValue({data:{...state,can_refresh:false,retry_after:60}})
  const post=vi.spyOn(api,'post')
  await refreshSources(new AbortController().signal,0)
  expect(post).not.toHaveBeenCalled()
})

it('honors RSS Retry-After without preventing cached recommendations',async()=>{
  vi.spyOn(api,'get').mockResolvedValue({data:state})
  const post=vi.spyOn(api,'post').mockRejectedValue(new AxiosError('limit',undefined,undefined,undefined,
    {status:429,headers:{'retry-after':'60'}} as unknown as AxiosResponse))
  const blocked=await refreshSources(new AbortController().signal,0)
  expect(blocked).toBe(Date.now()+60000)
  await refreshSources(new AbortController().signal,blocked)
  expect(post).toHaveBeenCalledTimes(1)
})

it('bounds waiting and lets the caller use its cache while RSS continues',async()=>{
  vi.spyOn(api,'get').mockResolvedValue({data:{...state,updating:true}})
  let done=false
  const task=refreshSources(new AbortController().signal,0).then(()=>done=true)
  await vi.advanceTimersByTimeAsync(RSS_WAIT_MS-1)
  expect(done).toBe(false)
  await vi.advanceTimersByTimeAsync(1)
  await task
  expect(done).toBe(true)
})

it('cancels polling when the session closes',async()=>{
  const get=vi.spyOn(api,'get').mockResolvedValue({data:{...state,updating:true}})
  const controller=new AbortController()
  const task=refreshSources(controller.signal,0).catch(error=>error)
  await vi.advanceTimersByTimeAsync(0)
  controller.abort()
  expect((await task).name).toBe('AbortError')
  const count=get.mock.calls.length
  await vi.advanceTimersByTimeAsync(5000)
  expect(get).toHaveBeenCalledTimes(count)
})
