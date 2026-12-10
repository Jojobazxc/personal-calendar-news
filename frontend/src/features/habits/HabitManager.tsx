import { useRef, useState } from 'react'
import { api } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { Modal } from '../../shared/ui/Modal'
import { errorMessage } from '../profile/api'
import { type Habit, scheduleLabel, useHabits } from './api'
import { HabitForm } from './HabitForm'
import { useCompletionQueue } from './HabitsSession'

export function HabitManager({ onClose }: { onClose: () => void }) {
  const active = useHabits()
  const [editing, setEditing] = useState<Habit>()
  const [archiving, setArchiving] = useState<Habit>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const locked = useRef(false)
  const queue = useCompletionQueue()
  async function archive() {
    if (locked.current || !archiving) return
    locked.current = true; setBusy(true); setError('')
    try {
      await queue.track(api.post(`/habits/${archiving.id}/archive`))
      queue.invalidate(); setArchiving(undefined)
    } catch (failure) { setError(errorMessage(failure)) }
    finally { locked.current = false; setBusy(false) }
  }
  if (editing) return <HabitForm habit={editing} onClose={() => setEditing(undefined)} />
  if (archiving) return <Modal title="Убрать привычку в архив?" busy={busy} onClose={() => setArchiving(undefined)}>
    <p className="lead">«{archiving.title}» исчезнет из активного списка. История выполнения сохранится, но редактировать привычку и менять отметки больше не получится.</p>
    <p className="hint">Сегодня — последний день её действия. Если привычка запланирована на сегодня, она останется в статистике этого дня.</p>
    {error && <ErrorNotice message={error} />}
    <div className="dialog-actions"><Button className="button-secondary" disabled={busy} onClick={() => setArchiving(undefined)}>Оставить</Button>
      <Button disabled={busy} onClick={() => { void archive() }}>{busy ? 'Архивируем…' : 'В архив'}</Button></div>
  </Modal>
  return <Modal title="Все активные привычки" onClose={onClose}>
    <p className="hint">Здесь видны привычки с любым расписанием — независимо от выбранного дня.</p>
    {active.isPending ? <p role="status">Загружаем привычки…</p> : active.isError
      ? <ErrorNotice message={errorMessage(active.error)} retry={() => { void active.refetch() }} />
      : !active.data.length ? <p className="empty-copy">Активных привычек пока нет. Архивные записи остаются в истории календаря.</p>
        : <ul className="manage-list">{active.data.map(habit => <li key={habit.id}>
          <h3>{habit.title}</h3><p>{scheduleLabel(habit.schedule.weekdays)}</p>
          {habit.pending_schedule && <p className="hint">С завтрашнего дня: {scheduleLabel(habit.pending_schedule.weekdays)}</p>}
          <div className="manage-actions"><button className="text-button" onClick={() => setEditing(habit)}>Изменить</button>
            <button className="text-button" onClick={() => { setError(''); setArchiving(habit) }}>В архив</button></div>
        </li>)}</ul>}
  </Modal>
}
