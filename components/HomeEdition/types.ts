// Shapes of GET /api/home/edition (backend/home_edition.py). Every piece may be empty; the
// page hides what it cannot show and never draws a placeholder number.
export interface Team { abbrev: string; name: string | null; nickname?: string | null; record: string | null; score: number | null; winner?: boolean | null }
export interface SlateGame {
  league: string; game_id: string; state: 'pre' | 'in' | 'post' | string
  status: string | null; status_detail: string | null; start_time: string | null
  period?: number | null; clock?: string | null; home: Team; away: Team; link: string
  // An explicit schedule exception (home_edition.status_flag) and a game carried over from
  // before Central midnight. Absent on older payloads.
  flag?: 'canceled' | 'postponed' | 'suspended' | 'delayed' | null; carried?: boolean
  // Set by the page when the latest refresh could not read this league: last good row kept.
  stale?: boolean
}
// One stored clip (backend/home_live.py, or the development NHL goal feed). `playback` says
// how the page can show it: a publisher link only, an X post widget, or the NHL goal player.
export type Playback = { kind: 'link' } | { kind: 'x_post'; id: string; author: string } | { kind: 'brightcove'; id: string }
export interface PlayScore { period: number; clock?: string | null; away: number; home: number; before?: { away: number; home: number } | null }
export interface HomeClip {
  league: string; game_id: string; clip_id: string; provider: string; play_id: string | null
  headline: string; poster: string | null; duration: number | null
  occurred_at: string | null; published_at: string | null; first_seen?: string | null
  kind: 'play' | 'compilation'; playback: Playback; source_url: string; play_score: PlayScore | null
}
// A started featured game's last pregame lead, as the game page serves it frozen
// (backend/home_live.py pregame_leads). Absent on older payloads.
export interface GameLead {
  league: string; game_id: string; header: string; headline: string; body: string
  window_title: string; window_text: string; caveat: string; stakes: string[]
  start_time: string; updated_at?: string | null
  featured: Lead['featured']; links: { history?: string | null; props?: string | null; share?: string | null }
}
export interface LiveFeed {
  contract: string; generated_at: string; day: string
  scoreboard: SlateGame[]; clips: HomeClip[]; failed: string[]; absent?: Record<string, string>
  leads?: GameLead[]
  // Set by the page (gameFeed.ts mergeLive): games seen called off that have left the slate.
  withdrawn?: string[]
}
// An approved image from the library (backend/editorial_images.py). Null means none is
// approved for that player, team, opponent and slot: the card keeps its team color.
export interface EditorialImage {
  id: string; url: string; focal: { x: number; y: number }; width?: number | null; height?: number | null
  credit: string | null; license?: string | null; source?: string | null; kind: string
  changes?: string | null; disclosure: string | null; test_only: boolean
  // NFL recap photos (docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md)
  alt?: string | null; scene?: string | null; tier?: number; archive_caption?: string | null
  license_name?: string | null; share_alike?: boolean; participant_caption?: string | null
}
export interface Window { games: number; cleared: number; pushes?: number; pct: number | null }
export interface Bar { date: string; opponent: string; value: number; cleared: boolean }
export interface Lead {
  current?: {
    phase: 'final' | 'live'; team?: string | null; headline: string; kind?: string
    // The featured prop graded against its pregame line (game_angle.resolution); null until graded.
    resolution?: { actual: number; line: number; side: 'over' | 'under' | 'push'; text: string } | null
  }
  league: string; game_id: string; header: string; headline: string; body: string
  window_title: string; window_text: string; caveat: string; stakes: string[]
  start_time: string; updated_at?: string; frozen: boolean; state: string
  unconfirmed?: boolean // the game left the slate and no final was read (gameFeed.ts reconcileEdition)
  images?: Record<string, EditorialImage | null>
  featured: {
    player_id: number; player: string; team: string; market: string; market_label: string
    line: number; provider: string; captured_at: string | null
    windows: Window[]; chart: Bar[]; last_five: { date: string; opponent: string; value: number; diff: number }[]
  }
  links: { history: string; props: string; share: string }
}
export interface ResearchCard {
  league: string; game_id: string; header: string; player_id: number; player: string; team: string
  market: string; market_label: string; line: number; provider: string; captured_at: string | null
  windows: Window[]; chart: Bar[]; history: string; frozen: boolean
}
export interface ResearchRow {
  league: string; game_id: string; matchup: string; start_time: string | null
  player_id: number; player: string; team: string; market: string; market_label: string
  line: number; provider: string; captured_at: string | null; free: boolean
  windows: Window[] | null; history: string
}
export interface StoryCard {
  id: string; league: string; game_id: string; kind: string; title: string; excerpt?: string
  story_time?: string; start_time?: string; link?: string
  image?: EditorialImage | null
  fallback?: import('../News/RecapMedia').ScoreFallback | null
  lead?: { headline: string; featured?: { player?: string; market_label?: string; line?: number; provider?: string; windows?: Window[] } }
}
export interface AroundItem { league: string; headline: string; url: string; source: string; published: string; layer: string }
export interface TrendingItem {
  game_id?: string | null
  league: string; player_id: number; player: string | null; team: string | null; market: string
  market_label: string; line: number | null; opens: number; free: boolean; history: string
}
// `research.trimmed`: the page left out rows whose game has started, so the counts are old.
export interface Edition {
  contract: string; generated_at: string; day: string
  scoreboard: SlateGame[]
  recent_finals?: SlateGame[]
  lead: Lead | null
  discoveries: Lead[]
  free_research: ResearchCard[]
  stories: StoryCard[]
  around: AroundItem[]
  research: { leagues: { league: string; label: string; count: number }[]; total: number; free: number; rows: ResearchRow[]; trimmed?: boolean }
  trending: TrendingItem[]
  absent: Record<string, string>
}
export type Load<T> = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: T }
