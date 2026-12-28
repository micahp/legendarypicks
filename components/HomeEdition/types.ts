// Shapes of GET /api/home/edition (backend/home_edition.py). Every piece may be empty; the
// page hides what it cannot show and never draws a placeholder number.
export interface Team { abbrev: string; name: string | null; nickname?: string | null; record: string | null; score: number | null; winner?: boolean | null }
export interface SlateGame {
  league: string; game_id: string; state: 'pre' | 'in' | 'post' | string
  status: string | null; status_detail: string | null; start_time: string | null
  period?: number | null; clock?: string | null; home: Team; away: Team; link: string
}
// An approved image from the library (backend/editorial_images.py). Null means none is
// approved for that player, team, opponent and slot: the card keeps its team color.
export interface EditorialImage {
  id: string; url: string; focal: { x: number; y: number }; width?: number | null; height?: number | null
  credit: string | null; license?: string | null; source?: string | null; kind: string
  changes?: string | null; disclosure: string | null; test_only: boolean
}
export interface Window { games: number; cleared: number; pushes?: number; pct: number }
export interface Bar { date: string; opponent: string; value: number; cleared: boolean }
export interface Lead {
  current?: { phase: 'final' | 'live'; team?: string | null; headline: string }
  league: string; game_id: string; header: string; headline: string; body: string
  window_title: string; window_text: string; caveat: string; stakes: string[]
  start_time: string; updated_at?: string; frozen: boolean; state: string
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
// The best sportsbook price on each side of the row's exact line (home_edition.best_prices).
// DFS apps' nominal prices never appear here. Null: no sportsbook prices this line.
export interface Price { price: number; book: string }
export interface Odds { over: Price | null; under: Price | null; books: number }
// Expected return per $1 at the best price for the better side, from the last 20 (or 10) games
// against today's line (home_edition.ev_of). Null wherever the windows are locked or missing.
export interface Ev { side: 'over' | 'under'; value: number; pct: number; games: number; price: number; book: string }
export interface ResearchRow {
  league: string; game_id: string; matchup: string; start_time: string | null
  player_id: number; player: string; team: string; market: string; market_label: string
  line: number; provider: string; captured_at: string | null; free: boolean
  windows: Window[] | null; history: string
  odds?: Odds | null; ev?: Ev | null
}
export interface StoryCard {
  id: string; league: string; game_id: string; kind: string; title: string; excerpt?: string
  story_time?: string; start_time?: string; link?: string
  image?: EditorialImage | null
  lead?: { headline: string; featured?: { player?: string; market_label?: string; line?: number; provider?: string; windows?: Window[] } }
}
export interface AroundItem { league: string; headline: string; url: string; source: string; published: string; layer: string }
export interface TrendingItem {
  league: string; player_id: number; player: string | null; team: string | null; market: string
  market_label: string; line: number | null; opens: number; free: boolean; history: string
}
export interface Edition {
  contract: string; generated_at: string; day: string
  scoreboard: SlateGame[]
  lead: Lead | null
  discoveries: Lead[]
  free_research: ResearchCard[]
  stories: StoryCard[]
  around: AroundItem[]
  research: { leagues: { league: string; label: string; count: number }[]; total: number; free: number; rows: ResearchRow[] }
  trending: TrendingItem[]
  absent: Record<string, string>
}
export type Load<T> = { status: 'loading' } | { status: 'error' } | { status: 'ready'; data: T }
