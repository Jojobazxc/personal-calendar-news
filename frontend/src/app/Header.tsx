import { ThemeToggle } from './ThemeToggle'
import { useToday } from '../features/calendar/api'
import { displayDate } from '../shared/lib/dates'

export function Header({ onSettings, onHome }: { onSettings?: () => void; onHome: () => void }) {
  const current = useToday(Boolean(onSettings))
  const date = current.data?.today ? displayDate(current.data.today, { day: 'numeric', month: 'long', weekday: 'long' }) : 'Ваш личный журнал'
  return <header className="site-header">
    <button className="wordmark" onClick={onHome}>Личный календарь <span>и новости</span></button>
    <span className="header-date">{date}</span>
    <nav aria-label="Управление журналом"><ThemeToggle />
      {onSettings && <button className="settings-link" onClick={onSettings}>Мой профиль <span aria-hidden="true">↗</span></button>}
    </nav>
  </header>
}
