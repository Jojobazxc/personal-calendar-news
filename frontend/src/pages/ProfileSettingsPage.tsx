import type { Profile } from '../features/profile/api'
import { ProfileForm } from '../features/profile/ProfileForm'
import { LogoutButton } from '../features/profile/LogoutButton'
import { PreferencesPanel } from '../features/recommendations/PreferencesPanel'

export function ProfileSettingsPage({ profile, onSaved, onBack, onLoggedOut }: {
  profile: Profile; onSaved: (profile: Profile) => void; onBack: () => void; onLoggedOut: () => void
}) {
  return <main className="page-width settings-page">
    <button className="back-link" onClick={onBack}>← К моему дню</button>
    <p className="eyebrow">Ваше пространство</p><h1>Мой профиль</h1>
    <p className="lead">Интересы меняются. Журнал меняется вместе с вами.</p>
    <div className="settings-layout"><section className="setup-card" aria-label="Редактирование профиля">
      <ProfileForm profile={profile} onSaved={onSaved} />
    </section><aside className="profile-facts"><p className="eyebrow">Немного о вас</p>
      <dl><div><dt>Возраст, полных лет</dt><dd>{profile.age}</dd></div>
        <div><dt>Знак зодиака</dt><dd>{profile.zodiac}</dd></div>
        <div><dt>С нами с</dt><dd className="fact-date">{new Intl.DateTimeFormat('ru-RU', { dateStyle: 'long' }).format(new Date(profile.created_at))}</dd></div>
      </dl><p className="hint">Возраст и знак зодиака рассчитаны по дате рождения.</p>
      <LogoutButton onLoggedOut={onLoggedOut} />
    </aside></div>
    <PreferencesPanel />
  </main>
}
