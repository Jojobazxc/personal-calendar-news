import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AxiosError, type AxiosResponse } from 'axios'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../shared/api/client'
import type { Profile } from '../features/profile/api'
import { Journal } from './App'
import { ThemeToggle } from './ThemeToggle'
import { entertainmentFixture } from '../test/entertainment'

const profile: Profile = {
  name: 'Анна', birth_date: '2000-02-29', interests: ['science'], age: 26, zodiac: 'Рыбы',
  created_at: '2026-01-01T10:00:00Z', updated_at: '2026-01-01T10:00:00Z',
}
function failure(status?: number, data = {}) {
  return new AxiosError('request failed', undefined, undefined, undefined,
    status ? { status, data } as AxiosResponse : undefined)
}
function mockGet(current: Profile | Error) {
  return vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url.startsWith('/entertainment/day/')) return { data: entertainmentFixture(url.split('/').at(-1)) }
    if (url === '/recommendations/preferences') return { data: { categories: [], adaptation_epoch: 0 } }
    if (url === '/recommendations/feed') return { data: { items: [], next_cursor: null, state: { status: 'empty', updating: false, total: 0, source_count: 0, failed_sources: 0, last_success_at: null, can_refresh: true, retry_after: 0 } } }
    if (url === '/entertainment/dice') return { data: { roll: null } }
    if (url === '/calendar/today') return { data: { today: '2026-12-09', timezone: 'Europe/Moscow' } }
    if (url === '/calendar/month') return { data: { today: '2026-12-09', days: [] } }
    if (url.startsWith('/habits/day/')) return { data: { habits: [], total: 0, completed: 0, percent: null, has_habits: false } }
    if (url === '/interest-categories') return { data: [{ id: 'science', label: 'Наука' }, { id: 'travel', label: 'Путешествия' }] }
    if (current instanceof Error) throw current
    return { data: current }
  })
}
function open() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, retryDelay: 0 } } })
  const view = render(<QueryClientProvider client={client}><Journal /></QueryClientProvider>)
  return { ...view, client }
}
afterEach(() => { vi.restoreAllMocks(); localStorage.clear() })

it('opens onboarding only for a missing session and loads categories from API', async () => {
  mockGet(failure(401))
  open()
  expect(await screen.findByRole('heading', { name: 'Настроим ваш журнал' })).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: 'Наука' })).toHaveAttribute('aria-pressed', 'false')
})

it.each([undefined, 503])('keeps network/server errors distinct from onboarding (%s)', async status => {
  mockGet(failure(status))
  open()
  expect(await screen.findByRole('heading', { name: 'Не удалось открыть журнал' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Открыть мой журнал/ })).not.toBeInTheDocument()
  mockGet(profile)
  fireEvent.click(screen.getByRole('button', { name: 'Повторить' }))
  expect(await screen.findByRole('heading', { name: /Здравствуйте, Анна/ })).toBeInTheDocument()
})

it('creates a profile once, blocks duplicate submission and opens the journal', async () => {
  mockGet(failure(401))
  let complete!: (value: { data: Profile }) => void
  const request = vi.spyOn(api, 'request').mockImplementation(() => new Promise(resolve => { complete = resolve }))
  open()
  const button = await screen.findByRole('button', { name: /Открыть мой журнал/ })
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.change(screen.getByLabelText(/Как к вам обращаться/), { target: { value: 'Анна' } })
  fireEvent.change(screen.getByLabelText(/Дата рождения/), { target: { value: '2000-02-29' } })
  fireEvent.click(screen.getByRole('button', { name: 'Наука' }))
  fireEvent.click(button)
  fireEvent.submit(button.closest('form')!)
  await waitFor(() => expect(screen.getByRole('button', { name: /Сохраняем/ })).toBeDisabled())
  expect(request).toHaveBeenCalledTimes(1)
  expect(request).toHaveBeenCalledWith({ method: 'POST', url: '/profile', data: {
    name: 'Анна', birth_date: '2000-02-29', interests: ['science'],
  } })
  mockGet(profile)
  complete({ data: profile })
  expect(await screen.findByRole('heading', { name: /Здравствуйте, Анна/ })).toBeInTheDocument()
  expect(await screen.findByRole('heading', { name: 'Новости для вас' })).toBeInTheDocument()
  expect(localStorage.length).toBe(0)
})

