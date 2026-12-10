import { useEffect, useState } from 'react'

type Tour = 'all' | 'atp' | 'wta'

interface ModelProjection {
  probability: number | null
  projectedWinner: string | null
  homeAces: number | null
  awayAces: number | null
  homeDoubleFaults: number | null
  awayDoubleFaults: number | null
  totalGames: number | null
  totalGamesInterval: [number, number] | null
  totalGamesLabel?: string | null
  unavailableReason?: string | null
  modelVersion?: string
  winnerModels?: WinnerModel[]
  targetGrades?: Record<'aces' | 'double_faults' | 'total_games', TargetGrade[]>
}

interface WinnerModel {
  key: 'elo' | 'point_sim'
  label: string
  modelVersion: string
  homeProbability: number
  grade: { actual: 'home' | 'away'; brier: number; logLoss: number } | null
}

interface TargetGrade {
  modelVersion: string
  actual: unknown
  scores: {
    home?: { log_score?: number; crps?: number; mean_absolute_error?: number }
    away?: { log_score?: number; crps?: number; mean_absolute_error?: number }
    log_score?: number
    crps?: number
    mean_absolute_error?: number
  }
}

interface ModelResult {
  winner: string | null
  homeAces: number | null
  awayAces: number | null
  homeDoubleFaults: number | null
  awayDoubleFaults: number | null
  acesSourceUrl?: string | null
  doubleFaultsSourceUrl?: string | null
  totalGames: number | null
  sets: { home: number[]; away: number[] } | null
}

interface ModelMatch {
  gameId: string
  tour: 'atp' | 'wta'
  event: string | null
  round: string | null
  startTime: string | null
  lockedAt?: string | null
  preview?: boolean
  status: 'scheduled' | 'live' | 'final' | 'unknown'
  home: string
  away: string
  projection: ModelProjection | null
  odds?: {
    matchWinner: { home: number | null; away: number | null }
    totalGames: { line: number; over: number | null; under: number | null } | null
    capturedAt: string | null
  } | null
  result: ModelResult | null
  grades: {
    winner: 'correct' | 'incorrect' | null
    homeAcesError: number | null
    awayAcesError: number | null
    totalGamesError: number | null
  } | null
}

interface Payload {
  available: boolean
  reason?: string | null
  source?: string
  winnerModelSummary?: Record<string, { n: number; brier: number | null; logLoss: number | null }>
  matches: ModelMatch[]
}

