import type { UseQueryResult } from '@tanstack/react-query'
import type { ReactNode } from 'react'

interface Props<T> {
  query: UseQueryResult<T>
  waiting: string
  children: (data: T) => ReactNode
}

/** Shared loading and failure handling for a panel that needs one query. */
export function Loaded<T>({ query, waiting, children }: Props<T>) {
  if (query.data !== undefined) return <>{children(query.data)}</>
  if (query.isError)
    return (
      <div className="notice" role="alert">
        <p>{query.error.message}</p>
        <button type="button" onClick={() => void query.refetch()}>
          Try again
        </button>
      </div>
    )
  return (
    <p className="notice" aria-busy="true">
      {waiting}
    </p>
  )
}
