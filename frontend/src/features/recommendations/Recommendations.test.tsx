import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../../shared/api/client'
import { NewsTile } from '../news/NewsTile'
import { RecommendationsSession } from './RecommendationsSession'
import { PreferencesPanel } from './PreferencesPanel'
import type { Preference, Ranking } from './api'

const preference: Preference = { category_id: 'science', category: 'Наука', likes_count: 3, dislikes_count: 0,
  selected: true, base_weight: .65, adaptation: .11538461538461539, preference: .7653846153846154, indicator_percent: 76.53846153846155, influence: 'positive' }
const ranking: Ranking = { ...preference, age_hours: 6, freshness: .875, score: 83.11538461538461,
  freshness_points: 52.5, preference_points: 30.615384615384617, display_score: 83.12, display_freshness_points: 52.5,
  display_preference_points: 30.62, diversity_promoted: true,
  explanations: ['Новость опубликована 6 часов назад.', 'Категория входит в ваши интересы.', 'Новость поднята для разнообразия категорий в ленте.'] }
function open(component: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><RecommendationsSession>{component}</RecommendationsSession></QueryClientProvider>)
}
afterEach(() => vi.restoreAllMocks())

it('renders human explanations but keeps technical ratings out of the interface', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ data: { items: [{ id:'a', title:'Реальная тема', category:'Наука', category_id:'science',
    source:'Издание', url:'https://example.org/a', published_at:'2026-12-09T06:00:00Z', reaction:'like', ranking }],
    next_cursor:null, computed_at:'2026-12-09T12:00:00Z', adaptation_epoch:0,
    state:{status:'available',updating:false,can_refresh:true,retry_after:0,failed_sources:0,source_count:2} } })
  open(<NewsTile />)
  const button = await screen.findByRole('button', { name:'Интересно' })
  expect(button).toHaveAttribute('aria-pressed','true')
  fireEvent.click(screen.getByText('Почему эта новость?'))
  expect(screen.queryByText(/Рейтинг:/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Баллы за свежесть:/)).not.toBeInTheDocument()
  expect(screen.getByText('Новость поднята для разнообразия категорий в ленте.')).toBeInTheDocument()
  fireEvent.click(button)
  expect(button).toHaveAttribute('aria-pressed','false')
})

it('shows only server-selected topics without metrics and confirms reset explicitly', async () => {
  const categories = ['Технологии','Автомобили','Наука','Спорт','Экономика','Культура','Путешествия','Общество','Здоровье']
    .map((category,index) => ({ ...preference, category, category_id:String(index) }))
  let epoch = 4
  vi.spyOn(api, 'get').mockImplementation(async url => ({ data: url.includes('/feed') ? {items:[],next_cursor:null} : { categories,
    highlights:categories.slice(0,2).map(item=>({category_id:item.category_id,category:item.category,icon:'◇',explanation:'Вы выбрали эту тему в интересах.'})),
    summary:epoch===4?'Учли ваши оценки.':'Подборка пока основывается на выбранных интересах.', equal_priority_note:null, adaptation_epoch:epoch } }))
  const post = vi.spyOn(api, 'post').mockImplementation(async () => { epoch = 5; return { data:{ adaptation_epoch:5 } } })
  open(<PreferencesPanel />)
  await screen.findByRole('heading',{name:'Автомобили'})
  expect(screen.queryByRole('heading',{name:'Здоровье'})).not.toBeInTheDocument()
  expect(screen.queryAllByRole('progressbar')).toHaveLength(0)
  expect(screen.queryByText('Базовый вес')).not.toBeInTheDocument()
  fireEvent.click(screen.getByRole('button',{name:'Сбросить адаптацию'}))
  expect(post).not.toHaveBeenCalled()
  expect(screen.getByText(/Выбранные вами интересы останутся неизменными/)).toBeInTheDocument()
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button',{name:'Отмена'}))
  expect(post).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button',{name:'Сбросить адаптацию'}))
  await act(async () => fireEvent.click(screen.getByRole('button',{name:'Подтвердить сброс'})))
  await waitFor(() => expect(post).toHaveBeenCalledTimes(1))
  expect(post).toHaveBeenCalledWith('/recommendations/reset', undefined, {headers:{'X-Adaptation-Epoch':4}})
  expect(await screen.findByText('Накопленная адаптация сброшена. Выбранные интересы сохранены.')).toBeInTheDocument()
  await screen.findByText('Подборка пока основывается на выбранных интересах.')
})

it('shows the server initial state instead of inventing three categories',async()=>{
  vi.spyOn(api,'get').mockResolvedValue({data:{categories:[],highlights:[],summary:'Выберите интересы или отмечайте новости.',equal_priority_note:null,adaptation_epoch:0}})
  const {container}=open(<PreferencesPanel />)
  await screen.findByText('Выберите интересы или отмечайте новости.')
  expect(container.querySelectorAll('.preference-card')).toHaveLength(0)
})
