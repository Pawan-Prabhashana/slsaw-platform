import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { StoryItem } from '../components/StoryItem'
import type { Story } from '../lib/api'
import { AskPage } from '../pages/AskPage'

const report = (id: string, language: 'en' | 'si', title: string) => ({
  article_id: id,
  outlet: id,
  outlet_name: `Outlet ${id}`,
  language,
  title,
  url: `https://example.lk/${id}`,
  published_at: new Date().toISOString(),
})
const story: Story = {
  id: 's',
  title: 'Dengue cases pass 121,000',
  language: 'en',
  topic: 'health',
  outlook: 'risk',
  districts: ['LK11'],
  outlets: ['a', 'b'],
  languages: ['en', 'si'],
  article_count: 2,
  first_seen: new Date().toISOString(),
  last_seen: new Date().toISOString(),
  score: 50,
  headlines: [report('a', 'en', 'Dengue cases pass 121,000'), report('b', 'si', 'ඩෙංගු රෝගීන් 121,218යි')],
}

afterEach(() => vi.unstubAllGlobals())

describe('StoryItem', () => {
  it('reveals each report with its language set', async () => {
    render(<StoryItem story={story} />)
    expect(screen.queryByText('ඩෙංගු රෝගීන් 121,218යි')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: '2 reports in English, Sinhala' }))
    expect(screen.getByText('ඩෙංගු රෝගීන් 121,218යි')).toHaveAttribute('lang', 'si')
  })
})

describe('AskPage', () => {
  const show = () =>
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/ask?q=dengue']}>
          <AskPage />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  const reply = (body: unknown, status = 200) => Promise.resolve(new Response(JSON.stringify(body), { status }))

  it('turns citations into links to the outlet', async () => {
    const answer = {
      question: 'dengue',
      mode: 'extractive',
      text: 'Dengue cases pass 121,000 [1]',
      sources: [{ number: 1, title: 't', outlet: 'Newswire', language: 'en', url: 'https://n.lk/1', published_at: '' }],
    }
    vi.stubGlobal('fetch', (url: string) => reply(url.includes('/ask') ? answer : []))
    show()
    expect(await screen.findByRole('link', { name: 'Newswire' })).toHaveAttribute('href', 'https://n.lk/1')
  })

  it('shows the reason when the server refuses', async () => {
    vi.stubGlobal('fetch', () => reply({ detail: 'Too many requests. Wait a few seconds and try again.' }, 429))
    show()
    expect((await screen.findAllByRole('alert'))[0]).toHaveTextContent('Too many requests')
  })
})
