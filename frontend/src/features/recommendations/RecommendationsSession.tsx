import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ReactionQueue } from './reactionQueue'

const Context = createContext<ReactionQueue | null>(null)
export function RecommendationsSession({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [queue] = useState(() => new ReactionQueue(client))
  useEffect(() => { queue.activate(); return () => queue.dispose() }, [queue])
  return <Context.Provider value={queue}>{children}</Context.Provider>
}
// eslint-disable-next-line react-refresh/only-export-components
export function useReactionQueue() {
  const queue = useContext(Context)
  if (!queue) throw new Error('RecommendationsSession is required')
  useSyncExternalStore(queue.subscribe, queue.snapshot)
  return queue
}
