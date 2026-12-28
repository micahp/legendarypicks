import { useEffect, useState } from 'react'
import { SportsService } from '../../services/sports'
import { stopGameRadio } from '../Scores/GameRadioButton'

import XHighlights, { selections } from './XHighlights'

export interface Clip {
  id: string
  title: string
  url: string
  playId: string | null
  thumbnail?: string
  duration?: number
  source?: string
}

type Feed = { gameId: string; clips: Clip[]; checkedAt: string | null; failed?: boolean }

// Only poll our local catalog while visible. Never open the Play-by-Play
// endpoint on behalf of someone browsing highlights.
export function useHighlights(gameId?: string, live = false) {
  const [feed, setFeed] = useState<Feed>()
  useEffect(() => {
    if (!gameId) return
    let active = true
    let busy = false
    async function refresh() {
      if (busy) return
      busy = true
      try {
        const data = await SportsService.getNFLHighlights(gameId)
        if (data.gameId !== gameId || !Array.isArray(data.clips)) throw new Error('Invalid highlights')
        if (active) setFeed(data)
      } catch {
        if (active) setFeed(prev => prev?.gameId === gameId
          ? { ...prev, failed: true } : { gameId, checkedAt: null, clips: [], failed: true })
      } finally {
        busy = false
      }
    }
    refresh()
    const timer = live ? window.setInterval(refresh, 60000) : undefined
    return () => { active = false; window.clearInterval(timer) }
  }, [gameId, live])
  return gameId && feed?.gameId === gameId ? feed : undefined
}

export function ClipLink({ clip, compact = false }: { clip: Clip; compact?: boolean }) {
  const seconds = clip.duration
  return (
    <a href={clip.url} target="_blank" rel="noopener noreferrer" onClick={stopGameRadio} aria-label={`Watch on ${clip.source || 'NFL.com'}: ${clip.title}`}
      className={`group flex gap-3 text-sm items-center ${compact ? 'my-2 w-fit' : 'py-3'}`}>
      <span className={`relative flex shrink-0 items-center justify-center rounded-lg overflow-hidden bg-zinc-800 aspect-video ${compact ? 'w-28' : 'w-28 sm:w-48'}`}>
        {clip.thumbnail && <img src={clip.thumbnail} loading="lazy" alt="" onError={e => { e.currentTarget.hidden = true }}
          className="absolute inset-0 w-full h-full object-cover" />}
        <span aria-hidden className="relative rounded-full px-2 py-1 text-white bg-black/70 group-hover:bg-blue-600">
          <svg width="15" height="20" viewBox="0 0 16 20" fill="currentColor"><path d="M3 3L15 10L3 17Z" /></svg>
        </span>
        {!!seconds && <span className="absolute bottom-1 right-1 bg-black/80 text-white text-[10px] rounded px-1">
          {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
        </span>}
      </span>
      <span>
        {!compact && <span className="block font-bold text-zinc-100 group-hover:text-blue-300">{clip.title}</span>}
        <span className="text-xs text-blue-300">{clip.source || 'NFL.com'} <svg className="inline" width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden><path d="M3 13L13 3M4 3H13V12" /></svg></span>
      </span>
    </a>
  )
}

export default function Highlights({ feed }: { feed?: Feed }) {
  if (!feed) return <p role="status">Loading highlights…</p>
  const posts = selections[feed.gameId]
  if (!feed.checkedAt && !posts && !feed.clips.length) return <p role="status">Highlights are unavailable right now.</p>
  return (
    <section aria-label="NFL highlights">
      <div className="flex flex-wrap justify-between gap-2 items-center">
        <h2 className="font-bold text-xl">Game highlights</h2>
        {feed.checkedAt && <span className="text-xs text-zinc-400">Last checked {new Date(feed.checkedAt).toLocaleString()}</span>}
      </div>
      {posts && <XHighlights key={feed.gameId} posts={posts} />}
      {feed.failed && !posts && <p role="status">Refresh failed. Showing the last available clips.</p>}
      {!posts && !feed.clips.length && <p className="mt-4">No clips in the latest NFL.com update.</p>}
      {feed.clips.map(clip => <ClipLink key={clip.id} clip={clip} />)}
    </section>
  )
}
