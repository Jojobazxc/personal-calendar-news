import { useMonth } from './api'
import { displayDate, weekLabels } from '../../shared/lib/dates'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage } from '../profile/api'

const states = { empty: 'Нет привычек', none_completed: 'Не выполнены', partial: 'Частично', complete: 'Всё выполнено', future: 'Запланировано' }
export function CalendarTile({ today, selected, month, onMonth, onSelect }: {
  today: string; selected: string; month: string; onMonth: (month: string) => void; onSelect: (date: string) => void
}) {
  const [year, number] = month.split('-').map(Number)
  const data = useMonth(year, number)
  function move(offset: number) {
    const index = year * 12 + number - 1 + offset
    const nextYear = Math.floor(index / 12)
    if (nextYear < 1 || nextYear > 9998) return
    onMonth(`${String(nextYear).padStart(4, '0')}-${String(index % 12 + 1).padStart(2, '0')}`)
  }
  const padding = (new Date(`${month}-01T12:00:00`).getDay() + 6) % 7
  return <section className="module-tile tile-calendar calendar-tile" aria-label="Календарь">
    <div className="tile-top"><p className="eyebrow">01 / Календарь</p>
      <button className="text-button" onClick={() => { onSelect(today); onMonth(today.slice(0, 7)) }}>Сегодня</button></div>
    <div className="calendar-heading">
      <button className="icon-button" aria-label="Предыдущий месяц" disabled={year === 1 && number === 1} onClick={() => move(-1)}>←</button>
      <h3>{displayDate(`${month}-01`, { month: 'long', year: 'numeric' })}</h3>
      <button className="icon-button" aria-label="Следующий месяц" disabled={year === 9998 && number === 12} onClick={() => move(1)}>→</button>
    </div>
    {data.isPending ? <p role="status">Загружаем календарь…</p> : data.isError
      ? <ErrorNotice message={errorMessage(data.error)} retry={() => { void data.refetch() }} />
      : <div className="calendar-grid">
        {weekLabels.map(day => <span className="weekday" key={day}>{day}</span>)}
        {Array.from({ length: padding }, (_, index) => <span key={`blank-${index}`} />)}
        {data.data.days.map(day => <button key={day.date} className={`calendar-day state-${day.state}${day.date === today ? ' is-today' : ''}`}
          aria-label={`${displayDate(day.date, { day: 'numeric', month: 'long' })}: ${states[day.state]}${day.total ? `, ${day.completed} из ${day.total}` : ''}`}
          aria-pressed={day.date === selected} aria-current={day.date === today ? 'date' : undefined} onClick={() => onSelect(day.date)}>
          <span>{Number(day.date.slice(8))}</span><i aria-hidden="true" className="day-indicator" />
        </button>)}
      </div>}
    <div className="calendar-legend"><span><i className="legend-dot state-none_completed" /> Не выполнены</span>
      <span><i className="legend-dot state-partial" /> Часть</span><span><i className="legend-dot state-complete" /> Всё</span></div>
    <p className="hint">Выбран {displayDate(selected, { day: 'numeric', month: 'long' })}. Будущие дни — без оценки выполнения.</p>
  </section>
}
