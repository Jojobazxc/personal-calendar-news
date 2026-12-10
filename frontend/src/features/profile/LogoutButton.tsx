import { useEffect, useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { ErrorNotice } from '../../shared/ui/ErrorNotice'
import { errorMessage } from './api'
import { useCompletionQueue } from '../habits/HabitsSession'
import { useEntertainmentActions } from '../entertainment/EntertainmentSession'
import { useReactionQueue } from '../recommendations/RecommendationsSession'

export function LogoutButton({ onLoggedOut }: { onLoggedOut: () => void }) {
  const [open, setOpen] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const submitting = useRef(false)
  const client = useQueryClient()
  const queue = useCompletionQueue()
  const { actions } = useEntertainmentActions()
  const reactions = useReactionQueue()
  const logout = useMutation({
    mutationFn: async () => { await Promise.all([queue.pause(), actions.pause(), reactions.pause()]); return api.post('/profile/logout') },
    onError: () => { queue.resume(); actions.resume(); reactions.resume() },
    onSuccess: async () => {
      // Do this only after the server has successfully cleared the cookie.
      // Abort requests first so an old response cannot repopulate the cache.
      await client.cancelQueries()
      queue.dispose()
      actions.dispose()
      reactions.dispose()
      client.clear()
      onLoggedOut()
    },
  })
  useEffect(() => {
    const element = dialog.current
    if (open) element?.showModal()
    return () => {
      element?.close()
      if (open) trigger.current?.focus()
    }
  }, [open])
  async function confirm() {
    if (submitting.current) return
    submitting.current = true
    try { await logout.mutateAsync() }
    catch { /* Keep the profile and dialog intact; show the request error. */ }
    finally { submitting.current = false }
  }
  function cancel() {
    if (!submitting.current) setOpen(false)
  }
  return <section className="logout-section" aria-label="Выход из профиля">
    <h2>Другой профиль</h2>
    <p className="hint">Можно выйти и настроить журнал заново для другого пользователя.</p>
    <Button className="button-secondary" onClick={event => { trigger.current = event.currentTarget; logout.reset(); setOpen(true) }}>Выйти из профиля</Button>
    {open && <dialog ref={dialog} className="logout-dialog" aria-labelledby="logout-title"
      aria-describedby="logout-description" onCancel={event => { event.preventDefault(); cancel() }}>
      <p className="eyebrow">Прежде чем уйти</p>
      <h2 id="logout-title">Выйти из профиля?</h2>
      <p id="logout-description">Вы потеряете доступ к текущему профилю. Без cookie восстановить его не получится.
        Данные останутся на сервере, но войти в этот профиль снова будет невозможно.</p>
      {logout.isError && <ErrorNotice message={errorMessage(logout.error)} />}
      <div className="dialog-actions">
        <Button className="button-secondary" onClick={cancel} disabled={logout.isPending} autoFocus>Остаться</Button>
        <Button onClick={() => { void confirm() }} disabled={logout.isPending}>
          {logout.isPending ? 'Выходим…' : 'Выйти и потерять доступ'}
        </Button>
      </div>
    </dialog>}
  </section>
}
