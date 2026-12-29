// A team's season record line ("8-4") from a strength row, or '' when either
// half is missing. A missing loss count once printed as "1-null" under both
// teams on the NCAAF bowl page (401874425, Dec 29 2026): show the real record
// or nothing, never the word null.
export function teamRecord(row?: { wins?: number | null; losses?: number | null } | null): string {
  if (!row) return ''
  const { wins, losses } = row
  if (typeof wins !== 'number' || typeof losses !== 'number') return ''
  if (!Number.isFinite(wins) || !Number.isFinite(losses)) return ''
  return `${wins}-${losses}`
}
