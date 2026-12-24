import { describe, expect, it } from 'vitest'
import type { DistrictDay, Level, Overview, RiskOutlook } from '../lib/api'
import { districtList } from '../lib/districts'
import { ago, day, plural } from '../lib/format'
import { headline, mapData, peakDay } from '../lib/risk'

const hazard = (level: Level) => ({ level, probability: 0.1, times_usual: 2, drivers: [] })
const cell = (district: string, date: string, flood: Level, landslide: Level = 'low'): DistrictDay => ({
  district,
  date,
  rain_mm: 12.4,
  is_forecast: true,
  flood: hazard(flood),
  landslide: hazard(landslide),
})
const outlook = (days: DistrictDay[]): RiskOutlook => ({
  generated_at: '2026-12-24T10:00:00Z',
  model_version: 't',
  observed_until: '2026-12-18',
  days,
})
const overview = (severity: 'info' | 'watch'): Overview => ({
  updated_at: '',
  activity: [],
  insights: [],
  conditions: ['Transport', 'Energy', 'Labour'].map((name) => ({ name, severity, reason: '', reports: 0 })),
})

describe('format', () => {
  it('describes elapsed time', () => {
    const now = Date.parse('2026-12-24T12:00:00Z')
    expect(ago('2026-12-24T11:59:50Z', now)).toBe('just now')
    expect(ago('2026-12-24T11:15:00Z', now)).toBe('45 min ago')
    expect(ago('2026-12-23T12:00:00Z', now)).toBe('1 day ago')
    expect(ago('2026-12-24T13:00:00Z', now)).toBe('just now')
  })
  it('does not shift calendar dates by time zone', () => expect(day('2026-12-25')).toBe('Fri 25 Dec'))
  it('counts', () => {
    expect(plural(1, 'story', 'stories')).toBe('1 story')
    expect(plural(1200, 'report')).toBe('1,200 reports')
  })
  it('shortens long district lists', () =>
    expect(districtList(['LK11', 'LK12', 'LK13', 'LK21', 'LK22'])).toBe('Colombo, Gampaha, Kalutara and 2 more'))
})

describe('risk', () => {
  const data = outlook([
    cell('LK11', '2026-12-24', 'elevated'),
    cell('LK21', '2026-12-24', 'low'),
    cell('LK11', '2026-12-25', 'low'),
    cell('LK21', '2026-12-25', 'elevated', 'severe'),
  ])
  it('opens on the worst day', () => expect(peakDay(data)).toBe('2026-12-25'))
  it('shows the higher of the two hazards', () => {
    expect(mapData(data, '2026-12-25', 'combined').LK21?.level).toBe('severe')
    expect(mapData(data, '2026-12-25', 'flood').LK21).toEqual({ level: 'elevated', note: 'Elevated risk, 12 mm rain' })
  })
  it('writes the headline', () => {
    expect(headline(data, overview('info'))).toBe(
      '1 district at high flood or landslide risk on Fri 25 December. Transport, energy, labour and the economy look normal.',
    )
    expect(headline(outlook([cell('LK11', '2026-12-24', 'low')]), overview('watch'))).toBe(
      'No district is at high flood or landslide risk this week. Also watch transport, energy and labour.',
    )
  })
})
