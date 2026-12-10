import { useRef, useState, type FormEvent } from 'react'
import axios from 'axios'
import { api } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { Modal } from '../../shared/ui/Modal'
import { errorMessage } from '../profile/api'
import { type Habit, scheduleLabel } from './api'
import { weekLabels } from '../../shared/lib/dates'
import { useCompletionQueue } from './HabitsSession'

export function HabitForm({ habit, onClose }: { habit?: Habit; onClose: () => void }) {
  const initial = habit?.pending_schedule?.weekdays ?? habit?.schedule.weekdays ?? [1, 2, 3, 4, 5, 6, 7]
  const [title, setTitle] = useState(habit?.title ?? '')
  const [description, setDescription] = useState(habit?.description ?? '')
  const [daily, setDaily] = useState(initial.length === 7)
  const [days, setDays] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const locked = useRef(false)
  const queue = useCompletionQueue()
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (locked.current) return
    const weekdays = daily ? [1, 2, 3, 4, 5, 6, 7] : days
    if (!weekdays.length) { setError('Выберите хотя бы один день недели.'); return }
    if (!title.trim()) { setError('Введите название привычки.'); return }
    locked.current = true; setBusy(true); setError('')
    try {
      await queue.track(api.request({ method: habit ? 'PUT' : 'POST', url: habit ? `/habits/${habit.id}` : '/habits',
        data: { title: title.trim(), description: description.trim() || null, weekdays } }))
      queue.invalidate(); onClose()
    } catch (failure) {
      const details = axios.isAxiosError(failure) ? failure.response?.data?.error?.details : null
      setError(details?.map((item: { message: string }) => item.message).join(' ') || errorMessage(failure))
    } finally { locked.current = false; setBusy(false) }
  }
  return <Modal title={habit ? 'Редактировать привычку' : 'Новая привычка'} onClose={onClose} busy={busy}>
    <form className="habit-form" onSubmit={event => { void submit(event) }}>
      <fieldset disabled={busy}>
        <label>Название<input autoFocus required maxLength={120} value={title} onChange={event => setTitle(event.target.value)} placeholder="Например, читать каждый день" /></label>
        <label>Описание <span className="optional">необязательно</span><textarea maxLength={1000} rows={3} value={description} onChange={event => setDescription(event.target.value)} /></label>
        <fieldset className="frequency"><legend>Когда выполнять</legend>
          <label><input type="radio" name="frequency" checked={daily} onChange={() => setDaily(true)} /> Каждый день</label>
          <label><input type="radio" name="frequency" checked={!daily} onChange={() => setDaily(false)} /> В определённые дни</label>
        </fieldset>
        {!daily && <div className="week-picker" aria-label="Дни недели">{weekLabels.map((label, index) => <button type="button" className="weekday-chip" key={label}
          aria-pressed={days.includes(index + 1)} onClick={() => setDays(values => values.includes(index + 1) ? values.filter(day => day !== index + 1) : [...values, index + 1].sort())}>{label}</button>)}</div>}
        {habit && <div className="schedule-note"><p>Сейчас: {scheduleLabel(habit.schedule.weekdays)}.</p>
          {habit.pending_schedule && <p>Уже запланировано на завтра: {scheduleLabel(habit.pending_schedule.weekdays)}.</p>}
          <p>Новое расписание вступит в силу завтра. Название и описание изменятся сразу.</p></div>}
      </fieldset>
      {error && <ErrorNotice message={error} />}
      <div className="dialog-actions"><Button type="button" className="button-secondary" onClick={onClose} disabled={busy}>Отмена</Button>
        <Button type="submit" disabled={busy}>{busy ? 'Сохраняем…' : habit ? 'Сохранить привычку' : 'Создать привычку'}</Button></div>
    </form>
  </Modal>
}
