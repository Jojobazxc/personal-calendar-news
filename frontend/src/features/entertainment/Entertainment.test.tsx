import { StrictMode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { AxiosError } from 'axios'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { entertainmentFixture, drawnFixture } from '../../test/entertainment'
import { EntertainmentSession } from './EntertainmentSession'
import { EntertainmentTiles } from './EntertainmentTiles'
import { DiceTile } from './DiceTile'

function wrapper({ children }: { children: React.ReactNode }) {
  return <StrictMode><QueryClientProvider client={client}><EntertainmentSession>{children}</EntertainmentSession></QueryClientProvider></StrictMode>
}
let client: QueryClient
function open(element: React.ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(element, { wrapper })
}
afterEach(() => { client?.clear(); vi.restoreAllMocks() })

it('shows three closed choices, never draws automatically, then reveals the server card once', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: entertainmentFixture() })
  const post = vi.spyOn(api, 'post').mockResolvedValue({ data: drawnFixture })
  open(<EntertainmentTiles selected="2026-12-09" birth="2000-02-29" />)
  const choice = await screen.findByRole('button', { name: 'Выбрать карту 2' })
  expect(screen.getAllByRole('button', { name: /Выбрать карту/ })).toHaveLength(3)
  expect(screen.queryByText('Звезда')).not.toBeInTheDocument()
  expect(post).not.toHaveBeenCalled()
  fireEvent.click(choice); fireEvent.click(choice)
  expect(post).toHaveBeenCalledTimes(1)
  expect(await screen.findByRole('img', { name: /Старший аркан 17: Звезда/ })).toHaveAttribute('src', '/api/v1/entertainment/assets/17.svg')
  expect(screen.queryByRole('button', { name: /Выбрать карту/ })).not.toBeInTheDocument()
})

it('uses the date and birth date in cache keys and never shows the previous day while loading', async () => {
  let resolve!: (value: unknown) => void
  const get = vi.spyOn(api, 'get').mockResolvedValueOnce({ data: entertainmentFixture() })
    .mockImplementationOnce(() => new Promise(done => { resolve = done }))
    .mockResolvedValue({ data: { ...entertainmentFixture('2026-12-10'), horoscope: { ...entertainmentFixture().horoscope, sign: 'Овен', text: 'Другой знак.' } } })
  const view = open(<EntertainmentTiles selected="2026-12-09" birth="2000-02-29" />)
  await screen.findByText('Тестовая установка.')
  view.rerender(<EntertainmentTiles selected="2026-12-10" birth="2000-02-29" />)
  expect(screen.queryByText('Тестовая установка.')).not.toBeInTheDocument()
  expect(screen.queryByText('Тестовый текст гороскопа.')).not.toBeInTheDocument()
  resolve({ data: { ...entertainmentFixture('2026-12-10'), affirmation: { id: 'b', text: 'Новая дата.' } } })
  await screen.findByText('Новая дата.')
  view.rerender(<EntertainmentTiles selected="2026-12-10" birth="2000-03-21" />)
  expect(await screen.findByText('Другой знак.')).toBeInTheDocument()
  expect(get).toHaveBeenCalledTimes(3)
})

it.each(['past', 'future'] as const)('disables drawing on a %s date', async status => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: { ...entertainmentFixture(), tarot: {
    ...entertainmentFixture().tarot, status, can_draw: false, message: 'Выбор недоступен.' } } })
  const post = vi.spyOn(api, 'post')
  open(<EntertainmentTiles selected="2026-12-09" birth="2000-02-29" />)
  expect(await screen.findByRole('button', { name: 'Выбрать карту 1' })).toBeDisabled()
  expect(post).not.toHaveBeenCalled()
})

it('shows an empty die and recovers an unknown roll using its original operation ID', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: { roll: null } })
  const result = { operation_id: 'a', result: 6, created_at: '2026-12-09T10:00:00Z' }
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(new AxiosError('network'))
    .mockResolvedValue({ data: { roll: result, latest_roll: result } })
  vi.spyOn(window, 'matchMedia').mockReturnValue({ matches: true } as MediaQueryList)
  open(<DiceTile />)
  expect(await screen.findByRole('img', { name: 'Кубик ещё не брошен' })).toBeInTheDocument()
  expect(screen.queryByText(/Последний результат:/)).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Бросить кубик' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Проверить бросок' }))
  expect(await screen.findByRole('img', { name: 'На кубике 6' })).toBeInTheDocument()
  expect(post.mock.calls[0][1]).toEqual(post.mock.calls[1][1])
  await waitFor(() => expect(screen.getByRole('button', { name: 'Бросить ещё раз' })).toBeEnabled())
})
