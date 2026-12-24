import { useState, type FormEvent } from 'react'
import { Link, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { plural } from './lib/format'
import { useLive, type LiveState } from './lib/hooks'
import { AskPage } from './pages/AskPage'
import { ModelsPage } from './pages/ModelsPage'
import { OverviewPage } from './pages/OverviewPage'
import { RiskPage } from './pages/RiskPage'
import { SignalsPage } from './pages/SignalsPage'
import { StoriesPage } from './pages/StoriesPage'

const LIVE: Record<LiveState, string> = { connecting: 'Connecting', live: 'Live', offline: 'Reconnecting' }

export function App() {
  const live = useLive()
  const navigate = useNavigate()
  const [text, setText] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const q = text.trim()
    if (q.length >= 3) navigate(`/ask?q=${encodeURIComponent(q)}`)
  }

  return (
    <>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <header className="masthead">
        <Link to="/" className="brand">
          SLSAW
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Overview
          </NavLink>
          <NavLink to="/stories">Stories</NavLink>
          <NavLink to="/risk">Flood risk</NavLink>
          <NavLink to="/signals">Signals</NavLink>
          <NavLink to="/models">Models</NavLink>
        </nav>
        <form role="search" onSubmit={submit}>
          <input
            type="search"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Ask in English, සිංහල or தமிழ்"
            aria-label="Ask a question or search reports"
            maxLength={300}
          />
          <button type="submit">Ask</button>
        </form>
        <span className={`live live-${live.state}`}>{LIVE[live.state]}</span>
      </header>
      {live.fresh > 0 && (
        <button type="button" className="fresh" onClick={live.show}>
          Show {plural(live.fresh, 'updated story', 'updated stories')}
        </button>
      )}
      <main id="main">
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/stories" element={<StoriesPage />} />
          <Route path="/risk" element={<RiskPage />} />
          <Route path="/signals" element={<SignalsPage />} />
          <Route path="/models" element={<ModelsPage />} />
          <Route path="/ask" element={<AskPage />} />
          <Route
            path="*"
            element={
              <p className="notice">
                There is no page here. <Link to="/">Go to the overview</Link>
              </p>
            }
          />
        </Routes>
      </main>
      <footer>
        <p>
          SLSAW is an independent project, not an official warning service. For emergencies in Sri Lanka follow the
          Disaster Management Centre (call 117).
        </p>
      </footer>
    </>
  )
}
