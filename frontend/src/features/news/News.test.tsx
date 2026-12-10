import { RecommendationsSession } from '../recommendations/RecommendationsSession'
import { StrictMode } from 'react'
import { onlineManager, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { NewsTile } from './NewsTile'
import type { NewsPage } from './api'

function page(overrides: Partial<NewsPage['state']> = {}, items = true): NewsPage {
  return { items: items ? [{ id: 'one', title: 'Учёные открыли новый способ наблюдений', url: 'https://example.org/article', source: 'Редакция', category: 'Наука', category_id: 'science', published_at: '2026-12-09T12:00:00Z' }] : [],
    next_cursor: null, state: { status: 'available', updating: false, total: items ? 1 : 0, source_count: 18, failed_sources: 0, last_success_at: '2026-12-09T12:00:00Z', can_refresh: true, retry_after: 0, ...overrides } }
}
function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  const view = render(<StrictMode><QueryClientProvider client={client}><RecommendationsSession><NewsTile /></RecommendationsSession></QueryClientProvider></StrictMode>)
  return { client, ...view }
}
afterEach(() => vi.restoreAllMocks())

it('renders server order, attribution and safe original links', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: page() })
  open()
  const link = await screen.findByRole('link', { name: /Учёные открыли/ })
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  expect(link).toHaveAttribute('href', 'https://example.org/article')
  expect(screen.getByText('Редакция')).toBeInTheDocument()
  expect(screen.getByText('Наука')).toBeInTheDocument()
})

it('loads the next cursor without replacing the current articles', async () => {
  const first = { ...page(), next_cursor: 'cursor-one' }
  const second = page(); second.items[0] = { ...second.items[0], id: 'two', title: 'Ещё одна публикация' }
  const get = vi.spyOn(api, 'get').mockImplementation(async (_, config) => ({ data: (config?.params as { cursor?: string } | undefined)?.cursor ? second : first }))
  open()
  fireEvent.click(await screen.findByRole('button', { name: 'Показать ещё' }))
  expect(await screen.findByRole('link', { name: /Ещё одна/ })).toBeInTheDocument()
  expect(screen.getAllByRole('link')).toHaveLength(2)
  expect(get).toHaveBeenCalledWith('/recommendations/feed', expect.objectContaining({ params: { limit: 12, cursor: 'cursor-one' } }))
})

it.each(['empty', 'unavailable', 'loading'] as const)('shows the %s server state', async status => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: page({ status, updating: status === 'loading' }, false) })
  open()
  const text = status === 'empty' ? 'Пока нет свежих новостей' : status === 'unavailable' ? 'Новости недоступны' : 'Получаем свежие публикации…'
  expect(await screen.findByText(text)).toBeInTheDocument()
  expect(screen.queryByRole('link')).not.toBeInTheDocument()
})

it('keeps real articles visible during partial source failure and a manual refresh', async () => {
  const data=page({ status: 'partial', failed_sources: 2 })
  vi.spyOn(api, 'get').mockImplementation(async url=>({data:url==='/news/status'?data.state:data}))
  let complete!: (value: unknown) => void
  const post = vi.spyOn(api, 'post').mockImplementation(() => new Promise(resolve => { complete = resolve }))
  open()
  const button = await screen.findByRole('button', { name: 'Обновить ленту' })
  await screen.findByRole('link')
  fireEvent.click(button); fireEvent.click(button)
  await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
  expect(button).toBeDisabled()
  expect(screen.getByText('Обновляем ленту')).toBeInTheDocument()
  expect(screen.getByRole('link').closest('.news-content')).toHaveAttribute('inert')
  expect(screen.getByRole('link')).toBeInTheDocument()
  expect(screen.getByText(/Не все источники обновились/)).toBeInTheDocument()
  await act(async () => complete({ data: { started: true, updating: false } }))
  await waitFor(()=>expect(button).toBeEnabled())
})

it('honors Retry-After without automatically repeating a rejected refresh', async () => {
  vi.spyOn(api, 'get').mockImplementation(async url=>({data:url==='/news/status'?page().state:page()}))
  const post = vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('limit', undefined, undefined, undefined,
    { status: 429, headers: { 'retry-after': '45' }, data: {} } as unknown as AxiosResponse))
  open()
  const button=await screen.findByRole('button', { name: 'Обновить ленту' })
  await screen.findByRole('link')
  fireEvent.click(button)
  await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
  await waitFor(() => expect(button).toBeEnabled())
  expect(screen.getByRole('link')).toBeInTheDocument()
  expect(post).toHaveBeenCalledTimes(1)
  fireEvent.click(button)
  await waitFor(()=>expect(button).toBeEnabled())
  expect(post).toHaveBeenCalledTimes(1)
})

