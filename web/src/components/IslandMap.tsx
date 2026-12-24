import { geoMercator, geoPath } from 'd3-geo'
import { useMemo, useState, type PointerEvent } from 'react'
import type { Level } from '../lib/api'
import { useShapes } from '../lib/districts'
import { LEVELS, LEVEL_LABEL } from '../lib/format'

export interface MapDatum {
  level: Level
  note: string
}
interface Props {
  data: Record<string, MapDatum>
  caption: string
  selected?: string | null
  onSelect?: (code: string | null) => void
}

const WIDTH = 460
const HEIGHT = 720
const FRAME = 26
const LATS = [6, 7, 8, 9, 10]
const LONS = [80, 81, 82]

/** Drawn like a sea chart: buff land, pale water, a degree frame, magenta for danger. */
export function IslandMap({ data, caption, selected = null, onSelect }: Props) {
  const shapes = useShapes()
  const [hover, setHover] = useState<{ code: string; name: string; x: number; y: number } | null>(null)

  const drawing = useMemo(() => {
    if (!shapes.data) return null
    const projection = geoMercator().fitExtent(
      [
        [FRAME + 34, FRAME + 26],
        [WIDTH - FRAME - 34, HEIGHT - FRAME - 26],
      ],
      shapes.data,
    )
    const path = geoPath(projection)
    return {
      areas: shapes.data.features.map((f) => ({ ...f.properties, d: path(f) ?? '' })),
      lat: LATS.map((v) => ({ v, y: projection([80, v])?.[1] ?? 0 })),
      lon: LONS.map((v) => ({ v, x: projection([v, 8])?.[0] ?? 0 })),
    }
  }, [shapes.data])

  if (shapes.isError) return <p className="notice">The map outline could not be loaded. Reload the page.</p>
  if (!drawing) return <div className="map-frame" aria-busy="true" />

  const track = (event: PointerEvent, code: string, name: string) => {
    const box = event.currentTarget.closest('.map-frame')?.getBoundingClientRect()
    if (box) setHover({ code, name, x: event.clientX - box.left, y: event.clientY - box.top })
  }
  const inFrame = (v: number, size: number) => v > FRAME + 8 && v < size - FRAME - 8

  return (
    <figure className="map">
      <div className="map-frame" onPointerLeave={() => setHover(null)}>
        <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={caption}>
          <rect className="map-sea" width={WIDTH} height={HEIGHT} />
          <g className="map-grid" aria-hidden="true">
            {drawing.lat
              .filter((t) => inFrame(t.y, HEIGHT))
              .map((t) => (
                <g key={t.v}>
                  <line x1={FRAME} x2={WIDTH - FRAME} y1={t.y} y2={t.y} />
                  <text x={FRAME - 6} y={t.y} textAnchor="end" dominantBaseline="middle">
                    {t.v}°
                  </text>
                </g>
              ))}
            {drawing.lon
              .filter((t) => inFrame(t.x, WIDTH))
              .map((t) => (
                <g key={t.v}>
                  <line x1={t.x} x2={t.x} y1={FRAME} y2={HEIGHT - FRAME} />
                  <text x={t.x} y={HEIGHT - FRAME + 15} textAnchor="middle">
                    {t.v}°E
                  </text>
                </g>
              ))}
            <rect x={FRAME} y={FRAME} width={WIDTH - 2 * FRAME} height={HEIGHT - 2 * FRAME} />
          </g>
          {drawing.areas.map(({ code, name, d }) => {
            const datum = data[code]
            const label = datum ? `${name}: ${datum.note}` : name
            return (
              <path
                key={code}
                d={d}
                className={`district level-${datum?.level ?? 'none'}${selected === code ? ' is-selected' : ''}`}
                role={onSelect ? 'button' : 'img'}
                tabIndex={onSelect ? 0 : undefined}
                aria-label={label}
                aria-pressed={onSelect ? selected === code : undefined}
                onPointerMove={(e) => track(e, code, name)}
                onClick={() => onSelect?.(selected === code ? null : code)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault()
                    onSelect?.(selected === code ? null : code)
                  }
                }}
              />
            )
          })}
          {drawing.areas
            .filter((a) => a.code === selected)
            .map((a) => (
              <path key="outline" d={a.d} className="district-outline" />
            ))}
        </svg>
        {hover && (
          <div className="tooltip" style={{ left: hover.x, top: hover.y }}>
            <strong>{hover.name}</strong>
            {data[hover.code]?.note}
          </div>
        )}
      </div>
      <figcaption>
        <ul className="legend">
          {LEVELS.map((level) => (
            <li key={level}>
              <span className={`swatch level-${level}`} />
              {LEVEL_LABEL[level]}
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  )
}
