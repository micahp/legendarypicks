import type { NextApiRequest, NextApiResponse } from 'next'
import { videosForGame } from '../../lib/nhlGoals'

// One public score feed per slate, including direct publisher goal IDs.
// Share concurrent requests and bound memory when browsing old games.
async function fetchDay(day: string) {
  const response = await fetch('https://api-web.nhle.com/v1/score/' + day, { signal: AbortSignal.timeout(8000) })
  if (!response.ok) throw new Error('NHL score HTTP ' + response.status)
  const data = await response.json()
  if (!Array.isArray(data.games)) throw new Error('Missing NHL games')
  return data.games
}
const days = new Map<string, { until: number; request: ReturnType<typeof fetchDay> }>()

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  // The league's Embed Video player is for development evaluation only.
  if (process.env.NODE_ENV !== 'development') return res.status(404).end()
  if (req.method !== 'GET') return res.status(405).end()
  const { day, home, away } = req.query
  if (typeof day !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(day) || !Number.isFinite(Date.parse(day))
      || typeof home !== 'string' || !/^[A-Z]{2,4}$/.test(home)
      || typeof away !== 'string' || !/^[A-Z]{2,4}$/.test(away)) return res.status(400).end()
  let entry = days.get(day)
  if (!entry || entry.until <= Date.now()) {
    if (days.size >= 8) days.delete(days.keys().next().value)
    entry = { until: Date.now() + 30000, request: fetchDay(day) }
    days.set(day, entry)
  }
  try {
    const videos = videosForGame(await entry.request, day, home, away)
    res.setHeader('Cache-Control', 'private, max-age=20')
    return res.json(videos)
  } catch (err) {
    console.warn('NHL goal feed unavailable', day, err)
    return res.status(503).end()
  }
}
