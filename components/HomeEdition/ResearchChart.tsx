import Link from 'next/link'
import type { Bar, Window } from './types'
import { LEAGUE_LABEL, num, stampCT, windowResult } from './format'
import TeamChip from './TeamChip'

// Last-five bars against the one threshold every result is read by, newest on the left as
// in the mockup. Green cleared the line, the muted bar stayed under it.
export function LineBars({ bars, line, height = 170 }: { bars: Bar[]; line: number; height?: number }) {
  const shown = bars.slice(0, 5)
  if (!shown.length) return null
  const top = Math.max(line * 1.3, ...shown.map((b) => b.value)) || 1
  const W = 340, H = height, padL = 4, padR = 34, padT = 22, padB = 24
  const plotW = W - padL - padR, plotH = H - padT - padB
  const slot = plotW / shown.length
  const bw = Math.min(46, slot * 0.66)
  const y = (v: number) => padT + plotH - (Math.max(0, v) / top) * plotH
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
      aria-label={`Last ${shown.length} games against a line of ${num(line)}`}>
      <line x1={padL} x2={W - padR} y1={padT + plotH} y2={padT + plotH} className="stroke-lp-line" strokeWidth="1" />
      {shown.map((b, i) => {
        const x = padL + slot * i + (slot - bw) / 2
        return (
          <g key={`${b.date}-${i}`}>
            <rect x={x} y={y(b.value)} width={bw} height={Math.max(1, padT + plotH - y(b.value))} rx="2"
              className={b.cleared ? 'fill-lp-pos' : 'fill-lp-muted/50'} />
            <text x={x + bw / 2} y={y(b.value) - 5} textAnchor="middle" className="fill-lp-text text-[12px] font-extrabold">{num(b.value)}</text>
            <text x={x + bw / 2} y={H - 6} textAnchor="middle" className="fill-lp-muted text-[11px] font-semibold">{b.opponent}</text>
          </g>
        )
      })}
      <line x1={padL} x2={W - padR + 2} y1={y(line)} y2={y(line)} className="stroke-lp-pos" strokeWidth="1.5" strokeDasharray="5 4" />
      <text x={W - padR + 5} y={y(line) + 4} className="fill-lp-pos text-[11px] font-bold">{num(line)}</text>
    </svg>
  )
}

export function Windows({ windows, league, size = 'lg' }: { windows: Window[]; league: string; size?: 'lg' | 'sm' }) {
  if (!windows.length) return null
  return (
    <div className={`grid divide-x divide-lp-line ${windows.length === 3 ? 'grid-cols-3' : 'grid-cols-2'}`}>
      {windows.map((w) => {
        const { percent, graded, pushes } = windowResult(w, league)
        return <div key={w.games} className="px-2 text-center">
          <div className={`text-lp-muted ${size === 'lg' ? 'text-sm' : 'text-[11px]'}`}>Last {w.games}</div>
          <div className={`font-black tabular-nums text-lp-text ${size === 'lg' ? 'text-3xl' : 'text-lg'}`}>{percent}</div>
          <div className="text-[11px] tabular-nums text-lp-muted">{w.cleared}/{graded}{pushes > 0 && ` · ${pushes} ${pushes === 1 ? "push" : "pushes"}`}</div>
        </div>
      })}
    </div>
  )
}

export interface ChartCardProps {
  league: string; player_id: number; player: string; team: string; market: string; market_label: string
  line: number; provider: string; captured_at: string | null; windows: Window[]; chart: Bar[]; history: string
  kicker?: string
  // The game has started: the line was the pregame one and is no longer on offer.
  frozen?: boolean
}

// The FREE RESEARCH card beside the lead: the whole research view a subscriber gets, unlocked.
export default function ResearchChartCard(p: ChartCardProps) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-lp-line bg-lp-card p-5">
      <div className="flex items-center justify-between">
        <span className="text-xs font-black uppercase tracking-wider text-lp-brand">{p.kicker || 'Free research'}</span>
        <span className="text-[11px] font-semibold text-lp-muted">{LEAGUE_LABEL[p.league] || p.league}</span>
      </div>
      <div className="mt-2 flex items-center gap-2">
        <TeamChip league={p.league} team={p.team} size={22} />
        <h3 className="truncate text-2xl font-black tracking-tight text-lp-text">{p.player}</h3>
      </div>
      <div className="mt-1 flex items-end justify-between gap-3">
        <div className="text-sm text-lp-muted">{p.market_label} · {p.provider}</div>
        <div className="text-3xl font-black tabular-nums text-lp-text">{num(p.line)}</div>
      </div>
      <div className="mt-3"><LineBars bars={p.chart} line={p.line} /></div>
      <div className="mt-2 border-t border-lp-line pt-3"><Windows windows={p.windows} league={p.league} /></div>
      <p className="mt-2 text-[11px] leading-snug text-lp-muted">
        Every past game read against {p.frozen ? 'the pregame line of' : <>today&apos;s</>} {num(p.line)}. Line captured {stampCT(p.captured_at)}.
      </p>
      <Link href={p.history}
        className="mt-auto flex items-center justify-center gap-2 rounded-xl bg-lp-accent px-4 py-3 text-sm font-extrabold text-lp-on-accent hover:opacity-90 [margin-top:1rem]">
        Explore prop history <span aria-hidden>→</span>
      </Link>
    </article>
  )
}
