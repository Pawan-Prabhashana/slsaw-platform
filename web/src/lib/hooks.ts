import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useState } from 'react'
import { ApiError, api, type StoryFilter } from './api'

const MINUTE = 60_000

/** A 503 means the first run of a background job is still going, so keep asking. */
function keepTrying(count: number, error: Error): boolean {
  return error instanceof ApiError && error.status === 503 ? count < 40 : count < 2
}
const shared = { retry: keepTrying, retryDelay: 5000, refetchInterval: 2 * MINUTE }

export const useOverview = () => useQuery({ queryKey: ['overview'], queryFn: api.overview, ...shared })
export const useRisk = () => useQuery({ queryKey: ['risk'], queryFn: api.risk, ...shared })
export const useSignals = () => useQuery({ queryKey: ['signals'], queryFn: api.signals, ...shared })
export const useStatus = () => useQuery({ queryKey: ['status'], queryFn: api.status, ...shared })
export const useModels = () => useQuery({ queryKey: ['models'], queryFn: api.models, staleTime: Infinity })
export const useReplay = (enabled: boolean) =>
  useQuery({ queryKey: ['replay'], queryFn: api.replay, staleTime: Infinity, enabled })
export const useStories = (filter: StoryFilter) =>
  useQuery({
    queryKey: ['stories', filter],
    queryFn: () => api.stories(filter),
    ...shared,
    placeholderData: (previous) => previous,
  })

export type LiveState = 'connecting' | 'live' | 'offline'

/** Counts story updates pushed by the server. The reader decides when to show them. */
export function useLive() {
  const client = useQueryClient()
  const [state, setState] = useState<LiveState>('connecting')
  const [fresh, setFresh] = useState<Set<string>>(new Set())

  useEffect(() => {
    if (typeof EventSource === 'undefined') return
    const source = new EventSource('/api/v1/stream')
    source.onopen = () => setState('live')
    source.onerror = () => setState('offline')
    source.addEventListener('story', (event) => {
      const { id } = JSON.parse((event as MessageEvent<string>).data) as { id: string }
      setFresh((seen) => new Set(seen).add(id))
    })
    return () => source.close()
  }, [])

  const show = useCallback(() => {
    setFresh(new Set())
    void client.invalidateQueries({ queryKey: ['stories'] })
    void client.invalidateQueries({ queryKey: ['overview'] })
  }, [client])

  return { state, fresh: fresh.size, show }
}
