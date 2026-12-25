import Head from 'next/head'
import Link from 'next/link'
import { SectionTitle, YourPicks } from '../components/HomeEdition/Sections'

// Compete gathers the places to play that already exist. Nothing here is new competition logic.
const PLACES = [
  { href: '/predict', title: 'Predict', text: 'Pick winners in NFL, NBA, NHL and college football. Your record is kept on this device.' },
  { href: '/brackets', title: 'Bracket Challenge', text: 'The College Football Playoff bracket, with groups and a leaderboard.' },
  { href: '/leagues/ufc?tab=predict', title: 'UFC picks', text: 'Pick the next card, then see how the crowd split.' },
  { href: '/leagues/ufc?tab=lineup', title: 'UFC lineup', text: 'Turn your picks into a DraftKings-style lineup.' },
]

export default function Compete() {
  return (
    <>
      <Head><title>Compete · Legendary Picks</title></Head>
      <h1 className="text-4xl font-black tracking-tight text-lp-text">Compete</h1>
      <div className="grid gap-4 sm:grid-cols-2">
        {PLACES.map((p) => (
          <Link key={p.href} href={p.href} className="rounded-2xl border border-lp-line bg-lp-card p-5 hover:border-lp-accent/60">
            <h2 className="text-xl font-black text-lp-text">{p.title}</h2>
            <p className="mt-1 text-sm text-lp-muted">{p.text}</p>
          </Link>
        ))}
      </div>
      <YourPicks />
      <section>
        <SectionTitle>Weekly competitions</SectionTitle>
        <p className="text-sm text-lp-muted">Public weekly competitions come after the Pro pilot, as the roadmap sets out.</p>
      </section>
    </>
  )
}
