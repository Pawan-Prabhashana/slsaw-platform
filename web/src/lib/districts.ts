import { useQuery } from '@tanstack/react-query'
import type { FeatureCollection, MultiPolygon, Polygon } from 'geojson'

export type DistrictShapes = FeatureCollection<Polygon | MultiPolygon, { code: string; name: string }>

export const useShapes = () =>
  useQuery({
    queryKey: ['shapes'],
    staleTime: Infinity,
    queryFn: async () => {
      const response = await fetch('/districts.geojson')
      if (!response.ok) throw new Error('The map outline could not be loaded.')
      return (await response.json()) as DistrictShapes
    },
  })

export const DISTRICTS: Record<string, string> = {
  LK11: 'Colombo',
  LK12: 'Gampaha',
  LK13: 'Kalutara',
  LK21: 'Kandy',
  LK22: 'Matale',
  LK23: 'Nuwara Eliya',
  LK31: 'Galle',
  LK32: 'Matara',
  LK33: 'Hambantota',
  LK41: 'Jaffna',
  LK42: 'Mannar',
  LK43: 'Vavuniya',
  LK44: 'Mullaitivu',
  LK45: 'Kilinochchi',
  LK51: 'Batticaloa',
  LK52: 'Ampara',
  LK53: 'Trincomalee',
  LK61: 'Kurunegala',
  LK62: 'Puttalam',
  LK71: 'Anuradhapura',
  LK72: 'Polonnaruwa',
  LK81: 'Badulla',
  LK82: 'Monaragala',
  LK91: 'Ratnapura',
  LK92: 'Kegalle',
}

export function districtList(codes: string[], max = 3): string {
  const names = codes.map((c) => DISTRICTS[c] ?? c)
  if (names.length <= max) return names.join(', ')
  return `${names.slice(0, max).join(', ')} and ${names.length - max} more`
}
