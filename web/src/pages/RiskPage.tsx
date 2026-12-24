import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { DayPicker } from '../components/DayPicker'
import { DistrictPanel } from '../components/DistrictPanel'
import { IslandMap, type MapDatum } from '../components/IslandMap'
import { Loaded } from '../components/State'
import type { Hazard, Replay, RiskOutlook } from '../lib/api'
import { DISTRICTS } from '../lib/districts'
import { LEVELS, LEVEL_LABEL, day, plural } from '../lib/format'
import { useReplay, useRisk } from '../lib/hooks'
import { forecastDays, levelOf, mapData, peakDay, type Layer } from '../lib/risk'

const LAYERS: Record<Layer, string> = { combined: 'Both', flood: 'Flood', landslide: 'Landslide' }

export function RiskPage() {
  const [params, setParams] = useSearchParams()
  const replaying = params.get('view') === 'ditwah'
  const [layer, setLayer] = useState<Layer>('combined')
  const risk = useRisk()
  const replay = useReplay(replaying)

  return (
    <div className="risk-page">
      <div className="risk-head">
        <h1>{replaying ? 'Cyclone Ditwah, day by day' : 'Flood and landslide risk'}</h1>
        <div className="segments" role="group" aria-label="View">
          <button type="button" aria-pressed={!replaying} onClick={() => setParams({})}>
            This week
          </button>
          <button type="button" aria-pressed={replaying} onClick={() => setParams({ view: 'ditwah' })}>
            Replay November 2025
          </button>
        </div>
        <div className="segments" role="group" aria-label="Hazard">
          {(Object.keys(LAYERS) as Layer[]).map((key) => (
            <button type="button" key={key} aria-pressed={layer === key} onClick={() => setLayer(key)}>
              {LAYERS[key]}
            </button>
          ))}
        </div>
      </div>
      {replaying ? (
        <Loaded query={replay} waiting="Loading the replay.">
          {(data) => <ReplayView replay={data} layer={layer} />}
        </Loaded>
      ) : (
        <Loaded query={risk} waiting="Reading the rainfall forecast. The first run takes about a minute.">
          {(data) => <ForecastView outlook={data} layer={layer} />}
        </Loaded>
      )}
    </div>
  )
}

function ForecastView({ outlook, layer }: { outlook: RiskOutlook; layer: Layer }) {
  const [date, setDate] = useState(() => peakDay(outlook))
  const [district, setDistrict] = useState<string | null>(null)
  const days = forecastDays(outlook)
  const hazards: Hazard[] = layer === 'combined' ? ['flood', 'landslide'] : [layer]
  const rows = outlook.days
    .filter((d) => d.date === date)
    .sort((a, b) => {
      const rank = LEVELS.indexOf(levelOf(b, layer)) - LEVELS.indexOf(levelOf(a, layer))
      return rank || b.rain_mm - a.rain_mm
    })
  return (
    <div className="split">
      <div className="split-map">
        <IslandMap
          data={mapData(outlook, date, layer)}
          caption={`${LAYERS[layer]} risk by district on ${day(date)}`}
          selected={district}
          onSelect={setDistrict}
        />
        <DayPicker days={days} value={date} onChange={setDate} label="Forecast day" />
      </div>
      <div className="split-body">
        <p className="lede">
          Two models trained on 20 years of disaster records from Sri Lanka's Disaster Management Centre, run on the
          latest ECMWF rainfall forecast. High means among the worst 3% of district-days since 1995, severe the worst 0.5%, and in both cases unusual for that
          district.{' '}
          <Link to="/models">How well it does</Link>
        </p>
        {district && <DistrictPanel code={district} outlook={outlook} date={date} onClose={() => setDistrict(null)} />}
        <h2>Districts on {day(date, 'long')}</h2>
        <table className="ranking">
          <thead>
            <tr>
              <th>District</th>
              <th className="num">Rain</th>
              {hazards.map((h) => (
                <th key={h}>{LAYERS[h]}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((d) => (
              <tr key={d.district}>
                <td>
                  <button type="button" className="link" onClick={() => setDistrict(d.district)}>
                    {DISTRICTS[d.district]}
                  </button>
                </td>
                <td className="num">{Math.round(d.rain_mm)} mm</td>
                {hazards.map((h) => (
                  <td key={h}>
                    <span className={`swatch level-${d[h].level}`} />
                    {LEVEL_LABEL[d[h].level]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function ReplayView({ replay, layer }: { replay: Replay; layer: Layer }) {
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => {
      setIndex((i) => {
        if (i + 1 >= replay.days.length) {
          setPlaying(false)
          return i
        }
        return i + 1
      })
    }, 900)
    return () => clearInterval(timer)
  }, [playing, replay.days.length])

  const frame = replay.days[index]!
  const levels = frame.districts.map((d) => ({
    ...d,
    level:
      layer === 'combined'
        ? LEVELS[Math.max(LEVELS.indexOf(d.flood), LEVELS.indexOf(d.landslide))]!
        : d[layer],
  }))
  const data: Record<string, MapDatum> = Object.fromEntries(
    levels.map((d) => [d.district, { level: d.level, note: `${LEVEL_LABEL[d.level]} risk, ${Math.round(d.rain_mm)} mm rain` }]),
  )
  const alerted = levels.filter((d) => d.level === 'high' || d.level === 'severe').length
  const displaced = Object.entries(replay.displaced).sort((a, b) => b[1] - a[1])
  const most = displaced[0]?.[1] ?? 1

  const play = () => {
    if (index === replay.days.length - 1) setIndex(0)
    setPlaying(!playing)
  }
  return (
    <div className="split">
      <div className="split-map">
        <IslandMap data={data} caption={`Model output for ${day(frame.date)} 2025`} />
        <DayPicker
          days={replay.days.map((d) => d.date)}
          value={frame.date}
          onChange={(d) => {
            setPlaying(false)
            setIndex(replay.days.findIndex((x) => x.date === d))
          }}
          label="Replay day"
        />
      </div>
      <div className="split-body">
        <p className="replay-line">
          <button type="button" onClick={play}>
            {playing ? 'Pause' : 'Play'}
          </button>
          <strong>{day(frame.date, 'long')}:</strong> {plural(alerted, 'district')} at high or severe risk
        </p>
        <p className="lede">{replay.note}</p>
        <h2>People displaced in the largest report from each district</h2>
        <ul className="bars">
          {displaced.map(([code, people]) => (
            <li key={code}>
              <span>{DISTRICTS[code]}</span>
              <i style={{ width: `${(people / most) * 100}%` }} />
              <b>{people.toLocaleString('en-GB')}</b>
            </li>
          ))}
        </ul>
        <p className="fine">
          Displacement: Internal Displacement Monitoring Centre, 20 November to 10 December 2025. These figures were not
          used to train the model.
        </p>
      </div>
    </div>
  )
}
