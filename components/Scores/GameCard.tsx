import TeamLogo from '../TeamLogo'
import { useRouter } from 'next/router'
import { formatLiveStatus, isSoccerLeague } from '../../lib/liveGameStatus'
import type { LivePeriod } from '../../lib/liveGameStatus'
import { audioForGame } from '../../lib/gameAudio'
import GameRadioButton from './GameRadioButton'
import { useRadioBlackout } from '../../lib/useRadioBlackouts'

interface TeamInfo {
  teamId: string
  name: string
  athleteId?: string
  seed?: number
  nickname?: string
  logo?: string | null
  score?: number
  winner?: boolean
  // EWC bracket dependency label for an undecided slot ("Winner of X–Y").
  label?: string
  pending?: boolean
  unavailable?: boolean
}

interface TennisSet {
  homeScore: number
  awayScore: number
}

interface GameProps {
  gameId: string
  detailGameId?: string
  league?: string
  homeTeam: TeamInfo
  awayTeam: TeamInfo
  startTime: string
  status: 'SCHEDULED' | 'LIVE' | 'FINAL'
  statusDetail?: string   // ESPN "Final/10" etc.
  isPreseason?: boolean   // publisher-filed preseason; labelled on every league that says so
  subtitle?: string
  showScheduledTime?: boolean
  // Tennis: array of set scores [home, away] for each set
  sets?: TennisSet[]
  // Live game period details (only present when LIVE)
  livePeriod?: LivePeriod
  // UFC finish (a final with no score shows the method): "Submission" /
  // "KO/TKO" / "Decision", the round it ended in, and the clock in that round.
  outcomeMethod?: string
  outcomeRound?: number
  outcomeClock?: string
}

function getStatusBadge(status: GameProps['status']) {
  return status === 'LIVE'
    ? 'bg-red-500/10 text-red-500 border border-red-500/20'
    : status === 'FINAL'
    ? 'bg-zinc-800 text-zinc-400'
    : 'bg-blue-500/10 text-blue-400 border border-blue-500/20'
}

function getStatusLabel(status: GameProps['status'], statusDetail?: string, league?: string) {
  if (status === 'LIVE') return 'LIVE'
  // Postponed / cancelled: ESPN closes the event (state=post, score 0-0) for a match that
  // never happened. Measured 2026-10-02: RBNY v STL read "0 0 FINAL" on 09-26 and was
  // actually played 09-30. Same shape as SUSPENDED below, and checked before it.
  if (status === 'FINAL' && statusDetail && /postpon/i.test(statusDetail)) return 'POSTPONED'
  if (status === 'FINAL' && statusDetail && /cancel/i.test(statusDetail)) return 'CANCELED'
  if (status === 'FINAL' && statusDetail && /abandon/i.test(statusDetail)) return 'ABANDONED'
  // Suspended ≠ final: ESPN closes the event (state=post) but the match isn't over.
  if (status === 'FINAL' && statusDetail && /susp/i.test(statusDetail)) return 'SUSPENDED'
  // Walkover: the publisher ended the match before it started — not a "Final" with a score.
  if (status === 'FINAL' && statusDetail && /walkover/i.test(statusDetail)) return 'WALKOVER'
  // Retirement mid-match: the publisher ends it with no winner on the court. Measured
  // 2026-08-19: six atp/wta finals carried status_detail='Retired' this week and the
  // card read plain FINAL, so the reader could not tell the match stopped early.
  if (status === 'FINAL' && statusDetail && /retired/i.test(statusDetail)) return 'RETIRED'
  // Shootout / extra time: a soccer final that ended 1-1 on pens is not a draw. The
  // backend computes "FT (Pens)" / "FT (AET)" (espn_client soccer branch); show it.
  if (status === 'FINAL' && statusDetail && /pens|aet|shootout/i.test(statusDetail)) return statusDetail
  // Extra innings / OT: ESPN gives "Final/10", "Final/OT" — show it instead of plain FINAL.
  if (status === 'FINAL') {
    if (statusDetail && statusDetail.includes('/')) return statusDetail
    return isSoccerLeague(league) ? 'FULL TIME' : 'FINAL'
  }
  return 'SCHEDULED'
}

