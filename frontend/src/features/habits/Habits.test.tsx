import { RecommendationsSession } from '../recommendations/RecommendationsSession'
import { StrictMode, useState } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { HabitsSession } from './HabitsSession'
import { HabitForm } from './HabitForm'
import { HomePage } from '../../pages/HomePage'
import { HabitManager } from './HabitManager'
import { HabitsTile } from './HabitsTile'
import { AxiosError } from 'axios'
import type { Habit } from './api'
import { EntertainmentSession } from '../entertainment/EntertainmentSession'
import { entertainmentFixture } from '../../test/entertainment'

const profile = { name: 'Анна', birth_date: '2000-01-01', age: 26, zodiac: 'Козерог', interests: [], created_at: '', updated_at: '' }
const habit: Habit = { id: 'a', title: 'Книга', description: null, starts_on: '2026-12-09', archived_on: null,
  schedule: { weekdays: [1, 2, 3, 4, 5, 6, 7], effective_from: '2026-12-09' },
  pending_schedule: { weekdays: [4, 6], effective_from: '2026-12-10' } }
function open(children: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<StrictMode><QueryClientProvider client={client}><HabitsSession><EntertainmentSession><RecommendationsSession>{children}</RecommendationsSession></EntertainmentSession></HabitsSession></QueryClientProvider></StrictMode>)
}
afterEach(() => vi.restoreAllMocks())

