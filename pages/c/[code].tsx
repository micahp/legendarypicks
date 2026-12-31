import Head from 'next/head'
import Link from 'next/link'
import { useState } from 'react'
import type { GetServerSideProps } from 'next'

// A shared collectible card (docs/specifications/EARNED-COLLECTIBLES.md). The app's Share button
// sends this link; a friend without the app opens the same card and the evidence behind it: the
// matchup, when the pick locked, when the goal went in, and how many fans called it. Same design
// as the app: holo foil frame with a moving shine, team colors, no team or league logos. Tap to flip.

type Card = {
  code: string; kind: string; league: string; gameId: string; subject: string; name: string
  team?: string; teamName?: string; color?: string; altColor?: string; jersey?: string; ribbon: string
  away?: string; home?: string; gameDate?: string; lockedAt?: number; eventAt?: number; eventLabel?: string
  statLine?: string; signature?: string; status?: string; voidReason?: string | null
  rarity?: { count: number; total: number; percent: number | null; text: string } | null
  photo?: { url: string; credit?: string; license?: string; source?: string; focal?: { x: number; y: number } } | null
  clip?: { url?: string; title?: string } | null
}

const LIME = '#C8FF2E'
const MONTHS = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC']
const cardDate = (d?: string) => {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(d || '')
  return m ? `${MONTHS[Number(m[2]) - 1]} ${Number(m[3])} ${m[1]}` : ''
}
const hex = (v: string | undefined, f: string) => (v && /^#[0-9a-f]{6}$/i.test(v) ? v : f)
// The time in Central, as the fans in the US league market read it; the label says so.
const clock = (ms?: number) => (Number.isFinite(ms) ? new Date(ms as number).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/Chicago' }) + ' CT' : '')

export const getServerSideProps: GetServerSideProps = async ({ params }) => {
  const code = String(params?.code || '')
  const target = process.env.API_PROXY_TARGET || 'http://localhost:8000'
  try {
    const res = await fetch(`${target}/api/collectibles/cards/${encodeURIComponent(code)}`, { headers: { Accept: 'application/json' } })
    if (res.status === 404) return { notFound: true }
    if (!res.ok) return { props: { card: null, error: `The card could not load (HTTP ${res.status}).` } }
    return { props: { card: await res.json(), error: null } }
  } catch {
    return { props: { card: null, error: 'The card could not load right now.' } }
  }
}

function Front({ card }: { card: Card }) {
  const main = hex(card.color, '#1e293b')
  const accent = hex(card.altColor, LIME)
  const names = card.name.trim().split(/\s+/)
  const first = card.subject === 'team' ? names.slice(0, -1).join(' ') : names.length > 1 ? names[0] : ''
  const last = card.subject === 'team' ? names[names.length - 1] : names.length > 1 ? names.slice(1).join(' ') : names[0]
  const big = card.subject === 'team' ? card.team : card.jersey
  const photo = card.photo?.url
  return (
    <div className="face front">
      <div className="inner" style={{ background: `radial-gradient(circle at 50% 38%, ${main}ee, ${main} 55%, #04060b 100%)` }}>
        <div className="streak" style={{ background: `linear-gradient(135deg, ${accent}, transparent 60%)` }} />
        <div className="streak low" style={{ background: `linear-gradient(45deg, ${accent}aa, transparent 55%)` }} />
        {photo
          ? <img className="photo" src={photo} alt="" style={{ objectPosition: `${card.photo?.focal?.x ?? 50}% ${card.photo?.focal?.y ?? 30}%` }} />
          : <div className="bignum">{big}</div>}
        <div className="fade" style={{ background: `linear-gradient(180deg, transparent 45%, ${main}22 55%, #05070cdd 82%, #05070c 100%)` }} />
        <div className="lp">LP</div>
        {card.subject !== 'team' && card.jersey && <div className="num">{card.jersey}</div>}
        <div className="bottom">
          {first && <div className="first">{first.toUpperCase()}</div>}
          <div className="last">{last.toUpperCase()}</div>
          <div className="ribbon" style={{ background: card.kind === 'game_night' ? '#dfe6f2' : accent }}>{card.ribbon.toUpperCase()}</div>
          <div className="foot">{[card.away, card.home].filter(Boolean).join(' vs ')} · {cardDate(card.gameDate)}</div>
        </div>
      </div>
      <div className="shine" />
    </div>
  )
}

function Back({ card }: { card: Card }) {
  const rows = [
    card.lockedAt ? { t: clock(card.lockedAt), l: 'Pick locked' } : null,
    card.eventAt ? { t: clock(card.eventAt), l: card.eventLabel || 'Final' } : null,
  ].filter(Boolean) as { t: string; l: string }[]
  return (
    <div className="face back">
      <div className="inner backinner" style={{ background: `linear-gradient(135deg, ${hex(card.color, '#1e293b')}99, #0b1222 50%, ${hex(card.color, '#1e293b')}66)` }}>
        <div className="lp static">LP</div>
        <div className="btitle">{card.ribbon.toUpperCase()}</div>
        <div className="bname">{card.name}</div>
        <div className="teams">
          <span><i style={{ background: card.away === card.team ? hex(card.color, '#64748b') : '#64748b' }} />{card.away}</span>
          <small>vs</small>
          <span><i style={{ background: card.home === card.team ? hex(card.color, '#64748b') : '#64748b' }} />{card.home}</span>
        </div>
        <div className="bdate">{cardDate(card.gameDate)}</div>
        <hr />
        <div className="tl">
          {rows.map((r, i) => (
            <div key={r.l} className="tlrow"><b className={i < rows.length - 1 ? 'dot line' : 'dot'} /><span className="tt">{r.t}</span><span>{r.l}</span></div>
          ))}
          {card.statLine && <div className="stat">{card.statLine}</div>}
        </div>
        <hr />
        {card.rarity ? (
          <div className="rare">{card.rarity.percent != null && <div className="pct">{card.rarity.percent}%</div>}<div>{card.rarity.text}</div></div>
        ) : <div className="rare">Earned on Legendary Picks</div>}
        <hr />
        <div className="sig">@{String(card.signature || 'LP fan').replace(/\s+/g, '').toLowerCase()}</div>
        {card.photo?.credit && <div className="credit">Photo: {card.photo.credit}</div>}
      </div>
      <div className="shine slow" />
    </div>
  )
}

export default function SharedCard({ card, error }: { card: Card | null; error: string | null }) {
  const [flipped, setFlipped] = useState(false)
  const title = card ? (card.subject === 'team' ? `Called it: ${card.teamName || card.team} win` : `Called it: ${card.name}, ${card.ribbon}`) : 'Legendary Picks card'
  const description = card ? `${[card.away, card.home].filter(Boolean).join(' vs ')} · ${cardDate(card.gameDate)}${card.rarity ? ' · ' + card.rarity.text : ''}` : ''
  return (
    <main className="page">
      <Head>
        <title>{title} | Legendary Picks</title>
        <meta property="og:title" content={title} />
        <meta property="og:description" content={description} />
        {card?.photo?.url && <meta property="og:image" content={`https://legendarypicks.xyz${card.photo.url}`} />}
      </Head>
      {!card && <p className="err">{error}</p>}
      {card && (
        <>
          <h1>{card.kind === 'game_night' ? 'GAME NIGHT' : 'CALLED IT!'}</h1>
          {card.status === 'void' && <p className="err">{card.voidReason === 'result_corrected'
            ? 'This card was voided: the game\'s final result was corrected and the pick no longer won.'
            : card.voidReason === 'pack_revoked'
              ? 'This card was voided: a corrected result means its pack was no longer earned.'
              : 'This card was voided: the goal it was earned on was taken off the board.'}</p>}
          <button className={`card ${flipped ? 'flipped' : ''}`} onClick={() => setFlipped(f => !f)} aria-label={flipped ? 'Show the front' : 'Flip the card'}>
            <Front card={card} />
            <Back card={card} />
          </button>
          <p className="hint">{flipped ? 'Tap to flip back' : 'Tap to flip'}</p>
          <div className="actions">
            {card.clip?.url && <a className="primary" href={card.clip.url} target="_blank" rel="noreferrer">▶ Watch goal</a>}
            <Link className="ghost" href={`/game/${card.league}/${card.gameId}`}>See the game</Link>
          </div>
          <p className="how">Cards are earned, not bought: call a winner, or the next goal scorer in a live NHL game, on Legendary Picks.</p>
        </>
      )}
      <style jsx>{`
        .page { min-height: 100vh; display: flex; flex-direction: column; align-items: center; gap: 18px; padding: 28px 18px 60px;
          background: radial-gradient(circle at 50% 35%, #1c2c4a, #0a1020 60%, #040509); color: #fff; }
        h1 { margin: 0; font-size: 46px; font-weight: 900; font-style: italic; letter-spacing: -1.5px; }
        .err { color: #fca5a5; }
        .hint { margin: 0; opacity: .85; }
        .how { max-width: 380px; text-align: center; opacity: .7; font-size: 14px; }
        .actions { display: flex; gap: 12px; width: min(380px, 100%); }
        .actions :global(a) { flex: 1; text-align: center; border-radius: 14px; padding: 16px; font-weight: 900; font-size: 18px; text-decoration: none; }
        .actions :global(.primary) { background: ${LIME}; color: #07080b; }
        .actions :global(.ghost) { border: 1.5px solid rgba(255,255,255,.3); color: #fff; }
        .card { position: relative; width: min(360px, 82vw); aspect-ratio: 1 / 1.4; border: 0; padding: 0; background: none; cursor: pointer;
          perspective: 1200px; animation: pop .7s cubic-bezier(.2,1.4,.4,1) both, bob 3.6s ease-in-out .7s infinite; }
        .card :global(.face) { position: absolute; inset: 0; border-radius: 6%; padding: 4.5%; backface-visibility: hidden;
          transition: transform .8s cubic-bezier(.3,1.3,.4,1); box-shadow: 0 18px 40px rgba(0,0,0,.6);
          background: linear-gradient(135deg, #f4f6fb, #9ad7ff 14%, #e7c6ff 28%, #fff 42%, #ffd7a1 56%, #a5fff0 70%, #c9d1e3 84%, #f7e8ff); }
        .card :global(.back) { transform: rotateY(180deg); }
        .card.flipped :global(.front) { transform: rotateY(180deg); }
        .card.flipped :global(.back) { transform: rotateY(360deg); }
        .card :global(.inner) { position: relative; width: 100%; height: 100%; border-radius: 4.5%; overflow: hidden; }
        .card :global(.streak) { position: absolute; right: 0; top: 0; width: 40%; height: 35%; clip-path: polygon(0 0, 100% 0, 100% 100%); opacity: .85; }
        .card :global(.streak.low) { left: 0; right: auto; top: 44%; width: 22%; height: 36%; clip-path: polygon(0 20%, 100% 0, 35% 100%); }
        .card :global(.photo) { position: absolute; left: 0; right: 0; top: 6%; bottom: 20%; width: 100%; height: 74%; object-fit: cover; }
        .card :global(.bignum) { position: absolute; inset: 8% 0 auto 0; text-align: center; font-size: 190px; line-height: 1; font-weight: 900; font-style: italic;
          color: rgba(255,255,255,.1); -webkit-text-stroke: 3px rgba(220,240,255,.75); }
        .card :global(.fade) { position: absolute; inset: 0; }
        .card :global(.lp) { position: absolute; top: 4%; left: 6%; color: ${LIME}; font-weight: 900; font-style: italic; font-size: 40px; letter-spacing: -3px; }
        .card :global(.lp.static) { position: static; }
        .card :global(.num) { position: absolute; top: 2%; right: 6%; font-weight: 900; font-style: italic; font-size: 46px; text-shadow: 0 2px 8px rgba(0,0,0,.6); }
        .card :global(.bottom) { position: absolute; left: 6%; right: 6%; bottom: 3.5%; text-align: left; }
        .card :global(.first) { font-size: 30px; font-weight: 900; font-style: italic; text-shadow: 0 2px 8px rgba(0,0,0,.7); }
        .card :global(.last) { font-size: 52px; line-height: .95; font-weight: 900; font-style: italic; letter-spacing: -2px; text-shadow: 0 3px 10px rgba(0,0,0,.75); overflow-wrap: anywhere; }
        .card :global(.ribbon) { margin: 6px -2% 6px; padding: 6px 10px; color: #07080b; font-weight: 900; font-style: italic; font-size: 20px; text-align: center;
          clip-path: polygon(3% 0, 100% 0, 97% 100%, 0 100%); }
        .card :global(.foot) { text-align: center; font-weight: 700; letter-spacing: 1.2px; font-size: 13px; opacity: .9; }
        .card :global(.backinner) { display: flex; flex-direction: column; align-items: center; justify-content: space-between; padding: 6% 8%; text-align: center; }
        .card :global(.btitle) { font-size: 34px; font-weight: 900; font-style: italic; letter-spacing: -1px; }
        .card :global(.bname) { font-size: 22px; font-weight: 700; }
        .card :global(.teams) { display: flex; gap: 14px; align-items: center; font-size: 24px; font-weight: 900; font-style: italic; }
        .card :global(.teams i) { display: inline-block; width: 12px; height: 12px; border-radius: 50%; margin-right: 6px; border: 1.5px solid rgba(255,255,255,.7); }
        .card :global(.teams small) { font-size: 13px; opacity: .6; font-style: normal; }
        .card :global(.bdate) { letter-spacing: 3px; font-weight: 700; opacity: .8; font-size: 14px; }
        .card :global(hr) { width: 100%; border: 0; border-top: 1px solid rgba(255,255,255,.28); margin: 0; }
        .card :global(.tl) { width: 100%; display: flex; flex-direction: column; gap: 10px; }
        .card :global(.tlrow) { display: flex; gap: 12px; align-items: center; font-weight: 600; font-size: 17px; }
        .card :global(.tt) { width: 96px; text-align: left; font-variant-numeric: tabular-nums; }
        .card :global(.dot) { width: 11px; height: 11px; border-radius: 50%; background: ${LIME}; position: relative; }
        .card :global(.dot.line)::after { content: ''; position: absolute; left: 4.5px; top: 11px; width: 2px; height: 20px; background: ${LIME}; }
        .card :global(.stat) { font-weight: 600; }
        .card :global(.rare) { font-weight: 600; }
        .card :global(.pct) { color: ${LIME}; font-size: 64px; font-weight: 900; font-style: italic; line-height: 1; }
        .card :global(.sig) { font-size: 34px; font-style: italic; font-weight: 300; font-family: 'Brush Script MT', 'Segoe Script', cursive; opacity: .9; }
        .card :global(.credit) { font-size: 9px; opacity: .45; }
        .card :global(.shine) { position: absolute; inset: 0; border-radius: 6%; pointer-events: none; overflow: hidden;
          background: linear-gradient(105deg, transparent 35%, rgba(255,255,255,.5) 50%, transparent 65%); background-size: 250% 100%;
          animation: shine 3.4s ease-in-out infinite; mix-blend-mode: overlay; }
        .card :global(.shine.slow) { animation-duration: 4.6s; }
        @keyframes shine { 0% { background-position: 150% 0 } 70%, 100% { background-position: -50% 0 } }
        @keyframes pop { from { transform: scale(.55) rotate(-14deg); opacity: 0 } to { transform: none; opacity: 1 } }
        @keyframes bob { 0%, 100% { translate: 0 0 } 50% { translate: 0 -6px } }
        @media (prefers-reduced-motion: reduce) { .card, .card :global(.shine) { animation: none } }
      `}</style>
    </main>
  )
}
