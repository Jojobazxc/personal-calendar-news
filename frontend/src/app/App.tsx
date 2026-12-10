import { useEffect, useRef, useState } from 'react'
import { QueryClientProvider, useQueryClient } from '@tanstack/react-query'
import { HomePage } from '../pages/HomePage'
import { OnboardingPage } from '../pages/OnboardingPage'
import { ProfileSettingsPage } from '../pages/ProfileSettingsPage'
import { errorMessage, isMissingProfile, profileKey, useProfile, type Profile } from '../features/profile/api'
import { ErrorNotice } from '../shared/ui/ErrorNotice'
import { Header } from './Header'
import { queryClient } from './queryClient'
import { HabitsSession, useCompletionQueue } from '../features/habits/HabitsSession'
import { EntertainmentSession, useEntertainmentActions } from '../features/entertainment/EntertainmentSession'
import { RecommendationsSession, useReactionQueue } from '../features/recommendations/RecommendationsSession'

export function Journal() {
  const [session, setSession] = useState(0)
  return <HabitsSession key={session}><EntertainmentSession><RecommendationsSession><JournalSession onLoggedOut={() => setSession(value => value + 1)} /></RecommendationsSession></EntertainmentSession></HabitsSession>
}

function JournalSession({ onLoggedOut }: { onLoggedOut: () => void }) {
  const reactions = useReactionQueue()
  const habits = useCompletionQueue()
  const { actions } = useEntertainmentActions()
  const active = useRef(false)
  useEffect(() => { active.current = true; return () => { active.current = false } }, [])
  const profile = useProfile()
  const client = useQueryClient()
  const [settings, setSettings] = useState(false)
  const [saved, setSaved] = useState(false)
  const missing = profile.isError && isMissingProfile(profile.error)
  useEffect(() => {
    if (missing) { reactions.dispose(); habits.dispose(); actions.dispose() }
  }, [missing, reactions, habits, actions])
  function onSaved(value: Profile) {
    if (!active.current) return
    if (missing) {
      void client.cancelQueries()
      client.clear()
      client.setQueryData(profileKey, value)
      onLoggedOut()
      return
    }
    const interestsChanged = !profile.data || value.interests.length !== profile.data.interests.length || value.interests.some(id => !profile.data.interests.includes(id))
    client.setQueryData(profileKey, value)
    if (interestsChanged) reactions.invalidate()
    setSettings(false)
    setSaved(true)
    window.scrollTo?.(0, 0)
  }
  return <><Header onHome={() => setSettings(false)} onSettings={profile.data && !profile.isError ? () => { setSettings(true); setSaved(false) } : undefined} />
    {profile.isPending ? <main className="page-width loading-page" role="status">Открываем ваш журнал…</main>
      : profile.isError ? isMissingProfile(profile.error) ? <OnboardingPage onSaved={onSaved} />
        : <main className="page-width loading-page"><h1>Не удалось открыть журнал</h1>
          <ErrorNotice message={errorMessage(profile.error)} retry={() => { void profile.refetch() }} /></main>
      : settings ? <ProfileSettingsPage profile={profile.data} onSaved={onSaved} onBack={() => setSettings(false)} onLoggedOut={onLoggedOut} />
        : <>{saved && <p className="save-notice page-width" role="status">Профиль сохранён</p>}<HomePage profile={profile.data} /></>}
    <footer className="site-footer page-width"><span>Личный календарь и новости</span><span>Место для вашего дня</span></footer>
  </>
}

export function App() {
  return <QueryClientProvider client={queryClient}><Journal /></QueryClientProvider>
}
