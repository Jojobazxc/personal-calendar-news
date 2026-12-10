import { useEffect, useId, useRef, type ReactNode } from 'react'

export function Modal({ title, children, onClose, busy = false }: {
  title: string; children: ReactNode; onClose: () => void; busy?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    const dialog = ref.current
    dialog?.showModal()
    return () => { dialog?.close(); previous?.focus() }
  }, [])
  return <dialog ref={ref} className="logout-dialog habit-dialog" aria-labelledby={id}
    onCancel={event => { event.preventDefault(); if (!busy) onClose() }}>
    <div className="modal-heading"><h2 id={id}>{title}</h2>
      <button className="icon-button" aria-label="Закрыть" disabled={busy} onClick={onClose}>×</button></div>
    {children}
  </dialog>
}
