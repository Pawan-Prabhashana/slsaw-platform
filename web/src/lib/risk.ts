import type { MapDatum } from '../components/IslandMap'
import type { DistrictDay, Hazard, Overview, RiskOutlook } from './api'
import { LEVEL_LABEL, day, plural, worst } from './format'

const LIST = new Intl.ListFormat('en-GB')

export type Layer = Hazard | 'combined'

export function forecastDays(outlook: RiskOutlook): string[] {
  return [...new Set(outlook.days.map((d) => d.date))].sort()
}

export function levelOf(d: DistrictDay, layer: Layer) {
  return layer === 'combined' ? worst(d.flood.level, d.landslide.level) : d[layer].level
}

export function mapData(outlook: RiskOutlook, date: string, layer: Layer): Record<string, MapDatum> {
  return Object.fromEntries(
    outlook.days
      .filter((d) => d.date === date)
      .map((d) => [
        d.district,
        { level: levelOf(d, layer), note: `${LEVEL_LABEL[levelOf(d, layer)]} risk, ${Math.round(d.rain_mm)} mm rain` },
      ]),
  )
}

/** The day with the most districts at high or severe, or the first day when none are. */
export function peakDay(outlook: RiskOutlook): string {
  const days = forecastDays(outlook)
  const weight = (date: string) =>
    outlook.days
      .filter((d) => d.date === date)
      .reduce((sum, d) => sum + { low: 0, elevated: 0, high: 1, severe: 3 }[levelOf(d, 'combined')], 0)
  return days.reduce((best, d) => (weight(d) > weight(best) ? d : best), days[0]!)
}

export function headline(outlook: RiskOutlook | undefined, overview: Overview | undefined): string {
  const parts: string[] = []
  if (outlook) {
    const date = peakDay(outlook)
    const hit = outlook.days.filter((d) => d.date === date && ['high', 'severe'].includes(levelOf(d, 'combined')))
    if (hit.length) parts.push(`${plural(hit.length, 'district')} at high flood or landslide risk on ${day(date, 'long')}.`)
    else parts.push('No district is at high flood or landslide risk this week.')
  }
  const troubled = overview?.conditions.filter((c) => c.name !== 'Weather' && c.severity !== 'info') ?? []
  if (overview)
    parts.push(
      troubled.length
        ? `Also watch ${LIST.format(troubled.map((c) => c.name.toLowerCase()))}.`
        : 'Transport, energy, labour and the economy look normal.',
    )
  return parts.join(' ')
}
