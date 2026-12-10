import type { EntertainmentDay } from '../features/entertainment/api'

// API fixtures for tests only. Runtime text and results always come from the backend.
export function entertainmentFixture(day = '2026-12-09'): EntertainmentDay {
  return { date: day, today: '2026-12-09', affirmation: { id: 'a', text: 'Тестовая установка.' },
    horoscope: { id: 'h', text: 'Тестовый текст гороскопа.', sign: 'Рыбы', sign_id: 'pisces', symbol: '♓' },
    tarot: { status: 'available', can_draw: true, message: 'Выберите одну из трёх карт.', card: null, selected_position: null } }
}
export const drawnFixture = { status: 'drawn' as const, can_draw: false, message: 'Карта сохранена.', selected_position: 2,
  card: { id: 17, number: 17, name: 'Звезда', interpretation: 'Тестовая интерпретация.', image_url: '/api/v1/entertainment/assets/17.svg' } }
