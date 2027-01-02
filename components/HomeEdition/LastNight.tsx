import { useState } from 'react'
import Link from 'next/link'
import TeamLogo from '../TeamLogo'
import Rewards, { type Wallet } from './Rewards'
import { authFetch } from '../../lib/session'
import MiniCard from '../Collectibles/MiniCard'
import { getDeviceId } from '../../lib/deviceId'
import { gameKey, headline, morning } from '../../mobile/homeMorning.cjs'
import type { EarnedCard, PickRow } from './forYouFeed'
import type { SlateGame } from './types'

type Model = ReturnType<typeof morning>
export default function LastNight({ model, packs, wallet, setWallet, refresh }: {
  model: Model; packs: string[]; wallet?: Wallet; setWallet?: (next: Wallet) => void; refresh?: () => void
}) {
  const [expandedPhase, expand] = useState<string | null>(null)
  const expanded = expandedPhase === model.phase
  const [opened, setOpened] = useState<string[]>([])
  const [cards, setCards] = useState<EarnedCard[]>([])
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const { phase, finals, record, graded } = model
  const [redeemed, setRedeemed] = useState<string>()
  const pack = redeemed || packs.find(code => !opened.includes(code))
  const limit = phase === 'morning' ? 2 : phase === 'transition' ? 1 : 0
  async function openPack() {
    if (!pack || busy) return
    setBusy(true)
    setFailed(false)
    try {
      const r = await authFetch('/api/collectibles/packs/' + encodeURIComponent(pack) + '/open',
        { method: 'POST', headers: { 'X-Device-Id': getDeviceId() } })
      if (!r.ok) throw new Error(String(r.status))
      const result = await r.json()
      if (!result.cards?.length) throw new Error('No cards returned')
      setCards(result.cards)
      setRedeemed(undefined)
      refresh?.()
      setOpened(prev => [...prev, pack])
    } catch { setFailed(true) } finally { setBusy(false) }
  }
  if (!wallet && !finals.length && !pack && !cards.length) return null
  return <section className="my-6 space-y-3" aria-label="Last night">
    {!!finals.length && <div className="flex items-center justify-between">
      <h2 className="text-xs font-black uppercase tracking-widest text-lp-brand">Last night</h2>
      {finals.length > limit && <button className="text-sm font-bold text-lp-accent" aria-expanded={expanded}
        onClick={() => expand(expanded ? null : phase)}>{expanded ? 'Show less ↑' : limit ? 'All results (' + finals.length + ') ↓' : 'Recaps & results ↓'}</button>}
    </div>}
    <div className="flex flex-wrap items-center justify-between gap-5 empty:hidden">
    <div className={'grid w-full gap-4 empty:hidden md:min-w-0 ' + (expanded ? 'md:grid-cols-2' : 'md:flex-1 ' + (limit === 2 ? 'lg:grid-cols-2' : ''))}>
      {(finals as SlateGame[]).slice(0, expanded ? finals.length : limit).map((g, i) => {
        const featured = phase === 'morning' && i === 0
        const clip = g.highlight
        return <div key={gameKey(g)} className={featured ? 'rounded-xl bg-lp-card p-4' : 'self-center'}>
          <Link href={g.link} className="flex items-center gap-4 hover:text-lp-accent">
            <div className="flex shrink-0 flex-col gap-1">{[g.away,g.home].map(t =>
              <TeamLogo key={t.abbrev} league={g.league} team={t.abbrev} size={featured ? 38 : 25} />)}</div>
            <div className="flex-1">
              <div className="text-xs font-bold text-lp-muted">{g.league.toUpperCase()} · Final</div>
              <h3 className={'font-black tracking-tight ' + (featured ? 'text-2xl' : 'text-lg')}>{headline(g)}</h3>
            </div>
            <span className="text-lp-accent">›</span>
          </Link>
          {clip && Date.parse(clip.expires) > Date.now() && <a href={clip.url} target="_blank" rel="noreferrer"
            className="mt-2 block text-sm font-bold text-lp-accent">{clip.title} · ESPN ↗</a>}
        </div>
      })}
    </div>
    {record && phase !== 'day' && <div>
      <div className="text-xs font-black uppercase tracking-widest text-lp-brand">Your picks</div>
      <h3 className="text-lg font-black">You went {record} last night</h3>
      {phase === 'morning' && (graded as PickRow[]).slice(0,2).map(p => <div key={p.matchKey} className="text-sm text-lp-muted">
        {p.result === 'win' ? '✓ Won' : '× Lost'} · {p.side === 'A' ? p.teamA : p.side === 'B' ? p.teamB : 'Draw'}</div>)}
      <a href="/predict" className="text-sm font-bold text-lp-accent">View all picks →</a>
    </div>}
    {pack && !cards.length && <button disabled={busy} onClick={openPack} className="flex items-center gap-3 font-bold text-lp-accent">
      <span className="inline-block rotate-6 rounded-sm border-y-4 border-double border-emerald-300 bg-gradient-to-br from-emerald-400 via-emerald-950 to-green-600 px-3 py-4 font-black italic text-white">LP</span>
      {busy ? 'Opening…' : redeemed ? 'Open standard pack →' : 'Open pack →'}</button>}
    </div>
    {wallet && <Rewards wallet={wallet} onRedeemed={(next, code) => {
      setWallet?.(next)
      setRedeemed(code)
      setCards([])
      refresh?.()
    }} />}
    {failed && <p role="alert">Could not load your pack. Try again.</p>}
    {!!cards.length && <div className="flex flex-wrap items-center gap-4">
      {cards.map(card => <Link className="w-32" key={card.code} href={'/c/' + encodeURIComponent(card.code)}><MiniCard card={card} />{card.name}</Link>)}
      <button className="font-bold text-lp-accent" onClick={() => setCards([])}>Done</button>
    </div>}
  </section>
}