it('defaults to daily, validates custom days, and prevents duplicate form submissions', async () => {
  let resolve!: (value: unknown) => void
  const request = vi.spyOn(api, 'request').mockImplementation(() => new Promise(done => { resolve = done }))
  const close = vi.fn()
  open(<HabitForm onClose={close} />)
  expect(screen.getByLabelText('Каждый день')).toBeChecked()
  fireEvent.change(screen.getByLabelText('Название'), { target: { value: 'Читать' } })
  fireEvent.click(screen.getByLabelText('В определённые дни'))
  for (const button of within(screen.getByLabelText('Дни недели')).getAllByRole('button')) fireEvent.click(button)
  fireEvent.click(screen.getByRole('button', { name: 'Создать привычку' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Выберите хотя бы один')
  expect(request).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Чт' }))
  fireEvent.click(screen.getByRole('button', { name: 'Сб' }))
  const submit = screen.getByRole('button', { name: 'Создать привычку' })
  fireEvent.click(submit); fireEvent.submit(submit.closest('form')!)
  expect(request).toHaveBeenCalledTimes(1)
  expect(request.mock.calls[0][0].data).toMatchObject({ weekdays: [4, 6] })
  expect(screen.getByRole('button', { name: 'Сохраняем…' })).toBeDisabled()
  resolve({ data: {} })
  await waitFor(() => expect(close).toHaveBeenCalledOnce())
})

it('shows current and queued schedules while editing and preserves failed input', async () => {
  vi.spyOn(api, 'request').mockRejectedValue(new Error('offline'))
  open(<HabitForm habit={habit} onClose={vi.fn()} />)
  expect(screen.getByText('Сейчас: Каждый день.')).toBeInTheDocument()
  expect(screen.getByText('Уже запланировано на завтра: Чт, Сб.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Чт' })).toHaveAttribute('aria-pressed', 'true')
  fireEvent.change(screen.getByLabelText('Название'), { target: { value: 'Черновик' } })
  fireEvent.click(screen.getByRole('button', { name: 'Сохранить привычку' }))
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByLabelText('Название')).toHaveValue('Черновик')
})

it('keeps selection when changing months, shows a loading state for a new day and returns to server today', async () => {
  let resolveDay!: (value: unknown) => void
  const get = vi.spyOn(api, 'get').mockImplementation(async (url, options) => {
    if (url === '/recommendations/feed') return { data: { items: [], next_cursor: null, state: { status: 'empty', updating: false, total: 0, source_count: 0, failed_sources: 0, last_success_at: null, can_refresh: true, retry_after: 0 } } }
    if (url.startsWith('/entertainment/day/')) return { data: entertainmentFixture(url.split('/').at(-1)) }
    if (url === '/entertainment/dice') return { data: { roll: null } }
    if (url === '/calendar/today') return { data: { today: '2026-12-09', timezone: 'Europe/Moscow' } }
    if (url === '/calendar/month') {
      const month = (options?.params as { month: number })?.month === 1 ? '2027-01' : '2026-12'
      return { data: { today: '2026-12-09', days: [{ date: `${month}-09`, state: 'empty', total: 0, completed: 0 }] } }
    }
    if (url === '/habits/day/2027-01-09') return new Promise(resolve => { resolveDay = resolve })
    return { data: { habits: [], total: 0, completed: 0, percent: null, has_habits: false } }
  })
  open(<HomePage profile={profile} />)
  await screen.findByRole('button', { name: /9 декабря:/ })
  fireEvent.click(screen.getByRole('button', { name: 'Следующий месяц' }))
  await screen.findByRole('button', { name: /9 января:/ })
  expect(get).not.toHaveBeenCalledWith('/habits/day/2027-01-09', expect.anything())
  fireEvent.click(screen.getByRole('button', { name: /9 января:/ }))
  expect(screen.getByText('Загружаем выбранный день…')).toBeInTheDocument()
  expect(screen.queryByText('Начните с одной небольшой привычки.')).not.toBeInTheDocument()
  resolveDay({ data: { habits: [], total: 0, completed: 0, percent: null, has_habits: true } })
  expect(await screen.findByText('На этот день ничего не запланировано.')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Сегодня' }))
  expect(await screen.findByRole('button', { name: /9 декабря:/ })).toHaveAttribute('aria-pressed', 'true')
})

it('manages all active habits and confirms archive once while preserving history warning', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: [habit] })
  let resolve!: (value: unknown) => void
  const post = vi.spyOn(api, 'post').mockImplementation(() => new Promise(done => { resolve = done }))
  open(<HabitManager onClose={vi.fn()} />)
  fireEvent.click(await screen.findByRole('button', { name: 'В архив' }))
  expect(screen.getByText(/История выполнения сохранится/)).toBeInTheDocument()
  const button = screen.getByRole('button', { name: 'В архив' })
  fireEvent.click(button); fireEvent.click(button)
  expect(post).toHaveBeenCalledTimes(1)
  expect(screen.getByRole('button', { name: 'Архивируем…' })).toBeDisabled()
  resolve({ status: 204 })
  await screen.findByRole('heading', { name: 'Все активные привычки' })
})

it('shows a failed original-date write even after the selected date has changed', async () => {
  let reject!: (error: unknown) => void
  vi.spyOn(api, 'get').mockImplementation(async url => ({ data: {
    total: url.endsWith('09') ? 1 : 0, completed: 0, percent: 0, has_habits: true,
    habits: url.endsWith('09') ? [{ id: 'a', title: 'Книга', weekdays: [3], completed: false, can_complete: true }] : [],
  } }))
  const put = vi.spyOn(api, 'put').mockImplementation(() => new Promise((_resolve, no) => { reject = no }))
  function SwitchingDay() {
    const [selected, setSelected] = useState('2026-12-09')
    return <><button onClick={() => setSelected('2026-12-10')}>Другая дата</button><HabitsTile selected={selected} /></>
  }
  open(<SwitchingDay />)
  fireEvent.click(await screen.findByRole('checkbox', { name: /Книга/ }))
  await waitFor(() => expect(put).toHaveBeenCalledOnce())
  fireEvent.click(screen.getByRole('button', { name: 'Другая дата' }))
  await screen.findByText('На этот день ничего не запланировано.')
  reject(new AxiosError('network'))
  expect(await screen.findByRole('alert')).toHaveTextContent('Отметка за 9 декабря: Не удалось связаться')
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Скрыть сообщения' }))
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})
