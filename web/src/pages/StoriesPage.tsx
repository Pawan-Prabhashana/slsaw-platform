import { useSearchParams } from 'react-router-dom'
import { Loaded } from '../components/State'
import { StoryItem } from '../components/StoryItem'
import type { StoryFilter } from '../lib/api'
import { DISTRICTS } from '../lib/districts'
import { TOPICS, plural } from '../lib/format'
import { useStories } from '../lib/hooks'

const OUTLOOKS = { risk: 'Risks', opportunity: 'Opportunities', neutral: 'Neutral' }
const PERIODS = { '24': 'Last 24 hours', '72': 'Last 3 days', '336': 'Last 14 days' }

export function StoriesPage() {
  const [params, setParams] = useSearchParams()
  const get = (key: string) => params.get(key) ?? ''
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }
  const limit = Number(get('limit')) || 25
  const filter: StoryFilter = {
    topic: get('topic'),
    outlook: get('outlook'),
    district: get('district'),
    hours: Number(get('hours')) || 72,
    sort: get('sort') === 'recent' ? 'recent' : 'score',
    limit,
  }
  const stories = useStories(filter)

  return (
    <div className="page">
      <h1>Stories</h1>
      <p className="lede">
        Reports about the same event are grouped into one story, whether they were written in English, Sinhala or Tamil.
      </p>
      <div className="filters">
        <Pick label="Topic" value={get('topic')} all="All topics" options={TOPICS} onChange={(v) => set('topic', v)} />
        <Pick label="Outlook" value={get('outlook')} all="Any outlook" options={OUTLOOKS} onChange={(v) => set('outlook', v)} />
        <Pick label="District" value={get('district')} all="Whole island" options={DISTRICTS} onChange={(v) => set('district', v)} />
        <Pick label="Period" value={get('hours') || '72'} options={PERIODS} onChange={(v) => set('hours', v)} />
        <Pick
          label="Order"
          value={get('sort') || 'score'}
          options={{ score: 'Most important', recent: 'Newest' }}
          onChange={(v) => set('sort', v)}
        />
      </div>
      <Loaded query={stories} waiting="Loading stories.">
        {(page) => (
          <>
            <p className="fine" role="status">
              {plural(page.total, 'story', 'stories')}
            </p>
            {page.total === 0 && <p className="notice">Nothing matches these filters. Try a longer period.</p>}
            <ul className="stories stories-wide">
              {page.items.map((s) => (
                <StoryItem key={s.id} story={s} />
              ))}
            </ul>
            {page.total > page.items.length && limit < 100 && (
              <button type="button" onClick={() => set('limit', String(Math.min(limit + 25, 100)))}>
                Show more
              </button>
            )}
          </>
        )}
      </Loaded>
    </div>
  )
}

interface PickProps {
  label: string
  value: string
  all?: string
  options: Record<string, string>
  onChange: (value: string) => void
}

function Pick({ label, value, all, options, onChange }: PickProps) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {all && <option value="">{all}</option>}
        {/* Integer-like keys are listed first by JavaScript, which is the order we want here. */}
        {Object.entries(options).map(([key, text]) => (
          <option key={key} value={key}>
            {text}
          </option>
        ))}
      </select>
    </label>
  )
}
