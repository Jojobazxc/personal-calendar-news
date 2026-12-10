import type { Profile } from '../features/profile/api'
import { errorMessage } from '../features/profile/api'
import { useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useToday } from '../features/calendar/api'
import { CalendarTile } from '../features/calendar/CalendarTile'
import { HabitsTile } from '../features/habits/HabitsTile'
import { ErrorNotice } from '../shared/ui/ErrorNotice'
import { EntertainmentTiles } from '../features/entertainment/EntertainmentTiles'
import { NewsTile } from '../features/news/NewsTile'
import { DiceTile } from '../features/entertainment/DiceTile'

export function HomePage({ profile }: { profile: Profile }) {
  const current = useToday()
  return <main className="page-width dashboard">
    <section className="greeting"><p className="eyebrow">Личная страница · день за днём</p>
      <h1>Здравствуйте{profile.name ? `, ${profile.name}` : ''}<span className="accent">.</span></h1>
      <p className="lead">Новый день. Ваш ритм. Ваши интересы.</p>
    </section>
    {current.isPending ? <p role="status">Открываем сегодняшний день…</p> : current.isError
      ? <ErrorNotice message={errorMessage(current.error)} retry={() => { void current.refetch() }} />
      : <DayJournal today={current.data.today} birth={profile.birth_date} />}
  </main>
}

function DayJournal({ today, birth }: { today: string; birth: string }) {
  const client = useQueryClient()
  const previousToday = useRef(today)
  useEffect(() => {
    if (previousToday.current !== today) {
      previousToday.current = today
      void client.invalidateQueries({ queryKey: ['habits'] })
      void client.invalidateQueries({ queryKey: ['calendar', 'month'] })
      void client.invalidateQueries({ queryKey: ['entertainment', 'day'] })
    }
  }, [today, client])
  const [selected, setSelected] = useState(today)
  const [month, setMonth] = useState(today.slice(0, 7))
  return <>
    <div className="section-divider"><h2>Ваш день</h2></div>
    <div className="module-grid"><CalendarTile today={today} selected={selected} month={month} onMonth={setMonth} onSelect={setSelected} />
      <HabitsTile selected={selected} /><EntertainmentTiles selected={selected} birth={birth} /><DiceTile /><NewsTile /></div>
  </>
}