it('restores profile, shows derived facts and saves edits in the query cache', async () => {
  mockGet(profile)
  const updated = { ...profile, name: 'Аня', interests: ['science', 'travel'] }
  const request = vi.spyOn(api, 'request').mockResolvedValue({ data: updated })
  open()
  fireEvent.click(await screen.findByRole('button', { name: /Мой профиль/ }))
  expect(screen.getByText('Рыбы')).toBeInTheDocument()
  expect(screen.getByText('26')).toBeInTheDocument()
  expect(screen.getByLabelText(/Дата рождения/)).toHaveValue('2000-02-29')
  fireEvent.change(screen.getByLabelText(/Как к вам обращаться/), { target: { value: 'Аня' } })
  fireEvent.click(await screen.findByRole('button', { name: 'Путешествия' }))
  fireEvent.click(screen.getByRole('button', { name: /Сохранить изменения/ }))
  expect(await screen.findByRole('heading', { name: /Здравствуйте, Аня/ })).toBeInTheDocument()
  expect(request.mock.calls[0][0].method).toBe('PUT')
  fireEvent.click(screen.getByRole('button', { name: /Мой профиль/ }))
  expect(screen.getByLabelText(/Как к вам обращаться/)).toHaveValue('Аня')
  expect(screen.getByRole('button', { name: 'Путешествия' })).toHaveAttribute('aria-pressed', 'true')
})

it('shows backend field validation and preserves form input', async () => {
  mockGet(failure(401))
  vi.spyOn(api, 'request').mockRejectedValue(failure(422, { error: {
    message: 'Некорректные данные', details: [{ location: ['body', 'birth_date'], message: 'Дата рождения не может быть в будущем' }],
  } }))
  open()
  const button = await screen.findByRole('button', { name: /Открыть мой журнал/ })
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.change(screen.getByLabelText(/Дата рождения/), { target: { value: '2099-01-01' } })
  fireEvent.click(button)
  expect(await screen.findByText('Дата рождения не может быть в будущем')).toBeInTheDocument()
  expect(screen.getByLabelText(/Дата рождения/)).toHaveValue('2099-01-01')
  expect(screen.getByLabelText(/Дата рождения/)).toHaveAttribute('aria-invalid', 'true')
})

