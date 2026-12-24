import type { Language, Level, Severity } from './api'

const ZONE = 'Asia/Colombo'

export const LEVELS: Level[] = ['low', 'elevated', 'high', 'severe']
export const LEVEL_LABEL: Record<Level, string> = {
  low: 'Low',
  elevated: 'Elevated',
  high: 'High',
  severe: 'Severe',
}
export const SEVERITY_LABEL: Record<Severity, string> = {
  info: 'Normal',
  watch: 'Watch',
  warning: 'Warning',
  critical: 'Critical',
}
export const LANGUAGE_LABEL: Record<Language, string> = { en: 'English', si: 'Sinhala', ta: 'Tamil' }

export const TOPICS: Record<string, string> = {
  weather: 'Weather and environment',
  transport: 'Transport and logistics',
  energy: 'Power, fuel and water',
  economy: 'Economy and business',
  food: 'Food and farming',
  labour: 'Labour and protest',
  health: 'Health',
  tourism: 'Tourism',
  safety: 'Crime and safety',
  politics: 'Politics and government',
  education: 'Education',
  culture: 'Sport and culture',
  world: 'World news',
}

export function worst(a: Level, b: Level): Level {
  return LEVELS.indexOf(a) >= LEVELS.indexOf(b) ? a : b
}

export function ago(iso: string, now = Date.now()): string {
  const minutes = Math.max(0, Math.round((now - Date.parse(iso)) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.round(minutes / 60)
  if (hours < 24) return `${hours} h ago`
  const days = Math.round(hours / 24)
  return days === 1 ? '1 day ago' : `${days} days ago`
}

/** Calendar dates from the API have no time zone, so format them as UTC. */
export function day(iso: string, style: 'short' | 'long' = 'short'): string {
  return new Intl.DateTimeFormat('en-GB', {
    timeZone: 'UTC',
    weekday: 'short',
    day: 'numeric',
    month: style === 'long' ? 'long' : 'short',
  }).format(new Date(`${iso}T00:00:00Z`))
}

export function clock(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', { timeZone: ZONE, hour: '2-digit', minute: '2-digit' }).format(
    new Date(iso),
  )
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count.toLocaleString('en-GB')} ${count === 1 ? one : many}`
}

export function percent(value: number, digits = 0): string {
  return `${(value * 100).toFixed(digits)}%`
}
