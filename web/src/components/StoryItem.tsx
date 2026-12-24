import { useState } from 'react'
import type { Story } from '../lib/api'
import { districtList } from '../lib/districts'
import { LANGUAGE_LABEL, TOPICS, ago, plural } from '../lib/format'

const OUTLOOK = { risk: 'Risk', opportunity: 'Opportunity', neutral: '' }

export function StoryItem({ story }: { story: Story }) {
  const [open, setOpen] = useState(false)
  const lead = story.headlines[0]
  const several = story.headlines.length > 1
  const languages = story.languages.length > 1 ? ` in ${story.languages.map((l) => LANGUAGE_LABEL[l]).join(', ')}` : ''
  return (
    <li className="story">
      <div className="story-meta">
        <span>{TOPICS[story.topic] ?? story.topic}</span>
        {OUTLOOK[story.outlook] && <span className={`outlook outlook-${story.outlook}`}>{OUTLOOK[story.outlook]}</span>}
        <time dateTime={story.last_seen}>{ago(story.last_seen)}</time>
      </div>
      <h3 lang={story.language}>
        {several || !lead ? (
          story.title
        ) : (
          <a href={lead.url} target="_blank" rel="noreferrer">
            {story.title}
          </a>
        )}
      </h3>
      <p className="story-foot">
        {several ? (
          <button type="button" className="link" aria-expanded={open} onClick={() => setOpen(!open)}>
            {plural(story.article_count, 'report')}
            {languages}
          </button>
        ) : (
          lead?.outlet_name
        )}
        {story.districts.length > 0 && <span>{districtList(story.districts)}</span>}
      </p>
      {open && (
        <ul className="reports">
          {story.headlines.map((h) => (
            <li key={h.article_id}>
              <a href={h.url} target="_blank" rel="noreferrer" lang={h.language}>
                {h.title}
              </a>
              <span>
                {h.outlet_name}, {ago(h.published_at)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}
