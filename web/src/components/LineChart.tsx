import { scaleLinear, scaleUtc } from 'd3-scale'
import { line } from 'd3-shape'
import { useId, useState, type PointerEvent } from 'react'
import { day } from '../lib/format'

interface Props {
  points: { date: string; value: number }[]
  label: string
  reference?: { value: number; label: string }
  format: (value: number) => string
  fromZero?: boolean
}

const W = 640
const H = 220
const M = { top: 16, right: 16, bottom: 26, left: 44 }

export function LineChart({ points, label, reference, format, fromZero = false }: Props) {
  const id = useId()
  const [at, setAt] = useState<number | null>(null)
  if (points.length < 2) return null
  const time = (d: string) => Date.parse(`${d}T00:00:00Z`)
  const values = [...points.map((p) => p.value), ...(reference ? [reference.value] : [])]
  const x = scaleUtc()
    .domain([time(points[0]!.date), time(points.at(-1)!.date)])
    .range([M.left, W - M.right])
  const y = scaleLinear()
    .domain([fromZero ? 0 : Math.min(...values), Math.max(...values)])
    .nice(4)
    .range([H - M.bottom, M.top])
  const draw = line<{ date: string; value: number }>((p) => x(time(p.date)), (p) => y(p.value))
  const move = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect()
    const ratio = ((event.clientX - box.left) / box.width) * W
    const index = Math.round(((ratio - M.left) / (W - M.left - M.right)) * (points.length - 1))
    setAt(Math.min(points.length - 1, Math.max(0, index)))
  }
  const active = at === null ? null : points[at]!
  const last = points.at(-1)!
  const marked = active ?? last

  return (
    <div className="chart">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-labelledby={id}
        onPointerMove={move}
        onPointerLeave={() => setAt(null)}
      >
        <title id={id}>{label}</title>
        {y.ticks(4).map((t) => (
          <g key={t} className="axis">
            <line x1={M.left} x2={W - M.right} y1={y(t)} y2={y(t)} />
            <text x={M.left - 8} y={y(t)} textAnchor="end" dominantBaseline="middle">
              {format(t)}
            </text>
          </g>
        ))}
        {x.ticks(5).map((t) => (
          <text key={+t} className="axis" x={x(t)} y={H - 6} textAnchor="middle">
            {t.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', timeZone: 'UTC' })}
          </text>
        ))}
        <path className="series" d={draw(points) ?? ''} />
        {reference && (
          <g className="reference">
            <line x1={M.left} x2={W - M.right} y1={y(reference.value)} y2={y(reference.value)} />
          </g>
        )}
        {active && (
          <line
            className="crosshair"
            x1={x(time(active.date))}
            x2={x(time(active.date))}
            y1={M.top}
            y2={H - M.bottom}
          />
        )}
        <circle className="marker" cx={x(time(marked.date))} cy={y(marked.value)} r={5} />
      </svg>
      <p className="chart-readout" aria-live="off">
        <span>
          {day(marked.date)}: <b>{format(marked.value)}</b>
        </span>
        {reference && (
          <span>
            <i className="dash" />
            {reference.label}
          </span>
        )}
      </p>
      <details>
        <summary>Show as table</summary>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th className="num">{label}</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().map((p) => (
                <tr key={p.date}>
                  <td>{day(p.date)}</td>
                  <td className="num">{format(p.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
