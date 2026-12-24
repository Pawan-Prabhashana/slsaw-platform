import { useState } from 'react'
import { Link } from 'react-router-dom'
import { DayPicker } from '../components/DayPicker'
import { DistrictPanel } from '../components/DistrictPanel'
import { IslandMap } from '../components/IslandMap'
import { Severity } from '../components/Severity'
import { Loaded } from '../components/State'
import { StoryItem } from '../components/StoryItem'
import type { Insight } from '../lib/api'
import { DISTRICTS, districtList } from '../lib/districts'
import { ago, day } from '../lib/format'
import { useOverview, useRisk, useStories } from '../lib/hooks'
import { forecastDays, headline, mapData, peakDay } from '../lib/risk'

export function OverviewPage() {
  const overview = useOverview()
  const risk = useRisk()
  const [district, setDistrict] = useState<string | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const stories = useStories({ district: district ?? undefined, limit: 8 })
  const date = picked ?? (risk.data ? peakDay(risk.data) : null)

  return (
    <div className="split">
      <aside className="split-map">
        <Loaded query={risk} waiting="Reading the rainfall forecast. The first run takes about a minute.">
          {(outlook) => (
            <>
              <IslandMap
                data={mapData(outlook, date!, 'combined')}
                caption={`Flood and landslide risk by district on ${day(date!)}`}
                selected={district}
                onSelect={setDistrict}
              />
              <DayPicker days={forecastDays(outlook)} value={date!} onChange={setPicked} label="Day shown on the map" />
              <p className="fine">
                Flood or landslide risk, whichever is higher. Updated {ago(outlook.generated_at)}.
              </p>
            </>
          )}
        </Loaded>
      </aside>
      <div className="split-body">
        <h1>{headline(risk.data, overview.data) || 'Gathering the latest reports and forecasts.'}</h1>
        {district && risk.data && date && (
          <DistrictPanel code={district} outlook={risk.data} date={date} onClose={() => setDistrict(null)} />
        )}
        <Loaded query={overview} waiting="Reading the news feeds. The first run takes a minute or two.">
          {(data) => {
            const relevant = data.insights.filter((i) => !district || i.districts.includes(district))
            const risks = relevant.filter((i) => i.kind === 'risk')
            const chances = relevant.filter((i) => i.kind === 'opportunity')
            return (
              <>
                {!district && (
                  <section aria-labelledby="conditions">
                    <h2 id="conditions">Conditions</h2>
                    <ul className="conditions">
                      {data.conditions.map((c) => (
                        <li key={c.name}>
                          <b>{c.name}</b>
                          <Severity level={c.severity} />
                          <span>{c.reason}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
                {risks.length > 0 && (
                  <section aria-labelledby="attention">
                    <h2 id="attention">What needs attention</h2>
                    <InsightList items={risks} />
                  </section>
                )}
                {chances.length > 0 && (
                  <section aria-labelledby="openings">
                    <h2 id="openings">Openings</h2>
                    <InsightList items={chances} />
                  </section>
                )}
              </>
            )
          }}
        </Loaded>
        <section aria-labelledby="stories">
          <h2 id="stories">{district ? `Reports from ${DISTRICTS[district]}` : 'Leading stories'}</h2>
          <Loaded query={stories} waiting="Loading stories.">
            {(page) =>
              page.items.length ? (
                <ul className="stories">
                  {page.items.map((s) => (
                    <StoryItem key={s.id} story={s} />
                  ))}
                </ul>
              ) : (
                <p className="notice">No reports mention this district in the last three days.</p>
              )
            }
          </Loaded>
          <Link to={district ? `/stories?district=${district}` : '/stories'}>See all stories</Link>
        </section>
      </div>
    </div>
  )
}

function InsightList({ items }: { items: Insight[] }) {
  return (
    <ul className="insights">
      {items.map((i) => (
        <li key={i.id} className={`insight insight-${i.kind === 'opportunity' ? 'opportunity' : i.severity}`}>
          {i.kind === 'risk' && <Severity level={i.severity} />}
          <h3>{i.title}</h3>
          <p>{i.why}</p>
          <p className="action">{i.action}</p>
          <p className="fine">
            {i.districts.length > 0 && `${districtList(i.districts)}. `}
            Affects {i.sectors.join(', ').toLowerCase()}. Source:{' '}
            {i.evidence.map((e, n) => (
              <span key={e.url}>
                {n > 0 && ', '}
                {e.url.startsWith('/') ? (
                  <Link to={e.url}>{e.label}</Link>
                ) : (
                  <a href={e.url} target="_blank" rel="noreferrer">
                    {e.label}
                  </a>
                )}
              </span>
            ))}
          </p>
        </li>
      ))}
    </ul>
  )
}