it('does not invalidate a new session cache when an old refresh finishes', async () => {
  vi.spyOn(api, 'get').mockImplementation(async url=>({data:url==='/news/status'?page().state:page()}))
  let complete!: (value: unknown) => void
  const post = vi.spyOn(api, 'post').mockImplementation(() => new Promise(resolve => { complete = resolve }))
  const { client, unmount } = open()
  await screen.findByRole('link')
  fireEvent.click(await screen.findByRole('button', { name: 'Обновить ленту' }))
  await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
  const invalidate = vi.spyOn(client, 'invalidateQueries')
  unmount(); client.clear()
  await act(async () => complete({ data: { started: true } }))
  expect(invalidate).not.toHaveBeenCalled()
  expect(client.getQueryCache().getAll()).toHaveLength(0)
})

it('shows network errors without presenting an empty collection as successful', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new AxiosError('offline'))
  open()
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.queryByText('Пока нет свежих новостей')).not.toBeInTheDocument()
})

it('keeps the API order across pages without sorting or duplicating cards', async () => {
  const first = page()
  first.snapshot_id = 'same'
  first.next_cursor = 'next'
  first.items = ['z','a','m'].map(id=>({...first.items[0]!,id,title:id}))
  const second = {...first,items:[{...first.items[0]!,id:'b',title:'b'}],next_cursor:null}
  vi.spyOn(api,'get').mockImplementation(async (_url, config)=>({data:(config?.params as {cursor?:string}|undefined)?.cursor ? second : first}))
  const {container} = open()
  await screen.findByRole('link',{name:/^z/})
  fireEvent.click(screen.getByRole('button',{name:'Показать ещё'}))
  await screen.findByRole('link',{name:/^b/})
  expect([...container.querySelectorAll('.news-list > li')].map(e=>e.getAttribute('data-news-id'))).toEqual(['z','a','m','b'])
})

it('does not keep displaying articles beyond the server freshness lease during a stalled refresh',async()=>{
  const first={...page(),valid_for_ms:100}
  const get=vi.spyOn(api,'get').mockResolvedValue({data:first})
  open()
  await screen.findByRole('link')
  get.mockImplementation(()=>new Promise(()=>{}))
  await waitFor(()=>expect(screen.queryByRole('link')).not.toBeInTheDocument())
  expect(screen.getByText('Проверяем актуальность публикаций…')).toBeInTheDocument()
})

it('does not queue an offline refresh for a later session', async () => {
  onlineManager.setOnline(false)
  try {
    vi.spyOn(api, 'get').mockImplementation(async url=>({data:url==='/news/status'?page().state:page()}))
    const post = vi.spyOn(api, 'post').mockRejectedValue(new AxiosError('offline'))
    const { unmount, client } = open()
    await screen.findByRole('link')
    fireEvent.click(screen.getByRole('button', { name: 'Обновить ленту' }))
    await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    unmount(); client.clear()
    onlineManager.setOnline(true)
    await act(async () => { await Promise.resolve() })
    expect(post).toHaveBeenCalledTimes(1)
  } finally { onlineManager.setOnline(true) }
})

it('has one update action and keeps the successful feed time during source checks',async()=>{
  const data={...page({status:'partial',failed_sources:2}),computed_at:'2026-12-10T10:00:00Z'}
  vi.spyOn(api,'get').mockResolvedValue({data})
  const {client,container}=open()
  await screen.findByRole('link')
  const time=screen.getByText(/^Лента обновлена/).textContent
  expect(screen.getByRole('button',{name:'Обновить ленту'})).toBeInTheDocument()
  for(const text of ['Обновить подборку','Обновить новости','Настроить адаптацию новостей','Подборка рассчитана','Доступна обновлённая подборка'])expect(container.textContent).not.toContain(text)
  await act(async()=>{client.setQueryData(['recommendations','feed'],{pages:[{...data,state:{...data.state,status:'available',failed_sources:0,last_success_at:'2026-12-10T12:00:00Z'}}],pageParams:[null]})})
  await waitFor(()=>expect(screen.queryByText(/Не все источники обновились/)).not.toBeInTheDocument())
  expect(screen.getByText(/^Лента обновлена/).textContent).toBe(time)
})

it('uses neutral information when all sources fail but current articles remain',async()=>{
  vi.spyOn(api,'get').mockResolvedValue({data:page({status:'partial',failed_sources:18})})
  open()
  await screen.findByRole('link')
  expect(screen.getByText(/Показываем ранее полученные новости/)).toBeInTheDocument()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

it('does not show a blocking loader or reorder cards while saving a reaction',async()=>{
  const get=vi.spyOn(api,'get').mockResolvedValue({data:page()})
  const put=vi.spyOn(api,'put').mockResolvedValue({data:{reaction:'like',adaptation_epoch:0}})
  const {container}=open()
  const link=await screen.findByRole('link')
  fireEvent.click(screen.getByRole('button',{name:'Интересно'}))
  expect(container.querySelector('.news-overlay')).toBeNull()
  await waitFor(()=>expect(put).toHaveBeenCalledTimes(1))
  expect(screen.getByRole('link')).toBe(link)
  expect(get).toHaveBeenCalledTimes(2) // StrictMode's initial fetch only.
  expect(container.querySelector('.news-overlay')).toBeNull()
})
