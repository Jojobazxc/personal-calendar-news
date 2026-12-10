import { useEffect, useRef, useState } from 'react'
import { useInfiniteQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage } from '../profile/api'
import { fetchNews, newsKey } from './api'
import { useReactionQueue } from '../recommendations/RecommendationsSession'

const dateFormat = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const timeFormat = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' })
const dayFormat = new Intl.DateTimeFormat('ru-RU', { day: 'numeric', month: 'long' })
function updatedLabel(value: string, now: number) {
  const date = new Date(value), today = new Date(now)
  const sameDay = date.toDateString() === today.toDateString()
  return `Лента обновлена ${sameDay ? 'сегодня' : dayFormat.format(date)} в ${timeFormat.format(date)}`
}

export function NewsTile() {
  const queue = useReactionQueue()
  const mounted = useRef(false)
  const body = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const restoreFocus = useRef(false)
  const wasBusy = useRef(false)
  const [reservedHeight, setReservedHeight] = useState(0)
  const [clock, setClock] = useState(() => Date.now())
  useEffect(() => {
    mounted.current = true
    const timer = window.setInterval(() => setClock(Date.now()), 1000)
    return () => { mounted.current = false; window.clearInterval(timer) }
  }, [])
  const query = useInfiniteQuery({
    queryKey: newsKey,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam, signal }) => fetchNews(pageParam, signal),
    networkMode: 'always',
    getNextPageParam: page => page.next_cursor,
    // RSS collection is shared and deliberately independent of the selected calendar date.
    refetchInterval: false,
    refetchOnMount: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    retry: false,
  })
  const lastPage = query.data?.pages.at(-1)
  const state = lastPage?.state
  const needsRefresh = queue.refreshRequired || !!lastPage?.refresh_required
  const deadline = lastPage ? (lastPage.received_at ?? query.dataUpdatedAt) + (lastPage.valid_for_ms ?? 60000) : Infinity
  const expired = Math.max(clock, query.dataUpdatedAt) >= deadline
  useEffect(() => {
    if (!Number.isFinite(deadline)) return
    const lease = window.setTimeout(() => { setClock(Date.now()); void queue.poll() }, Math.max(0, deadline - Date.now()))
    return () => window.clearTimeout(lease)
  }, [deadline, queue])
  useEffect(() => {
    const check = () => { void queue.poll() }
    const timer = window.setInterval(check, Math.max(500, state?.updating ? 2000 : (state?.poll_after_seconds ?? 30) * 1000))
    window.addEventListener('focus', check); window.addEventListener('online', check)
    return () => { window.clearInterval(timer); window.removeEventListener('focus', check); window.removeEventListener('online', check) }
  }, [queue, state?.updating, state?.poll_after_seconds])
  useEffect(() => { void queue.poll() }, [queue, lastPage?.snapshot_id])
  useEffect(() => queue.onReplacement(() => {
    const cards = [...document.querySelectorAll<HTMLElement>('.news-list > li')]
    const anchor = cards.find(card => card.getBoundingClientRect().bottom > 0 && card.getBoundingClientRect().top < window.innerHeight)
    const id = anchor?.dataset.newsId, top = anchor?.getBoundingClientRect().top, scroll = window.scrollY
    return () => { requestAnimationFrame(() => {
      if (!mounted.current || !anchor) return
      const next = [...document.querySelectorAll<HTMLElement>('.news-list > li')].find(card => card.dataset.newsId === id)
      if (next && top !== undefined) window.scrollBy(0, next.getBoundingClientRect().top - top)
      else window.scrollTo(0, scroll)
    }) }
  }), [queue])
  const epoch = query.data?.pages[0]?.adaptation_epoch
  const epochMismatch = epoch !== undefined && epoch !== queue.epoch
  useEffect(() => { if (epoch !== undefined) queue.observeEpoch(epoch) }, [queue, epoch])
  const allowed = lastPage?.allowed_ids ? new Set(lastPage.allowed_ids) : undefined
  const items = query.data?.pages.flatMap(page => page.items).filter(item=>!allowed || allowed.has(item.id)) ?? []
  // A failed background GET cannot certify that old cached articles are still within 48 hours.
  const showItems = !expired && items.length > 0 && (!query.isError || query.isFetchNextPageError)
  const busy = queue.settling
  useEffect(() => {
    if (wasBusy.current && !busy && restoreFocus.current && document.activeElement === document.body) trigger.current?.focus({ preventScroll: true })
    wasBusy.current = busy
  }, [busy])
  function refresh() {
    if (busy || queue.resetting) return
    restoreFocus.current = document.activeElement === trigger.current
    setReservedHeight(body.current?.getBoundingClientRect().height ?? 0)
    queue.refreshFeed()
  }
  const updated = query.data?.pages[0]?.computed_at
  const failure = queue.feedError || queue.statusError || (query.isError ? (isAxiosError(query.error) && query.error.response?.status === 409 ? 'Чтобы продолжить чтение, обновите ленту.' : errorMessage(query.error)) : '')
  return <section className="module-tile tile-news news-tile" aria-labelledby="news-heading">
    <header className="news-header">
      <div className="tile-top"><p className="eyebrow">За пределами дня</p><span className="tile-number" aria-hidden="true">07</span></div>
      <div className="news-heading"><div><h3 id="news-heading">Новости для вас</h3><p className="news-subtitle">Свежие публикации с учётом ваших интересов</p></div>
        <Button ref={trigger} className="news-refresh" aria-label="Обновить ленту" aria-busy={busy} disabled={query.isPending || busy || queue.resetting} onClick={refresh}>
          <svg className={busy ? 'refresh-icon is-spinning' : 'refresh-icon'} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 6a8 8 0 0 1 14 6M18 18A8 8 0 0 1 4 12"/></svg>
          {busy ? 'Обновляем…' : 'Обновить ленту'}
        </Button>
      </div>
      <div className="news-update-meta">
        {updated && <p className="news-updated"><time dateTime={updated}>{updatedLabel(updated, clock)}</time></p>}
        {!!state?.failed_sources && showItems && <p className="news-source-info" role="status"><span aria-hidden="true">ⓘ</span> {state.failed_sources === state.source_count ? 'Показываем ранее полученные новости. Новые публикации попробуем загрузить позже.' : 'Не все источники обновились. Остальные новости попробуем получить при следующем обновлении'}</p>}
      </div>
    </header>
    {failure && <ErrorNotice message={failure} />}
    {needsRefresh && !failure && <p className="news-checked" role="status">Чтобы продолжить чтение, обновите ленту.</p>}
    {queue.resetUncertain && <ErrorNotice message="Не удалось подтвердить сброс. Проверьте его в настройках профиля." />}
    {queue.errors.size > 0 && <ErrorNotice message={[...queue.errors.values()][0]} />}
    <div ref={body} className="news-body" style={busy && reservedHeight ? { minHeight: reservedHeight } : undefined}>
      <div className="news-content" inert={busy} aria-busy={busy}>
    {(query.isPending || (state?.status === 'loading' && !items.length)) && !busy && <p role="status">Получаем свежие публикации…</p>}
    {expired && !busy && <p role="status" className="news-checked">Проверяем актуальность публикаций…</p>}
    {!query.isPending && !query.isError && !items.length && state?.status !== 'loading' && <div className="news-empty" role={state?.status === 'unavailable' ? 'alert' : undefined}><p>{needsRefresh ? 'Обновите ленту, чтобы продолжить чтение' : state?.total ? 'Новые публикации доступны' : state?.status === 'unavailable' ? 'Новости недоступны' : 'Пока нет свежих новостей'}</p><span>{state?.status === 'unavailable' ? 'Попробуйте обновить ленту немного позже.' : 'Новые публикации появятся после обновления ленты.'}</span></div>}
    {showItems && <ol className="news-list">{items.map((item, index) => { const optimistic = queue.state(item.id); const reaction = epochMismatch ? null : optimistic === undefined ? item.reaction ?? null : optimistic; return <li key={item.id} data-news-id={item.id}>
      <p className="news-category"><span className="news-position" aria-label={`Публикация ${index + 1}`}>{String(index + 1).padStart(2, '0')}</span> {item.category}</p>
      <h4><a href={item.url} target="_blank" rel="noopener noreferrer">{item.title}<span className="news-arrow" aria-hidden="true"> ↗</span></a></h4>
      <p className="news-meta"><span>{item.source}</span><time dateTime={item.published_at}>{dateFormat.format(new Date(item.published_at))}</time></p>
      <div className="reaction-buttons" aria-label={`Реакция на новость: ${item.title}`}>
        <button aria-pressed={reaction === 'like'} disabled={queue.blocked || epochMismatch} onClick={() => queue.set(item.id, reaction === 'like' ? null : 'like', item.reaction ?? null)}>Интересно</button>
        <button aria-pressed={reaction === 'dislike'} disabled={queue.blocked || epochMismatch} onClick={() => queue.set(item.id, reaction === 'dislike' ? null : 'dislike', item.reaction ?? null)}>Не интересно</button>
      </div>
      {item.ranking && !epochMismatch && <details className="recommendation-explanation"><summary>Почему эта новость?</summary>
        <ul>{item.ranking.explanations.map(text => <li key={text}>{text}</li>)}</ul>
      </details>}
    </li>})}</ol>}
    {query.hasNextPage && showItems && <Button className="button-secondary news-more" disabled={query.isFetching || queue.settling || needsRefresh} onClick={() => { void query.fetchNextPage() }}>{query.isFetchingNextPage ? 'Загружаем…' : 'Показать ещё'}</Button>}
      </div>
      {busy && <div className="news-overlay"><div className="news-loader" role="status" aria-live="polite"><span className="news-spinner" aria-hidden="true"/><span>Обновляем ленту</span></div></div>}
    </div>
  </section>
}