it('shows category failure with retry instead of submitting an incomplete form', async () => {
  vi.spyOn(api, 'get').mockImplementation(async url => { throw failure(url === '/profile' ? 401 : 503) })
  open()
  expect(await screen.findByText('Не удалось загрузить интересы.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /Открыть мой журнал/ })).toBeDisabled()
})

it('switches theme and persists only the appearance preference', () => {
  document.documentElement.dataset.theme = 'light'
  const view = render(<ThemeToggle />)
  fireEvent.click(screen.getByRole('button', { name: 'Включить тёмную тему' }))
  expect(document.documentElement.dataset.theme).toBe('dark')
  expect(localStorage.getItem('journal-theme')).toBe('dark')
  view.unmount()
  render(<ThemeToggle />)
  fireEvent.click(screen.getByRole('button', { name: 'Включить светлую тему' }))
  expect(localStorage.getItem('journal-theme')).toBe('light')
})

it.each([undefined, 503, 429])('preserves the form when saving fails (%s)', async status => {
  mockGet(failure(401))
  vi.spyOn(api, 'request').mockRejectedValue(failure(status))
  open()
  const button = await screen.findByRole('button', { name: /Открыть мой журнал/ })
  await waitFor(() => expect(button).toBeEnabled())
  fireEvent.change(screen.getByLabelText(/Дата рождения/), { target: { value: '2000-02-29' } })
  fireEvent.click(button)
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByLabelText(/Дата рождения/)).toHaveValue('2000-02-29')
  await waitFor(() => expect(button).toBeEnabled())
})

it('returns to onboarding if the session expires while editing', async () => {
  const get = mockGet(profile)
  vi.spyOn(api, 'request').mockRejectedValue(failure(401))
  open()
  fireEvent.click(await screen.findByRole('button', { name: /Мой профиль/ }))
  get.mockImplementation(async url => {
    if (url === '/profile') throw failure(401)
    return { data: [{ id: 'science', label: 'Наука' }] }
  })
  await waitFor(() => expect(screen.getByRole('button', { name: /Сохранить изменения/ })).toBeEnabled())
  fireEvent.click(screen.getByRole('button', { name: /Сохранить изменения/ }))
  expect(await screen.findByRole('heading', { name: 'Настроим ваш журнал' })).toBeInTheDocument()
  expect(screen.getByLabelText(/Дата рождения/)).toHaveValue('')
})

it('cancels logout without changing the profile or sending a request', async () => {
  mockGet(profile)
  const post = vi.spyOn(api, 'post')
  open()
  fireEvent.click(await screen.findByRole('button', { name: /Мой профиль/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Выйти из профиля' }))
  expect(screen.getByRole('dialog')).toHaveTextContent('Вы потеряете доступ')
  fireEvent.click(screen.getByRole('button', { name: 'Остаться' }))
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Выйти из профиля' })).toHaveFocus()
  expect(post).not.toHaveBeenCalled()
  expect(screen.getByLabelText(/Как к вам обращаться/)).toHaveValue('Анна')
})

it('clears user cache, aborts in-flight requests and retains theme after logout', async () => {
  const get = mockGet(profile)
  let complete!: (value: { status: number }) => void
  const post = vi.spyOn(api, 'post').mockImplementation(() => new Promise(resolve => { complete = resolve }))
  const { client } = open()
  localStorage.setItem('journal-theme', 'dark')
  fireEvent.click(await screen.findByRole('button', { name: /Мой профиль/ }))
  client.setQueryData(['private-data'], { name: 'Анна' })
  let aborted = false
  void client.fetchQuery({ queryKey: ['private-pending'], queryFn: ({ signal }) => new Promise((_resolve, reject) => {
    signal.addEventListener('abort', () => { aborted = true; reject(new Error('cancelled')) })
  }) }).catch(() => {})
  fireEvent.click(screen.getByRole('button', { name: 'Выйти из профиля' }))
  const confirm = screen.getByRole('button', { name: 'Выйти и потерять доступ' })
  fireEvent.click(confirm)
  fireEvent.click(confirm)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Выходим…' })).toBeDisabled())
  expect(post).toHaveBeenCalledTimes(1)
  get.mockImplementation(async url => {
    if (url === '/profile') throw failure(401)
    return { data: [{ id: 'science', label: 'Наука' }] }
  })
  complete({ status: 204 })
  expect(await screen.findByRole('heading', { name: 'Настроим ваш журнал' })).toBeInTheDocument()
  expect(client.getQueryData(['private-data'])).toBeUndefined()
  expect(client.getQueryData(['private-pending'])).toBeUndefined()
  expect(aborted).toBe(true)
  expect(localStorage.getItem('journal-theme')).toBe('dark')
  expect(screen.getByLabelText(/Как к вам обращаться/)).toHaveValue('')
})

it('preserves profile, unsaved edits and cache when logout fails', async () => {
  mockGet(profile)
  vi.spyOn(api, 'post').mockRejectedValue(failure())
  const { client } = open()
  fireEvent.click(await screen.findByRole('button', { name: /Мой профиль/ }))
  fireEvent.change(screen.getByLabelText(/Как к вам обращаться/), { target: { value: 'Черновик' } })
  fireEvent.click(screen.getByRole('button', { name: 'Выйти из профиля' }))
  fireEvent.click(screen.getByRole('button', { name: 'Выйти и потерять доступ' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Не удалось связаться с сервером')
  expect(client.getQueryData(['profile'])).toEqual(profile)
  fireEvent.click(screen.getByRole('button', { name: 'Остаться' }))
  expect(screen.getByLabelText(/Как к вам обращаться/)).toHaveValue('Черновик')
})
