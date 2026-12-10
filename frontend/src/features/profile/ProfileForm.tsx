import { useRef, useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { api } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage, isMissingProfile, profileKey, useCategories, type Profile, type ProfileInput } from './api'

export function ProfileForm({ profile, onSaved }: { profile?: Profile; onSaved: (profile: Profile) => void }) {
  const categories = useCategories()
  const queryClient = useQueryClient()
  const [name, setName] = useState(profile?.name || '')
  const [birthDate, setBirthDate] = useState(profile?.birth_date || '')
  const [interests, setInterests] = useState(profile?.interests || [])
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const submitting = useRef(false)
  const mutation = useMutation({
    mutationFn: async (payload: ProfileInput) => (await api.request<Profile>({
      method: profile ? 'PUT' : 'POST', url: '/profile', data: payload,
    })).data,
    onSuccess: onSaved,
    onError: (error) => {
      if (isMissingProfile(error)) {
        void queryClient.resetQueries({ queryKey: profileKey, exact: true })
      }
      if (axios.isAxiosError(error) && error.response?.status === 422) {
        const errors: Record<string, string> = {}
        for (const item of error.response.data.error.details || []) {
          errors[item.location.at(-1)] = item.message.replace(/^Value error, /, '')
        }
        setFieldErrors(errors)
      }
    },
  })
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (submitting.current) return
    submitting.current = true
    setFieldErrors({})
    try { await mutation.mutateAsync({ name: name || null, birth_date: birthDate, interests }) }
    catch { /* Error is rendered below. */ }
    finally { submitting.current = false }
  }
  function select(id: string) {
    setInterests(current => current.includes(id) ? current.filter(item => item !== id) : [...current, id])
  }
  return <form onSubmit={submit} className="profile-form">
    <fieldset disabled={mutation.isPending}>
      <legend className="sr-only">Данные профиля</legend>
      <label htmlFor="profile-name">Как к вам обращаться <span className="optional">необязательно</span></label>
      <input id="profile-name" name="name" autoComplete="given-name" placeholder="Ваше имя"
        maxLength={80} value={name} onChange={event => setName(event.target.value)}
        aria-invalid={!!fieldErrors.name} aria-describedby={fieldErrors.name ? 'name-error' : undefined} />
      {fieldErrors.name && <p id="name-error" className="field-error">{fieldErrors.name}</p>}
      <label htmlFor="profile-birth">Дата рождения <span aria-hidden="true">*</span></label>
      <input id="profile-birth" name="birth_date" type="date" required value={birthDate}
        aria-invalid={!!fieldErrors.birth_date} aria-describedby="birth-hint birth-error"
        onChange={event => setBirthDate(event.target.value)} />
      <p id="birth-hint" className="hint">По ней рассчитаем ваш возраст и знак зодиака.</p>
      <p id="birth-error" className="field-error">{fieldErrors.birth_date}</p>
      <fieldset className="interests-fieldset">
        <legend>Что вам интересно <span className="optional">можно выбрать несколько</span></legend>
        {categories.isPending && <p role="status">Загружаем категории…</p>}
        {categories.isError && <ErrorNotice message="Не удалось загрузить интересы." retry={() => { void categories.refetch() }} />}
        <div className="interest-list">{categories.data?.map(category => <button key={category.id} type="button"
          className="interest-chip" aria-pressed={interests.includes(category.id)} onClick={() => select(category.id)}>
          <span aria-hidden="true">{interests.includes(category.id) ? '✓' : '+'}</span> {category.label}
        </button>)}</div>
        {fieldErrors.interests && <p className="field-error">{fieldErrors.interests}</p>}
      </fieldset>
      {mutation.isError && <ErrorNotice message={errorMessage(mutation.error)} />}
      <Button type="submit" className="submit-button" disabled={!categories.data || mutation.isPending}>
        {mutation.isPending ? 'Сохраняем…' : profile ? 'Сохранить изменения' : 'Открыть мой журнал'}
        <span aria-hidden="true"> →</span>
      </Button>
      <p className="hint privacy-note">{profile ? 'Изменения сохранятся в вашем профиле.' : 'Без регистрации и паролей. Ваш профиль сохранится в этом браузере.'}</p>
    </fieldset>
  </form>
}
