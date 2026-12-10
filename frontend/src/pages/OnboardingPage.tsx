import { ProfileForm } from '../features/profile/ProfileForm'
import type { Profile } from '../features/profile/api'

export function OnboardingPage({ onSaved }: { onSaved: (profile: Profile) => void }) {
  return <main className="onboarding page-width">
    <section className="welcome-copy">
      <p className="eyebrow">Начните с себя · ваш личный журнал</p>
      <h1>В каждом дне<br />{' '}есть что-то<br />{' '}<em>ваше.</em></h1>
      <p className="lead">Место для планов, маленьких привычек и больших интересов. Соберите свой день в одном спокойном пространстве.</p>
      <div className="welcome-note"><span className="note-number">01 /</span><p>Для начала — немного о вас.<br />Затем — ваш день и ваши интересы.</p></div>
      <p className="small-print">Календарь, привычки, развлечения и персональная лента — в одном журнале.</p>
    </section>
    <section className="setup-card" aria-labelledby="setup-title">
      <p className="eyebrow">Первое знакомство</p><h2 id="setup-title">Настроим ваш журнал</h2>
      <p className="section-intro">Пара деталей, чтобы сделать его личным.</p>
      <ProfileForm onSaved={onSaved} />
    </section>
  </main>
}
