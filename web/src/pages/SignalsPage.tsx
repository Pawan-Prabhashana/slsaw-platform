import { LineChart } from '../components/LineChart'
import { Severity } from '../components/Severity'
import { Loaded } from '../components/State'
import type { Signal } from '../lib/api'
import { TOPICS, ago, clock, day } from '../lib/format'
import { useOverview, useSignals, useStatus } from '../lib/hooks'

export function SignalsPage() {
  const signals = useSignals()
  const overview = useOverview()
  const status = useStatus()
  return (
    <div className="page">
      <h1>Signals</h1>
      <p className="lede">Measurements that do not depend on what the news chooses to report.</p>
      <Loaded query={signals} waiting="Reading port, currency and hazard data. The first run takes about a minute.">
        {(data) => {
          const series = data.items.filter((s) => s.series.length > 1)
          const hazards = data.items.filter((s) => s.kind === 'hazard')
          const searches = data.items.filter((s) => s.kind === 'search')
          return (
            <>
              <div className="signal-grid">
                {series.map((s) => (
                  <SeriesCard key={s.id} signal={s} />
                ))}
                <section>
                  <h2>Hazards nearby</h2>
                  {hazards.length === 0 ? (
                    <p className="notice">No earthquake above magnitude 5 or disaster alert near the island this week.</p>
                  ) : (
                    <ul className="plain">
                      {hazards.map((s) => (
                        <li key={s.id}>
                          <Severity level={s.severity} />
                          <a href={s.source_url} target="_blank" rel="noreferrer">
                            {s.title}
                          </a>
                          <span className="fine">
                            {s.detail} {s.source}, {ago(s.observed_at)}.
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
                <section className="wide">
                  <h2>Trending searches</h2>
                  <ul className="plain searches">
                    {searches.map((s) => (
                      <li key={s.id}>
                        {s.title}
                        <span className="fine">
                          {s.detail} Since {clock(s.observed_at)}.
                        </span>
                      </li>
                    ))}
                  </ul>
                  <p className="fine">Google Trends, Sri Lanka.</p>
                </section>
              </div>
            </>
          )
        }}
      </Loaded>
      <section aria-labelledby="volume">
        <h2 id="volume">Reports per topic, last 14 days</h2>
        <Loaded query={overview} waiting="Counting reports.">
          {(data) => {
            const most = Math.max(1, ...data.activity.flatMap((a) => a.series))
            return (
              <>
                <ul className="multiples">
                  {data.activity.map((a) => (
                    <li key={a.topic}>
                      <b>{TOPICS[a.topic]}</b>
                      <svg viewBox="0 0 140 44" role="img" aria-label={`${a.label}: ${a.series.join(', ')} reports a day`}>
                        {a.series.map((v, i) => (
                          <rect
                            key={i}
                            x={i * 10}
                            y={44 - (v / most) * 42}
                            width={8}
                            height={(v / most) * 42}
                            rx={1.5}
                            className={i === a.series.length - 1 ? 'is-today' : undefined}
                          >
                            <title>{v}</title>
                          </rect>
                        ))}
                      </svg>
                      <span className="fine">
                        {a.today} in the last 24 h, usually {Math.round(a.expected)}
                        {a.unusual && <strong> (unusual)</strong>}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="fine">Counts only outlets whose feed goes back the full 14 days, so the trend is comparable.</p>
              </>
            )
          }}
        </Loaded>
      </section>
      <section aria-labelledby="feeds">
        <h2 id="feeds">News feeds</h2>
        <Loaded query={status} waiting="Checking feeds.">
          {(data) => (
            <table>
              <thead>
                <tr>
                  <th>Outlet</th>
                  <th>Status</th>
                  <th>Last read</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(data.feeds).map(([key, feed]) => (
                  <tr key={key}>
                    <td>{feed.name}</td>
                    <td>{feed.ok ? 'Working' : `Not available (${feed.error})`}</td>
                    <td>{feed.last_success ? ago(feed.last_success) : 'Never'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Loaded>
      </section>
    </div>
  )
}

function SeriesCard({ signal }: { signal: Signal }) {
  const port = signal.kind === 'port'
  return (
    <section>
      <h2>{signal.title}</h2>
      <p>
        {signal.severity !== 'info' && <Severity level={signal.severity} />} {signal.detail}
      </p>
      <LineChart
        points={signal.series}
        label={port ? 'Ship calls per day' : 'Rupees per US dollar'}
        format={(v) => (port ? v.toFixed(0) : v.toFixed(1))}
        fromZero={port}
        reference={
          port && signal.expected !== null
            ? { value: signal.expected, label: `Past-year norm ${signal.expected.toFixed(1)}` }
            : undefined
        }
      />
      <p className="fine">
        <a href={signal.source_url} target="_blank" rel="noreferrer">
          {signal.source}
        </a>
        , up to {day(signal.observed_at.slice(0, 10))}.
      </p>
    </section>
  )
}
