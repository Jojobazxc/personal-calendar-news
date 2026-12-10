import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { EntertainmentActions } from './actions'

const Context = createContext<EntertainmentActions | null>(null)
export function EntertainmentSession({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [actions] = useState(() => new EntertainmentActions(client))
  useEffect(() => { actions.activate(); return () => actions.dispose() }, [actions])
  return <Context.Provider value={actions}>{children}</Context.Provider>
}
// The context is deliberately local to this feature's session provider and hook.
// eslint-disable-next-line react-refresh/only-export-components
export function useEntertainmentActions(key = 'dice') {
  const actions = useContext(Context)
  if (!actions) throw new Error('EntertainmentSession is required')
  useSyncExternalStore(actions.subscribe, actions.snapshot)
  return { actions, state: actions.state(key), coolingDown: Boolean(actions.retryAt(key)) }
}
