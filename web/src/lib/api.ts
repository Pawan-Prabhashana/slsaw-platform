export type Language = 'en' | 'si' | 'ta'
export type Outlook = 'risk' | 'neutral' | 'opportunity'
export type Severity = 'info' | 'watch' | 'warning' | 'critical'
export type Level = 'low' | 'elevated' | 'high' | 'severe'
export type Hazard = 'flood' | 'landslide'

export interface Headline {
  article_id: string
  outlet: string
  outlet_name: string
  language: Language
  title: string
  url: string
  published_at: string
}
export interface Story {
  id: string
  title: string
  language: Language
  topic: string
  outlook: Outlook
  districts: string[]
  outlets: string[]
  languages: Language[]
  article_count: number
  first_seen: string
  last_seen: string
  score: number
  headlines: Headline[]
}
export interface HazardRisk {
  level: Level
  probability: number
  times_usual: number
  drivers: { label: string; effect: number }[]
}
export interface DistrictDay {
  district: string
  date: string
  rain_mm: number
  is_forecast: boolean
  flood: HazardRisk
  landslide: HazardRisk
}
export interface RiskOutlook {
  generated_at: string
  model_version: string
  observed_until: string
  days: DistrictDay[]
}
export interface Insight {
  id: string
  kind: 'risk' | 'opportunity'
  severity: Severity
  title: string
  why: string
  action: string
  districts: string[]
  sectors: string[]
  evidence: { label: string; url: string }[]
}
export interface Condition {
  name: string
  severity: Severity
  reason: string
  reports: number
}
export interface Activity {
  topic: string
  label: string
  series: number[]
  today: number
  expected: number
  unusual: boolean
}
export interface Overview {
  updated_at: string
  conditions: Condition[]
  activity: Activity[]
  insights: Insight[]
}
export interface Signal {
  id: string
  kind: 'port' | 'currency' | 'hazard' | 'search' | 'news_volume'
  title: string
  detail: string
  severity: Severity
  value: number | null
  expected: number | null
  unit: string
  observed_at: string
  source: string
  source_url: string
  series: { date: string; value: number }[]
}
export interface Signals {
  updated_at: string
  items: Signal[]
  sources: Record<string, { ok: boolean; error: string | null }>
}
export interface Answer {
  question: string
  mode: 'extractive' | 'generated' | 'nothing_found'
  text: string
  sources: {
    number: number
    title: string
    outlet: string
    language: Language
    url: string
    published_at: string
  }[]
}
export interface SearchHit {
  title: string
  summary: string
  url: string
  outlet_name: string
  language: Language
  topic: string
  story_id: string
  published_at: string
}
export interface Replay {
  title: string
  note: string
  displaced: Record<string, number>
  days: { date: string; districts: { district: string; rain_mm: number; flood: Level; landslide: Level }[] }[]
}
export interface Status {
  counts: Record<string, number>
  feeds: Record<
    string,
    { name: string; ok: boolean; error: string | null; last_success: string | null; items?: number }
  >
  assistant: 'extractive' | 'generated'
}
interface Scores {
  accuracy: number
  macro_f1: number
  accuracy_by_language: Record<Language, number>
}
interface RiskScores {
  roc_auc: number
  average_precision: number
  recall_at_5pct_alerts: number
  recall_at_10pct_alerts: number
}
export interface RiskEvaluation {
  years?: string
  days: number
  positives: number
  model: RiskScores
  rain_3d_baseline: RiskScores
}
export interface HazardReport {
  rolling_origin: RiskEvaluation[]
  holdout: RiskEvaluation
  recent_2025_26: { era5: RiskEvaluation; ifs: RiskEvaluation }
}
export interface ModelReports {
  news: {
    gold: number
    weak: number
    topic: { model: Scores; tfidf_baseline: Scores }
    outlook: { model: Scores; tfidf_baseline: Scores }
    stories: Record<
      'same_language' | 'cross_language',
      { pairs: number; precision: number; recall: number }
    >
  }
  flood: { flood: HazardReport; landslide: HazardReport }
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, init)
  if (!response.ok) {
    const body: { detail?: unknown } = await response.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' ? body.detail : 'The server could not handle this request.'
    throw new ApiError(response.status, detail)
  }
  return response.json() as Promise<T>
}

export interface StoryFilter {
  topic?: string
  outlook?: string
  district?: string
  sort?: 'score' | 'recent'
  hours?: number
  limit?: number
}

export const api = {
  overview: () => request<Overview>('/overview'),
  risk: () => request<RiskOutlook>('/risk'),
  replay: () => request<Replay>('/risk/replay/ditwah'),
  signals: () => request<Signals>('/signals'),
  status: () => request<Status>('/status'),
  models: () => request<ModelReports>('/models'),
  stories: (filter: StoryFilter) => {
    const query = new URLSearchParams()
    for (const [key, value] of Object.entries(filter)) if (value) query.set(key, String(value))
    return request<{ total: number; items: Story[] }>(`/stories?${query}`)
  },
  search: (q: string) => request<SearchHit[]>(`/search?q=${encodeURIComponent(q)}`),
  ask: (question: string) =>
    request<Answer>('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    }),
}
