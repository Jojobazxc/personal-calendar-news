import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { displayDate } from '../../shared/lib/dates'
import { errorMessage } from '../profile/api'
import { useEntertainmentDay, type EntertainmentDay } from './api'
import { useEntertainmentActions } from './EntertainmentSession'
import { useEffect } from 'react'

const disclaimer = 'Развлекательный текст для настроения и размышлений.'
export function EntertainmentTiles({ selected, birth }: { selected: string; birth: string }) {
  const day = useEntertainmentDay(selected, birth)
  const content = day.isPending ? <p role="status">Открываем выбранный день…</p> : day.isError
    ? <ErrorNotice message={errorMessage(day.error)} retry={() => { void day.refetch() }} /> : null
  return <>
    <section className="module-tile tile-affirmation entertainment-tile" aria-label="Установка дня">
      <div className="tile-top"><p className="eyebrow">03 / Небольшой ориентир</p><span className="tile-number">Aa</span></div>
      <h3 className="sr-only">Установка дня</h3>
      {content ?? <blockquote className="affirmation-text" key={day.data!.affirmation.id}>{day.data!.affirmation.text}</blockquote>}
      <div className="entertainment-caption"><span>{displayDate(selected, { day: 'numeric', month: 'long' })}</span><small>{disclaimer}</small></div>
    </section>
    <section className="module-tile tile-horoscope entertainment-tile" aria-label="Гороскоп">
      <div className="tile-top"><p className="eyebrow">04 / Знаки и истории</p><span className="tile-number">✧</span></div>
      {content ?? <><div className="horoscope-heading"><span className="zodiac-symbol" aria-hidden="true">{day.data!.horoscope.symbol}{'\uFE0E'}</span>
        <div><h3>{day.data!.horoscope.sign}</h3><span className="hint">{displayDate(selected, { day: 'numeric', month: 'long' })}</span></div></div>
        <p className="horoscope-text">{day.data!.horoscope.text}</p></>}
      <small className="entertainment-disclaimer">{disclaimer} Это не астрологический прогноз.</small>
    </section>
    <TarotTile selected={selected} day={day.data} loading={day.isPending} error={day.isError ? content : null} />
  </>
}

function CardBack() {
  return <svg viewBox="0 0 100 156" aria-hidden="true" className="card-back-art">
    <rect x="6" y="6" width="88" height="144" rx="5" /><rect x="11" y="11" width="78" height="134" rx="3" />
    <path d="M50 36 76 78 50 120 24 78Z M50 45v66M31 78h38" />
    <circle cx="50" cy="78" r="17" /><circle cx="50" cy="78" r="7" />
    <path d="m50 16 4 7-4 7-4-7ZM18 69v18m64-18v18" />
  </svg>
}

function TarotTile({ selected, day, loading, error }: {
  selected: string; day?: EntertainmentDay; loading: boolean; error: React.ReactNode
}) {
  const { actions, state, coolingDown } = useEntertainmentActions(`tarot:${selected}`)
  const tarot = day?.tarot
  useEffect(() => { if (tarot?.card) actions.confirmTarot(selected) }, [actions, selected, tarot?.card, state.pending])
  const reduceMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
  return <section className="module-tile tile-tarot entertainment-tile" aria-label="Карты Таро">
    <div className="tile-top"><p className="eyebrow">05 / Пауза для размышлений</p><span className="tile-number">✦</span></div>
    <div><h3>Карта дня</h3><p>{displayDate(selected, { day: 'numeric', month: 'long' })}</p></div>
    {loading ? <p role="status">Открываем выбранный день…</p> : error || !tarot ? error : <>
      {tarot.card ? <div className={`tarot-revealed${state.pending ? ' is-revealing' : ''}`} key={`${selected}:${tarot.card.id}`}>
        <img src={tarot.card.image_url} alt={`Старший аркан ${tarot.card.number}: ${tarot.card.name}`} width="180" height="280" />
        <div><span className="eyebrow">Старший аркан · {tarot.card.number}</span><h4>{tarot.card.name}</h4><p>{tarot.card.interpretation}</p></div>
      </div> : <div className="tarot-choices" aria-label="Три закрытые карты" aria-busy={state.pending}>
        {[1, 2, 3].map(position => <button key={position} className="tarot-back" disabled={!tarot.can_draw || state.pending || coolingDown}
          aria-label={`Выбрать карту ${position}`} onClick={() => { void actions.draw(selected, position, reduceMotion() ? 0 : 550) }}>
          <CardBack /><span>{['I', 'II', 'III'][position - 1]}</span>
        </button>)}
      </div>}
      {state.pending && <p role="status" className="hint">Сохраняем выбор…</p>}
      <p className="tarot-message">{tarot.message}</p>
      {state.error && <ErrorNotice message={`${state.error}${state.uncertain ? ' Результат пока неизвестен. Повторный выбор вернёт уже сохранённую карту, если она получена.' : ''}`} />}
      <details className="tarot-rules"><summary>Как это работает</summary><p>Выбор доступен только сегодня по времени сервера. Одна карта на профиль в день. После выбора изменить её нельзя. Прошлые карты можно читать в календаре; получать карты за пропущенные и будущие даты нельзя.</p></details>
    </>}
    <small className="entertainment-disclaimer">Таро — игра с образами, а не предсказание событий.</small>
    {actions.otherDateErrors(selected).map(item => <ErrorNotice key={item.day}
      message={`Выбор за ${displayDate(item.day, { day: 'numeric', month: 'long' })}: ${item.message} Вернитесь к этой дате, чтобы проверить результат.`} />)}
  </section>
}
