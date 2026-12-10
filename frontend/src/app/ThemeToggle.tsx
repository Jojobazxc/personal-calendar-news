import { useState } from 'react'

export function ThemeToggle() {
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme || 'light')
  function toggle() {
    const next = theme === 'light' ? 'dark' : 'light'
    document.documentElement.dataset.theme = next
    try { localStorage.setItem('journal-theme', next) } catch { /* Storage may be disabled. */ }
    setTheme(next)
  }
  return <button className="theme-toggle" onClick={toggle}
    aria-label={theme === 'light' ? 'Включить тёмную тему' : 'Включить светлую тему'}>
    <span aria-hidden="true">{theme === 'light' ? '◐' : '◑'}</span>
    <span>{theme === 'light' ? 'Тёмная тема' : 'Светлая тема'}</span>
  </button>
}
