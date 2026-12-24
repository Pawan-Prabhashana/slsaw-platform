import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { Loaded } from '../components/State'
import { api, type Answer } from '../lib/api'
import { LANGUAGE_LABEL, TOPICS, ago } from '../lib/format'

const EXAMPLES = [
  'Will it flood in Batticaloa this week?',
  'What is happening with fuel supply?',
  'උසස් පෙළ ප්‍රතිඵල',
  'How is the rupee doing?',
]

export function AskPage() {
  const [params] = useSearchParams()
  const q = params.get('q')?.trim() ?? ''
  const ready = q.length >= 3
  const answer = useQuery({ queryKey: ['ask', q], queryFn: () => api.ask(q), enabled: ready, retry: false })
  const hits = useQuery({ queryKey: ['search', q], queryFn: () => api.search(q), enabled: ready, retry: false })

  return (
    <div className="page">
      <h1>{ready ? q : 'Ask about Sri Lanka'}</h1>
      {!ready && (
        <>
          <p className="lede">Answers come only from collected reports and measurements, and every line links to its source.</p>
          <ul className="plain">
            {EXAMPLES.map((e) => (
              <li key={e}>
                <Link to={`/ask?q=${encodeURIComponent(e)}`}>{e}</Link>
              </li>
            ))}
          </ul>
        </>
      )}
      {ready && (
        <div className="ask">
          <section aria-labelledby="answer">
            <h2 id="answer">Answer</h2>
            <Loaded query={answer} waiting="Reading the reports.">
              {(data) => <AnswerView answer={data} />}
            </Loaded>
          </section>
          <section aria-labelledby="matches">
            <h2 id="matches">Matching reports</h2>
            <Loaded query={hits} waiting="Searching.">
              {(items) => (
                <ul className="plain">
                  {items.map((h) => (
                    <li key={h.url}>
                      <a href={h.url} target="_blank" rel="noreferrer" lang={h.language}>
                        {h.title}
                      </a>
                      <span className="fine">
                        {h.outlet_name} ({LANGUAGE_LABEL[h.language]}), {ago(h.published_at)}. {TOPICS[h.topic]}.
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Loaded>
          </section>
        </div>
      )}
    </div>
  )
}

function AnswerView({ answer }: { answer: Answer }) {
  const source = (n: number) => answer.sources.find((s) => s.number === n)
  return (
    <>
      <div className="answer">
        {answer.text.split('\n').map((line, i) => (
          <p key={i}>
            {line.split(/(\[\d+\])/).map((part, j) => {
              const found = /^\[\d+\]$/.test(part) ? source(Number(part.slice(1, -1))) : undefined
              return found ? (
                <a key={j} href={found.url} target="_blank" rel="noreferrer" title={found.title}>
                  {found.outlet}
                </a>
              ) : (
                part
              )
            })}
          </p>
        ))}
      </div>
      <p className="fine">
        {answer.mode === 'generated'
          ? 'Written by a language model from the linked reports. Check the source before acting on it.'
          : answer.mode === 'extractive'
            ? 'Quoted headlines and model output, not rewritten.'
            : 'Only the last 14 days of reports are searched.'}
      </p>
    </>
  )
}
