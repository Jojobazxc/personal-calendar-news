import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { Button } from '../../shared/ui/Button'
import { errorMessage } from '../profile/api'
import { useDice } from './api'
import { useEntertainmentActions } from './EntertainmentSession'
import { useEffect } from 'react'

const pips: Record<number, number[]> = { 1: [5], 2: [1, 9], 3: [1, 5, 9], 4: [1, 3, 7, 9], 5: [1, 3, 5, 7, 9], 6: [1, 3, 4, 6, 7, 9] }
export function DiceTile() {
  const dice = useDice()
  const { actions, state, coolingDown } = useEntertainmentActions()
  const roll = dice.data?.roll
  useEffect(() => { if (roll) actions.confirmRoll(roll.operation_id) }, [actions, roll, state.pending])
  return <section className="module-tile tile-dice entertainment-tile" aria-label="Виртуальный кубик">
    <div className="tile-top"><p className="eyebrow">06 / Немного случайности</p><span className="tile-number">↻</span></div>
    <div><h3>Бросить кубик</h3><p>Не зависит от даты календаря</p></div>
    {dice.isPending ? <p role="status">Загружаем последний бросок…</p> : dice.isError
      ? <ErrorNotice message={errorMessage(dice.error)} retry={() => { void dice.refetch() }} />
      : <div className="dice-stage">
        <div className={`die-face${state.pending ? ' is-rolling' : ''}`} role="img" aria-label={state.pending ? 'Кубик вращается' : roll ? `На кубике ${roll.result}` : 'Кубик ещё не брошен'}>
          {roll ? Array.from({ length: 9 }, (_, index) => <i key={index} className={pips[roll.result].includes(index + 1) ? 'pip visible' : 'pip'} />) : <span className="die-empty">—</span>}
        </div>
        <p role="status" className="dice-result">{state.pending ? 'Бросаем…' : roll ? `Последний результат: ${roll.result}` : 'Первый бросок ещё впереди'}</p>
      </div>}
    {state.error && <ErrorNotice message={`${state.error}${state.uncertain ? ' Ответ потерян: нажмите «Проверить бросок». Будет повторена та же операция, без нового броска.' : ''}`} />}
    <Button className="button-secondary" disabled={dice.isPending || dice.isError || state.pending || coolingDown}
      onClick={() => { void actions.roll(window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 550) }}>
      {state.pending ? 'Бросаем…' : state.uncertain ? 'Проверить бросок' : state.operationId ? 'Повторить бросок' : roll ? 'Бросить ещё раз' : 'Бросить кубик'}
    </Button>
    <small className="entertainment-disclaimer">Случайное число от 1 до 6. Развлекательная игра.</small>
  </section>
}
