export function statValue(market: string, value: number | null) {
  if (value == null || !Number.isFinite(value)) return '—'
  if (market !== 'time_on_ice') return String(Number(value.toFixed(2)))
  const seconds = Math.round(value * 60)
  return Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0')
}
