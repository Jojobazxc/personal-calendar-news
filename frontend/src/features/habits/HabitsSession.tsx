import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { CompletionQueue } from './completionQueue'

const Context = createContext<CompletionQueue | null>(null)
export function HabitsSession({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [queue] = useState(() => new CompletionQueue(client))
  useEffect(() => { queue.activate(); return () => queue.dispose() }, [queue])
  return <Context.Provider value={queue}>{children}</Context.Provider>
}
// The hook and provider deliberately share this session-only context.
// eslint-disable-next-line react-refresh/only-export-components
export function useCompletionQueue() {
  const queue = useContext(Context)
  if (!queue) throw new Error('HabitsSession is required')
  useSyncExternalStore(queue.subscribe, queue.snapshot)
  return queue
}
