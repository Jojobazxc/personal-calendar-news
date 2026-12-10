import { useState } from 'react'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage } from '../profile/api'
import { scheduleLabel, useDay } from './api'
import { displayDate } from '../../shared/lib/dates'
import { HabitForm } from './HabitForm'
import { HabitManager } from './HabitManager'
import { useCompletionQueue } from './HabitsSession'

export function HabitsTile({ selected }: { selected: string }) {
  const day = useDay(selected)
  const queue = useCompletionQueue()
  const [panel, setPanel] = useState<'create' | 'manage'>()
  return <section className="module-tile tile-habits habits-tile" aria-label="Привычки">
    <div className="tile-top"><p className="eyebrow">02 / Маленькие шаги</p><button className="text-button" onClick={() => setPanel('manage')}>Управление</button></div>
    <div><h3>Привычки</h3><p className="selected-day">{displayDate(selected, { weekday: 'long', day: 'numeric', month: 'long' })}</p></div>
    {day.isPending ? <p role="status">Загружаем выбранный день…</p> : day.isError
      ? <ErrorNotice message={errorMessage(day.error)} retry={() => { void day.refetch() }} />
      : <>
        <div className="habit-progress" aria-label="Прогресс дня"><strong>{day.data.completed}<span> / {day.data.total}</span></strong>
          <span>{day.data.percent === null ? 'Нет запланированных' : day.data.is_future ? 'Впереди' : `${day.data.percent}% выполнено`}</span></div>
        {!!day.data.total && <progress max={100} value={day.data.percent ?? 0} aria-label="Выполнение привычек" />}
        {!day.data.habits.length ? <div className="empty-copy"><p>{day.data.has_habits ? 'На этот день ничего не запланировано.' : 'Начните с одной небольшой привычки.'}</p>
          <p>{day.data.has_habits ? 'Выберите другую дату или откройте управление привычками.' : 'Задайте свой ритм — мы поможем замечать маленькие шаги.'}</p></div>
          : <ul className="habit-list">{day.data.habits.map(habit => {
            const optimistic = queue.state(habit.id, selected)
            return <li key={habit.id}>
              <label className="habit-row"><input type="checkbox" checked={optimistic ?? habit.completed} disabled={!habit.can_complete}
                onChange={event => queue.set(habit.id, selected, event.target.checked, habit.completed)} />
                <span><strong>{habit.title}</strong>{habit.description && <span className="habit-description">{habit.description}</span>}
                  <small>{scheduleLabel(habit.weekdays)}{habit.archived ? ' · В архиве' : ''}</small></span>
                {optimistic !== undefined && <span className="pending-dot" aria-label="Изменение ожидает сохранения">•</span>}
              </label>
            </li>
          })}</ul>}
        {day.data.is_future && <p className="hint">Будущие даты можно просматривать. Отметки станут доступны в день выполнения.</p>}
      </>}
    {queue.pending && <p role="status" className="hint">Сохраняем изменения… Прогресс обновится после сохранения.</p>}
    {queue.errors.size > 0 && <div className="completion-errors">
      {[...queue.errors].map(([key, message]) => <ErrorNotice key={key}
        message={`Отметка за ${displayDate(key.slice(-10), { day: 'numeric', month: 'long' })}: ${message}`} />)}
      <button className="text-button" onClick={() => queue.dismissErrors()}>Скрыть сообщения</button>
    </div>}
    <Button className="button-secondary add-habit" onClick={() => setPanel('create')}>＋ Добавить привычку</Button>
    {panel === 'create' && <HabitForm onClose={() => setPanel(undefined)} />}
    {panel === 'manage' && <HabitManager onClose={() => setPanel(undefined)} />}
  </section>
}
