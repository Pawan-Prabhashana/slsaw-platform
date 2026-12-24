import type { RiskOutlook } from '../lib/api'
import { DISTRICTS } from '../lib/districts'
import { LEVEL_LABEL, day } from '../lib/format'

interface Props {
  code: string
  outlook: RiskOutlook
  date: string
  onClose: () => void
}

/** Rain and risk for one district across the forecast, with the reasons for the chosen day. */
export function DistrictPanel({ code, outlook, date, onClose }: Props) {
  const days = outlook.days.filter((d) => d.district === code)
  const chosen = days.find((d) => d.date === date) ?? days[0]
  if (!chosen) return null
  const most = Math.max(20, ...days.map((d) => d.rain_mm))
  return (
    <section className="district-panel" aria-label={`${DISTRICTS[code]} outlook`}>
      <header>
        <h2>{DISTRICTS[code]}</h2>
        <button type="button" onClick={onClose}>
          Show whole island
        </button>
      </header>
      <table className="district-days">
        <thead>
          <tr>
            <th>Day</th>
            <th>Rain</th>
            <th>Flood</th>
            <th>Landslide</th>
          </tr>
        </thead>
        <tbody>
          {days.map((d) => (
            <tr key={d.date} className={d.date === chosen.date ? 'is-on' : undefined}>
              <td>{day(d.date)}</td>
              <td>
                <span className="rain">
                  <i style={{ width: `${(d.rain_mm / most) * 100}%` }} />
                </span>
                {Math.round(d.rain_mm)} mm
              </td>
              {(['flood', 'landslide'] as const).map((hazard) => (
                <td key={hazard}>
                  <span className={`swatch level-${d[hazard].level}`} />
                  {LEVEL_LABEL[d[hazard].level]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p>
        On {day(chosen.date, 'long')} the flood model gives {(chosen.flood.probability * 100).toFixed(1)}%, about{' '}
        {chosen.flood.times_usual} times the usual daily rate.
        {chosen.flood.drivers.length > 0 && (
          <> Pushing it up: {chosen.flood.drivers.map((d) => d.label.toLowerCase()).join(', ')}.</>
        )}
      </p>
    </section>
  )
}