function dateLabel(date: string) {
  const parsed = new Date(`${date}T12:00:00`)
  return parsed.toLocaleDateString(undefined, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' })
}

function shiftDate(value: string, offset: number) {
  const date = new Date(`${value}T12:00:00`)
  date.setDate(date.getDate() + offset)
  return date.toLocaleDateString('en-CA')
}

function localDateKey(value: string | null) {
  if (!value) return ''
  const parsed = new Date(value)
  if (Number.isNaN(parsed.getTime())) return ''
  return `${parsed.getFullYear()}-${String(parsed.getMonth() + 1).padStart(2, '0')}-${String(parsed.getDate()).padStart(2, '0')}`
}

function todayKey() {
  return localDateKey(new Date().toISOString())
}

function number(value: number | null, digits = 1) {
  return value == null || !Number.isFinite(value) ? 'n/a' : value.toFixed(digits)
}

function impliedProbability(price: number | null | undefined) {
  if (price == null) return null
  return price < 0 ? -price / (-price + 100) : 100 / (price + 100)
}

function fairPrice(probability: number) {
  const clamped = Math.min(Math.max(probability, 0.001), 0.999)
  const price = clamped >= 0.5
    ? -Math.round((100 * clamped) / (1 - clamped))
    : Math.round((100 * (1 - clamped)) / clamped)
  return price > 0 ? `+${price}` : `${price}`
}

function MatchCard({ match, showActuals }: { match: ModelMatch; showActuals: boolean }) {
  const projection = match.projection
  const result = match.result
  const status = match.status === 'final' ? 'Final' : match.status === 'live' ? 'In progress' : null
  const price = (value: number | null | undefined) => (value == null ? 'n/a' : value > 0 ? `+${value}` : `${value}`)

  // Edge compares the model's pick probability with the Vegas no-vig probability for the same side.
  const winnerPrices = match.odds?.matchWinner ?? null
  const winnerModelRows = projection?.winnerModels ?? []
  const acesGrade = projection?.targetGrades?.aces?.[0] ?? null
  const dfGrade = projection?.targetGrades?.double_faults?.[0] ?? null
  const totalGamesGrade = projection?.targetGrades?.total_games?.[0] ?? null

  // Edge on the total is the model's projected games minus the Bovada line, in games.
  const totalLine = match.odds?.totalGames ?? null
  const totalEdge = totalLine && projection?.totalGames != null ? projection.totalGames - totalLine.line : null
  const totalSide = totalEdge == null ? null : totalEdge >= 0 ? 'over' : 'under'
  const totalEdgeLabel = totalEdge == null ? 'n/a' : `${Math.abs(totalEdge).toFixed(1)} games on ${totalSide}`

  return (
    <article className="space-y-3 py-4">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <div>
          <h3 className="font-semibold text-zinc-100">{match.away} at {match.home}</h3>
          <p className="text-xs text-zinc-500">{[match.tour.toUpperCase(), match.event, match.round].filter(Boolean).join(' · ')}</p>
        </div>
        <p className="text-sm tabular-nums text-zinc-400">
          {status ?? (match.startTime ? new Date(match.startTime).toLocaleString(undefined, { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : 'Start time unknown')}
          {match.status === 'scheduled' && match.lockedAt && <span className="ml-2 text-xs text-zinc-500">Locked</span>}
        </p>
      </header>

      {projection?.unavailableReason && <p className="text-xs text-amber-400">{projection.unavailableReason}</p>}
      <div className="grid grid-cols-1 gap-x-6 gap-y-4 text-sm sm:grid-cols-2 xl:grid-cols-5">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Match winner</p>
          {projection ? <>
            {winnerModelRows.map(model => {
              const homePick = model.homeProbability >= 0.5
              const pick = homePick ? match.home : match.away
              const probability = homePick ? model.homeProbability : 1 - model.homeProbability
              const side = homePick ? 'home' : 'away'
              const pickPrice = winnerPrices?.[side] ?? null
              const otherPrice = winnerPrices?.[homePick ? 'away' : 'home'] ?? null
              const pickImplied = impliedProbability(pickPrice)
              const otherImplied = impliedProbability(otherPrice)
              const edge = pickImplied != null && otherImplied != null
                ? probability - pickImplied / (pickImplied + otherImplied)
                : null
              const gradeCorrect = model.grade ? model.grade.actual === side : null
              return <div key={model.key} className="mt-2 first:mt-1">
                <p className="text-xs text-zinc-500" title={model.modelVersion}>{model.label}</p>
                <p className="tabular-nums text-zinc-200">{pick} · {Math.round(probability * 100)}%</p>
                {model.grade && <p className={`text-xs tabular-nums ${gradeCorrect ? 'text-emerald-400' : 'text-rose-400'}`}>
                  <span aria-hidden="true">{gradeCorrect ? '✓' : '×'}</span> {gradeCorrect ? 'Correct' : 'Incorrect'} · Brier {number(model.grade.brier, 3)} · log loss {number(model.grade.logLoss, 3)}
                </p>}
                <p className="text-xs tabular-nums text-zinc-500">Fair line {fairPrice(probability)} · Vegas {price(pickPrice)} · Edge {edge == null ? 'n/a' : `${edge >= 0 ? '+' : ''}${(edge * 100).toFixed(1)} pts`}</p>
              </div>
            })}
            {winnerModelRows.length === 0 && <p className="text-zinc-400">No winner probability is available.</p>}
          </> : <p className="text-amber-400">No projection is available.</p>}
        </div>
        {result && <div>
          {result.sets && result.sets.home.length > 0 && (
            <table className="mt-1 text-xs tabular-nums text-zinc-400">
              <thead><tr><th className="pr-5 text-left font-semibold uppercase tracking-wide text-zinc-500">Set</th>
                {result.sets.home.map((_, index) => <th key={index} className="px-2 pb-1 text-center font-medium text-zinc-500">{index + 1}</th>)}
              </tr></thead>
              <tbody>
                <tr><th className="pr-5 text-left font-medium">{match.home}</th>
                  {result.sets.home.map((games, index) => <td key={index} className="px-2 py-0.5 text-center text-zinc-200">{games}</td>)}
                </tr>
                <tr><th className="pr-5 text-left font-medium">{match.away}</th>
                  {result.sets.away.map((games, index) => <td key={index} className="px-2 py-0.5 text-center text-zinc-200">{games}</td>)}
                </tr>
              </tbody>
            </table>
          )}
        </div>}
        <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Aces</p>
            {projection && <>
            <p className="text-zinc-200">{match.home} {number(projection.homeAces)}</p>
            <p className="text-zinc-200">{match.away} {number(projection.awayAces)}</p>
            </>}
            {showActuals && <>
              <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Actual</p>
              {result?.homeAces != null && result.awayAces != null ? <>
                <p className="text-zinc-200">{match.home} {result.homeAces}</p>
                <p className="text-zinc-200">{match.away} {result.awayAces}</p>
              </> : <p className="text-zinc-200">n/a</p>}
            </>}
            {acesGrade && <p className="mt-1 text-xs tabular-nums text-zinc-500" title={acesGrade.modelVersion}>
              Log score H/A {number(acesGrade.scores.home?.log_score ?? null, 3)} / {number(acesGrade.scores.away?.log_score ?? null, 3)}
            </p>}
            {projection && <>
              <div className="mt-1">
                <p className="text-xs tabular-nums text-zinc-500">Vegas line <b className="font-normal text-white">n/a</b></p>
                <p className="text-xs tabular-nums text-zinc-500">Model line <b className="font-normal text-white">{number(projection.homeAces)} / {number(projection.awayAces)}</b></p>
                <p className="text-xs text-zinc-500">Edge <b className="font-normal text-white">n/a</b></p>
              </div>
            </>}
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Double faults</p>
          {projection && <>
            <p className="text-zinc-200">{match.home} {number(projection.homeDoubleFaults)}</p>
            <p className="text-zinc-200">{match.away} {number(projection.awayDoubleFaults)}</p>
          </>}
          {showActuals && <>
            <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Actual</p>
            {result?.homeDoubleFaults != null && result.awayDoubleFaults != null ? <>
              <p className="text-zinc-200">{match.home} {result.homeDoubleFaults}</p>
              <p className="text-zinc-200">{match.away} {result.awayDoubleFaults}</p>
            </> : <p className="text-zinc-200">n/a</p>}
          </>}
          {dfGrade && <p className="mt-1 text-xs tabular-nums text-zinc-500" title={dfGrade.modelVersion}>
            Log score H/A {number(dfGrade.scores.home?.log_score ?? null, 3)} / {number(dfGrade.scores.away?.log_score ?? null, 3)}
          </p>}
        </div>
        <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-zinc-500">Total games</p>
            {projection && <>
            <p className="text-zinc-200">{number(projection.totalGames)}{projection.totalGamesInterval ? ` · ${number(projection.totalGamesInterval[0], 0)}–${number(projection.totalGamesInterval[1], 0)}` : ''}</p>
            {projection.totalGamesLabel && <p className="text-xs text-amber-400">{projection.totalGamesLabel}</p>}
            {match.grades?.totalGamesError != null && <p className="text-xs text-zinc-500">Absolute error {number(match.grades.totalGamesError)} games</p>}
            {totalGamesGrade && <p className="text-xs tabular-nums text-zinc-500" title={totalGamesGrade.modelVersion}>
              Log score {number(totalGamesGrade.scores.log_score ?? null, 3)} · CRPS {number(totalGamesGrade.scores.crps ?? null, 3)}
            </p>}
            </>}
            {showActuals && <>
              <p className="mt-2 text-xs font-semibold uppercase tracking-wide text-zinc-500">Actual</p>
              <p className="text-zinc-200">{result ? `${number(result.totalGames, 0)} games` : 'n/a'}</p>
            </>}
            {projection && <>
              <div className="mt-1">
                <p className="text-xs tabular-nums text-zinc-500">Vegas line <b className="font-normal text-white">{totalLine ? `${totalLine.line} · over ${price(totalLine.over)} / under ${price(totalLine.under)}` : 'n/a'}</b></p>
                <p className="text-xs tabular-nums text-zinc-500">Model line <b className="font-normal text-white">{projection.totalGames == null ? 'n/a' : totalSide && totalLine ? `${totalSide === 'over' ? 'Over' : 'Under'} ${totalLine.line} · ${number(projection.totalGames)} games` : `${number(projection.totalGames)} games`}</b></p>
                <p className="text-xs tabular-nums text-zinc-500">Edge <b className="font-normal text-white">{totalEdgeLabel}</b></p>
              </div>
            </>}
        </div>
      </div>
    </article>
  )
}

export default function TennisModelTab({ tour }: {
  tour: Tour
}) {
  const [view, setView] = useState<'projections' | 'record'>('projections')
  const [recordDate, setRecordDate] = useState(todayKey())
  const date = view === 'projections' ? todayKey() : recordDate
  const [payload, setPayload] = useState<Payload | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    const utcOffsetMinutes = new Date().getTimezoneOffset()
    const dates = view === 'projections'
      ? [date, shiftDate(date, 1), shiftDate(date, 2)]
      : [date]
    Promise.all(dates.map(async modelDate => {
      const response = await fetch(`/api/tennis/model?date=${encodeURIComponent(modelDate)}&tour=${tour}&utc_offset_minutes=${utcOffsetMinutes}`, { cache: 'no-store' })
      if (!response.ok) throw new Error(`Tennis model data did not load (HTTP ${response.status}).`)
      return response.json() as Promise<Payload>
    }))
      .then(payloads => {
        if (!active) return
        const matches = payloads.flatMap(data => data.matches)
        const uniqueMatches = Array.from(new Map(matches.map(match => [`${match.tour}-${match.gameId}`, match])).values())
        const available = payloads.some(data => data.available)
        setPayload({
          available,
          reason: available ? null : payloads.find(data => data.reason)?.reason ?? null,
          source: payloads.find(data => data.source)?.source,
          winnerModelSummary: payloads.find(data => data.winnerModelSummary)?.winnerModelSummary,
          matches: uniqueMatches,
        })
      })
      .catch(reason => { if (active) setError(reason instanceof Error ? reason.message : 'Tennis model data did not load.') })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [date, tour, view])

  return (
    <div className="space-y-5">
      <section className="flex flex-wrap items-center justify-between gap-3">
        <nav className="flex gap-1 rounded-full bg-zinc-900 p-1" aria-label="Tennis model views">
          {([['projections', 'Projections'], ['record', 'Record']] as const).map(([key, label]) => (
            <button key={key} type="button" onClick={() => setView(key)} aria-current={view === key ? 'page' : undefined} className={`rounded-full px-3 py-1.5 text-sm ${view === key ? 'bg-zinc-100 text-zinc-900' : 'text-zinc-400 hover:text-zinc-100'}`}>{label}</button>
          ))}
        </nav>
        {view === 'record' ? <div className="flex items-center gap-3">
          <button type="button" aria-label="Previous day" onClick={() => setRecordDate(shiftDate(recordDate, -1))}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-900 text-xl text-zinc-300 hover:bg-zinc-800">‹</button>
          <h2 className="min-w-[13rem] text-center text-sm font-semibold text-zinc-200" aria-live="polite">{dateLabel(recordDate)}</h2>
          <button type="button" aria-label="Next day" disabled={recordDate >= todayKey()} onClick={() => setRecordDate(shiftDate(recordDate, 1))}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-zinc-800 bg-zinc-900 text-xl text-zinc-300 hover:bg-zinc-800 disabled:opacity-40">›</button>
        </div> : null}
      </section>

      {error ? <p role="alert" className="rounded-xl bg-zinc-900 px-4 py-3 text-sm text-red-400">{error}</p> : null}
      {loading && !payload ? <div className="h-36 animate-pulse rounded-2xl bg-zinc-800" /> : null}
      {!loading && payload && !payload.available ? <p className="rounded-xl bg-zinc-900 px-4 py-3 text-sm text-zinc-400">{payload.reason ?? 'No tennis model projections are available for this slate yet.'}</p> : null}
      {payload?.available && payload.reason && <p className="rounded-xl bg-zinc-900 px-4 py-3 text-sm text-zinc-400">{payload.reason}</p>}
      {payload?.available && <section aria-label="Winner model grades" className="text-xs tabular-nums text-zinc-500">
        <p className="mb-1 font-semibold uppercase tracking-wide">Locked winner grades · {tour === 'all' ? 'ATP + WTA' : tour.toUpperCase()}</p>
        <div className="flex flex-wrap gap-x-5 gap-y-1">
          {([['elo', 'Elo blend'], ['point_sim', 'Serve/return simulator']] as const).map(([key, label]) => {
            const summary = payload.winnerModelSummary?.[key]
            return <p key={key}>{label} · n={summary?.n ?? 0} · Brier {summary?.brier == null ? 'n/a' : number(summary.brier, 3)} · log loss {summary?.logLoss == null ? 'n/a' : number(summary.logLoss, 3)}</p>
          })}
        </div>
      </section>}
      {payload?.available && payload.matches.length === 0 ? <p className="text-sm text-zinc-400">{view === 'projections' ? 'No ungraded projections are available.' : 'No matches for this tour and date.'}</p> : null}

      {payload?.available && payload.matches.length > 0 && (() => {
        const matches = view === 'projections'
          ? payload.matches
          : payload.matches.filter(match => localDateKey(match.startTime) === date)
        const visible = view === 'projections'
          ? matches.filter(match => match.projection?.winnerModels?.some(model => model.grade == null))
          : matches.filter(match => match.status === 'final')
        return visible.length ? (
          <section className="divide-y divide-zinc-800 rounded-2xl bg-zinc-900 px-4">
            {visible.map(match => <MatchCard key={`${match.tour}-${match.gameId}`} match={match} showActuals={view === 'record'} />)}
          </section>
        ) : <p className="text-sm text-zinc-400">{view === 'projections' ? 'No ungraded projections are available.' : 'No completed matches for this day.'}</p>
      })()}
    </div>
  )
}
