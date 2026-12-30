import type { NextApiRequest, NextApiResponse } from 'next'
import { findScoreGame, recapForGame, videosForGame } from '../../lib/nhlGoals'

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

async function fetchThumbnails(gameId: number) {
  const query = new URLSearchParams({ 'context.slug': 'nhl' })
  query.append('tags.slug', 'gameid-' + gameId)
  const response = await fetch('https://forge-dapi.d3.nhle.com/v2/content/en-US/videos?' + query, {
    signal: AbortSignal.timeout(2500),
  })
  if (!response.ok) throw new Error('NHL goal thumbnails HTTP ' + response.status)
  const { items } = await response.json()
  if (!Array.isArray(items)) throw new Error('Missing NHL goal thumbnails')
  const images = new Map<string, { thumbnail: string; duration?: number }>()
  for (const item of items) {
    const id = item.fields?.brightcoveId
    const template = item.thumbnail?.templateUrl
    if (typeof id === 'string' && typeof template === 'string' &&
      /^https:\/\/media\.d3\.nhle\.com\/image\/private\/\{formatInstructions\}\/prd\/[a-z0-9]+$/i.test(template)) {
      const parts = /^(\d+):([0-5]\d):([0-5]\d)$/.exec(item.fields.duration || '')
      const duration = parts ? Number(parts[1]) * 3600 + Number(parts[2]) * 60 + Number(parts[3]) : undefined
      images.set(id, { thumbnail: template.replace('{formatInstructions}', 't_ratio16_9-size20'), duration })
    }
  }
  return images
}

// Fetch publisher thumbnails once per game refresh, not once for each replay.
const thumbnails = new Map<number, { until: number; request: ReturnType<typeof fetchThumbnails> }>()
function gameThumbnails(gameId: number) {
  const stored = thumbnails.get(gameId)
  if (stored && stored.until > Date.now()) return stored.request
  if (thumbnails.size >= 32) thumbnails.delete(thumbnails.keys().next().value)
  const request = fetchThumbnails(gameId).catch(err => {
    console.warn('NHL goal thumbnails unavailable', gameId, err)
    return new Map<string, { thumbnail: string; duration?: number }>()
  })
  thumbnails.set(gameId, { until: Date.now() + 30000, request })
  return request
}

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  // Enable outside development only for a deployment cleared for NHL embeds.
  if (process.env.NODE_ENV !== 'development' && process.env.NEXT_PUBLIC_LP_NHL_EMBEDS !== '1') return res.status(404).end()
  if (req.method !== 'GET') return res.status(405).end()
  const { day, home, away } = req.query
  // With home and away: one game's goal videos. With the day alone: every game of that day,
  // so the homepage reads one response per slate instead of one per game.
  const allGames = home === undefined && away === undefined
  if (typeof day !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(day) || !Number.isFinite(Date.parse(day))
      || (!allGames && (typeof home !== 'string' || !/^[A-Z]{2,4}$/.test(home)
      || typeof away !== 'string' || !/^[A-Z]{2,4}$/.test(away)))) return res.status(400).end()
  let entry = days.get(day)
  if (!entry || entry.until <= Date.now()) {
    if (days.size >= 8) days.delete(days.keys().next().value)
    entry = { until: Date.now() + 30000, request: fetchDay(day) }
    days.set(day, entry)
  }
  try {
    const games = await entry.request
    if (allGames) {
      res.setHeader('Cache-Control', 'private, max-age=20')
      const out = []
      for (const g of games) {
        if (g.gameDate !== day) continue
        const h = g.homeTeam?.abbrev, a = g.awayTeam?.abbrev
        if (typeof h !== 'string' || typeof a !== 'string') continue
        const videos = videosForGame(games, day, h, a)
        const recap = recapForGame(g)
        const images = (videos.length || recap) && g.id ? await gameThumbnails(g.id) : undefined
        out.push({ home: h, away: a, recap: recap && { ...recap, ...images?.get(recap.id) },
          videos: videos.map(video => ({ ...video, ...images?.get(video.id) })) })
      }
      return res.json({ day, games: out })
    }
    const videos = videosForGame(games, day, home as string, away as string)
    const gameId = videos.length ? findScoreGame(games, day, home as string, away as string)?.id : undefined
    res.setHeader('Cache-Control', 'private, max-age=20')
    if (!gameId) return res.json(videos)
    const images = await gameThumbnails(gameId)
    return res.json(videos.map(video => ({ ...video, thumbnail: images.get(video.id)?.thumbnail })))
  } catch (err) {
    console.warn('NHL goal feed unavailable', day, err)
    return res.status(503).end()
  }
}
