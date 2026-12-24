import type { Severity as Level } from '../lib/api'
import { SEVERITY_LABEL } from '../lib/format'

const SHAPE: Record<Level, string> = {
  info: 'M8 3.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9z',
  watch: 'M8 2.5 13.5 8 8 13.5 2.5 8z',
  warning: 'M8 2 14.5 13.5h-13z',
  critical: 'M5.2 1.8h5.6l3.4 3.4v5.6l-3.4 3.4H5.2l-3.4-3.4V5.2z',
}

/** Shape and word carry the meaning; colour only repeats it. */
export function Severity({ level }: { level: Level }) {
  return (
    <span className={`severity severity-${level}`}>
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path d={SHAPE[level]} />
      </svg>
      {SEVERITY_LABEL[level]}
    </span>
  )
}
