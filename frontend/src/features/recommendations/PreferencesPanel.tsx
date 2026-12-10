import { useEffect, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage } from '../profile/api'
import { fetchPreferences, preferencesKey } from './api'
import { useReactionQueue } from './RecommendationsSession'

export function PreferencesPanel() {
  const queue = useReactionQueue()
  const [open, setOpen] = useState(false)
  const [notice, setNotice] = useState(false)
  const [, tick] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const data = useQuery({ queryKey: preferencesKey, queryFn: ({ signal }) => fetchPreferences(signal), networkMode: 'always', retry: false })
  const epoch = data.data?.adaptation_epoch
  const epochMismatch = epoch !== undefined && epoch !== queue.epoch
  useEffect(() => { if (epoch !== undefined) queue.observeEpoch(epoch) }, [queue, epoch])
  useEffect(() => { const timer = window.setInterval(() => tick(n => n + 1), 1000); return () => window.clearInterval(timer) }, [])
  useEffect(() => {
    const element = dialog.current
    if (open) element?.showModal()
    return () => { element?.close(); if (open) trigger.current?.focus() }
  }, [open])
  async function reset() {
    if (await queue.reset()) { setNotice(true); setOpen(false) }
  }
  return <section className="personalization-panel" aria-labelledby="personalization-heading">
    <p className="eyebrow">Ваши интересы · ваш выбор</p>
    <h2 id="personalization-heading">Адаптация новостей</h2>
    <p className="lead">Выбранные интересы задают основу. Реакции постепенно меняют приоритет категорий, сохраняя разнообразие ленты.</p>
    {notice && <p role="status">Накопленная адаптация сброшена. Выбранные интересы сохранены.</p>}
    {data.isPending || epochMismatch ? <p role="status">Загружаем параметры адаптации…</p> : data.isError ? <ErrorNotice message={errorMessage(data.error)} retry={() => { void data.refetch() }} />
      : <><p className="personalization-summary">{data.data.summary}</p>
        <div className="preferences-grid">{data.data.highlights?.map(item => <article key={item.category_id} className="preference-card">
          <div className="preference-heading"><span className="preference-icon" aria-hidden="true">{item.icon}</span><h3>{item.category}</h3></div>
          <p>{item.explanation}</p>
        </article>)}</div>
        {data.data.equal_priority_note && <p className="hint">{data.data.equal_priority_note}</p>}</>}
    {queue.errors.size > 0 && <ErrorNotice message={[...queue.errors.values()][0]} retry={() => { void queue.reconcile() }} />}
    {queue.resetError && !open && <ErrorNotice message={queue.resetError} />}
    <Button className="button-secondary" disabled={data.isPending || data.isError || epochMismatch || queue.resetting || (queue.blocked && !queue.resetUncertain)} onClick={event => { trigger.current = event.currentTarget; setNotice(false); setOpen(true) }}>
      {queue.resetUncertain ? 'Проверить или повторить сброс' : 'Сбросить адаптацию'}
    </Button>
    {open && <dialog ref={dialog} className="logout-dialog adaptation-dialog" aria-labelledby="reset-title" onCancel={event => { event.preventDefault(); if (!queue.resetting) setOpen(false) }}>
      <p className="eyebrow">Начать с чистого листа</p><h2 id="reset-title">Сбросить адаптацию новостей?</h2>
      <p>Накопленное влияние реакций и текущие оценки новостей будут удалены. Выбранные вами интересы останутся неизменными. Профиль и остальные данные сохранятся.</p>
      {queue.resetError && <ErrorNotice message={queue.resetError} />}
      {queue.resetUncertain && <p role="status">Результат предыдущего запроса пока не подтверждён. Повторная проверка использует то же поколение сброса.</p>}
      <div className="dialog-actions"><Button className="button-secondary" autoFocus disabled={queue.resetting} onClick={() => setOpen(false)}>Отмена</Button>
        <Button disabled={queue.resetting} onClick={() => { void reset() }}>{queue.resetting ? 'Сбрасываем…' : queue.resetUncertain ? 'Проверить и сбросить' : 'Подтвердить сброс'}</Button></div>
    </dialog>}
  </section>
}