export default function GameCard(g: GameProps) {
  const router = useRouter()
  const time = new Date(g.startTime)
  const timeLabel = time.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  // Home team's radio first; the away team's when the home club has no verified stream.
  const radio = g.status === 'FINAL' ? null : audioForGame(g.league, g.homeTeam?.teamId, g.awayTeam?.teamId)[0] ?? null
  // MLB/NBA team radio is blacked out outside the home market; the backend samples it while live.
  const blackout = useRadioBlackout(g.gameId, !!radio && g.status === 'LIVE' && (g.league === 'MLB' || g.league === 'NBA'))

  // UFC suppresses time on shared score surfaces; a schedule can opt in.
  const isUFC = g.league === 'UFC'
  const isTennis = g.league === 'ATP' || g.league === 'WTA'
  // Leagues with a real detail page (box score / play-by-play / game info tabs). NFL + WC were
  // added with the per-tab endpoints, so their cards must be clickable too — else the pages we built
  // are unreachable. CoD is clickable only when its score-source fixture has a verified PandaScore id.
  const hasDetail = ['NBA', 'NHL', 'MLB', 'NFL', 'NCAAF', 'WC', 'LCUP', 'MLS', 'LIGAMX', 'UNL', 'FRIENDLIES'].includes(g.league || '')
    || (g.league === 'COD' && !!g.detailGameId)
  const isTeamSport = g.league === 'NBA' || g.league === 'NHL' || g.league === 'MLB' || g.league === 'NFL'
  const isSoccer = g.league === 'WC' || g.league === 'LCUP' || g.league === 'MLS'

  const teamLabel = (t: GameProps['homeTeam']) => {
    if (isTennis && t.seed) return `(${t.seed}) ${t.name}`
    // An unresolved EWC participant renders its dependency label, never a bare TBD.
    if (t.label) return t.label
    if (!isTeamSport) return t.name
    if (t.nickname) return `${t.teamId} ${t.nickname}`
    return t.teamId || t.name
  }
  // Unresolved participants get quiet, italic dependency text; no invented score/logo.
  const sideClass = (t: GameProps['homeTeam']) => {
    if (t.pending || t.unavailable) return 'italic text-zinc-500'
    return null
  }

  // What to show in the top-right area:
  // - SCHEDULED: show time in the pill's slot (except UFC)
  // - LIVE: show the explicit LIVE state plus publisher phase/clock
  // - FINAL: show FINAL badge (no time)
  const showTime = g.status === 'SCHEDULED' && (!isUFC || g.showScheduledTime)
  const showStatusBadge = g.status === 'LIVE' || g.status === 'FINAL'
  // A postponed, cancelled or abandoned match is closed (FINAL) but was never played.
  const notPlayed = g.status === 'FINAL' && !!g.statusDetail
    && /postpon|cancel|abandon/i.test(g.statusDetail)
  // Scores only exist once a game starts — never render 0–0 before first pitch/tip/puck,
  // and never for a match that did not happen.
  const showScore = (g.status === 'LIVE' || g.status === 'FINAL') && !notPlayed

  // Winner/loser dimming — same treatment as ScoreStrip on the detail page
  const isFinal = g.status === 'FINAL' && !notPlayed
  // Soccer (WC, LCUP, MLS): the winner comes from the publisher's flag, never from the
  // score — a shootout-decided final is 1-1 with a winner. ESPN publishes the flag on
  // every finished competitor (measured 2026-08-19: all 11 MLS finals and 6 LCUP
  // shootout games carried winner true/false). Draws carry no flag on either side.
  const isSoccerFinal = isFinal && (g.league === 'WC' || g.league === 'LCUP' || g.league === 'MLS')
  const isUFCFinal = isFinal && g.league === 'UFC'
  const homeWon = isFinal
    ? (isSoccerFinal ? !!(g as any).homeTeam?.winner === true
       : isUFCFinal ? g.homeTeam.winner === true
       : (g.homeTeam.score !== undefined && g.awayTeam.score !== undefined && g.homeTeam.score! > g.awayTeam.score!))
    : false
  const awayWon = isFinal
    ? (isSoccerFinal ? !!(g as any).awayTeam?.winner === true
       : isUFCFinal ? g.awayTeam.winner === true
       : (g.homeTeam.score !== undefined && g.awayTeam.score !== undefined && g.awayTeam.score! > g.homeTeam.score!))
    : false
  // Draw: neither side dimmed
  const isDraw = isSoccerFinal && !homeWon && !awayWon

  const handleClick = () => {
    if (hasDetail) {
      const href = g.league === 'COD'
        ? `/game/call-of-duty/${g.detailGameId}`
        : `/game/${g.league?.toLowerCase()}/${g.detailGameId || g.gameId}`
      router.push(href)
    }
  }

  // UFC has no score; a final shows the finish instead, same slot as a score:
  // "SUB · R3 1:24" on the winner's line. The label is compact the way a box
  // score is; the full method is already on the detail page.
  const UFC_METHOD_SHORT: Record<string, string> = {
    'Submission': 'SUB', 'KO/TKO': 'KO/TKO', 'Decision': 'DEC',
    'Draw': 'DRAW', 'No Contest': 'NC', 'DQ': 'DQ',
  }
  const outcomeLabel = isUFCFinal && g.outcomeMethod
    ? [UFC_METHOD_SHORT[g.outcomeMethod] || g.outcomeMethod,
       g.outcomeRound || g.outcomeClock
         ? `R${g.outcomeRound ?? '?'}${g.outcomeClock ? ` ${g.outcomeClock}` : ''}`
         : ''].filter(Boolean).join(' · ')
    : null

  return (
    <div
      onClick={handleClick}
      className={`-mx-3 rounded-lg px-3 py-3 text-zinc-100 transition-colors ${hasDetail ? 'hover:bg-zinc-800/50 cursor-pointer' : ''}`}
    >
      {(showStatusBadge || showTime) && (
      <div className="flex items-center justify-between text-xs text-zinc-400 mb-2">
        <span className="flex items-center gap-2">
        </span>

        {/* Right side: status badge (LIVE/FINAL). A scheduled game shows its start time in the
            same slot, so a game's state always reads from one place. */}
        {showStatusBadge ? (
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${getStatusBadge(g.status)}`}
          >
            {g.status === 'LIVE' ? formatLiveStatus(g.livePeriod, g.statusDetail, g.league) : getStatusLabel(g.status, g.statusDetail, g.league)}
          </span>
        ) : (
          <span className="text-xs text-zinc-400">{timeLabel}</span>
        )}
      </div>
      )}

      {isTennis && g.sets && g.sets.length > 0 ? (
        /* Tennis scoreboard: each player's games-per-set as aligned columns.
           Winner of each set is emphasized; match winner's name stays bright. */
        <div className="space-y-2">
          {([['home', g.homeTeam] as const, ['away', g.awayTeam] as const]).map(([side, team]) => {
            const homeSets = g.sets!.filter(s => s.homeScore > s.awayScore).length
            const awaySets = g.sets!.filter(s => s.awayScore > s.homeScore).length
            const won = isFinal && (side === 'home' ? homeSets > awaySets : awaySets > homeSets)
            return (
            <div key={side} className="flex items-center justify-between gap-3">
              <span className={`font-semibold truncate ${isFinal ? (won ? 'text-white' : 'text-zinc-500') : 'text-zinc-200'}`}>{teamLabel(team)}</span>
              <div className="flex gap-1 shrink-0 tabular-nums">
                {g.sets!.map((set, i) => {
                  const mine = side === 'home' ? set.homeScore : set.awayScore
                  const theirs = side === 'home' ? set.awayScore : set.homeScore
                  const wonSet = mine > theirs
                  return (
                    <span key={i} className={`w-6 text-center text-lg ${wonSet ? 'text-white font-bold' : 'text-zinc-500'}`}>{mine}</span>
                  )
                })}
              </div>
            </div>
            )
          })}
        </div>
      ) : (
        <div className="space-y-3">
          <div className="flex justify-between items-center">
            <span className="flex min-w-0 items-center gap-2">
              <TeamLogo league={g.league} team={{ ...g.homeTeam, name: g.homeTeam.label || g.homeTeam.name, abbrev: g.homeTeam.teamId }} size={22} />
              <span className={`font-semibold ${sideClass(g.homeTeam) ?? (isFinal ? (isDraw ? 'text-zinc-200' : homeWon ? 'text-zinc-200' : 'text-zinc-500') : 'text-zinc-200')}`}>{teamLabel(g.homeTeam)}</span>
            </span>
            {showScore && (g.homeTeam.score !== undefined || (outcomeLabel && homeWon)) && (
              <span className="flex items-center gap-1.5">
                <span className={`text-xl font-black ${isFinal ? (isDraw ? 'text-white' : homeWon ? 'text-white' : 'text-zinc-500') : 'text-white'}`}>{g.homeTeam.score !== undefined ? g.homeTeam.score : outcomeLabel}</span>
              </span>
            )}
          </div>
          <div className="flex justify-between items-center">
            <span className="flex min-w-0 items-center gap-2">
              <TeamLogo league={g.league} team={{ ...g.awayTeam, name: g.awayTeam.label || g.awayTeam.name, abbrev: g.awayTeam.teamId }} size={22} />
              <span className={`font-semibold ${sideClass(g.awayTeam) ?? (isFinal ? (isDraw ? 'text-zinc-200' : awayWon ? 'text-zinc-200' : 'text-zinc-500') : 'text-zinc-200')}`}>{teamLabel(g.awayTeam)}</span>
            </span>
            {showScore && (g.awayTeam.score !== undefined || (outcomeLabel && awayWon)) && (
              <span className="flex items-center gap-1.5">
                <span className={`text-xl font-black ${isFinal ? (isDraw ? 'text-white' : awayWon ? 'text-white' : 'text-zinc-500') : 'text-white'}`}>{g.awayTeam.score !== undefined ? g.awayTeam.score : outcomeLabel}</span>
              </span>
            )}
          </div>
        </div>
      )}

      {/* Context row under the teams: quiet facts about the game, the slot ESPN's app uses
          for "Quarterfinal - Colosseum" or a weight class. Preseason is the first. The accent
          colour is reserved for absence (honest-data-ui), so this stays the label grey. */}
      {/* Radio and the Preseason label share one row: radio left (Micah, 10-08), label right.
          Either one alone sits on the left. */}
      {(g.isPreseason || radio) && (
        <div className="mt-2 flex items-center justify-between gap-2">
          {radio && <GameRadioButton src={radio.stream} team={radio.team} station={radio.display}
            league={g.league} away={g.awayTeam?.teamId} home={g.homeTeam?.teamId} live={g.status === 'LIVE'} blackout={blackout} />}
          {g.isPreseason && <div className="text-xs text-zinc-500">Preseason</div>}
        </div>
      )}
    </div>
  )
}
