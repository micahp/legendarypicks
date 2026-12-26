import Head from 'next/head'
import Link from 'next/link'

// Legendary Free and Pro, as docs/STRATEGY-monetization.md packages them for the 30-day pilot.
// Checkout is not built: there is no payment account connected yet, so this page sells
// nothing and says so.
const ROWS: [string, string][] = [
  ['Live scores', 'Full props database'],
  ['News and shareable game stories', 'Historical prop performance'],
  ['Player profiles', 'Advanced matchup research'],
  ['Game predictions', 'Multi-provider line comparisons'],
  ['Public competitions', 'Advanced statistical filters'],
  ['Three to five free research cards a day', 'Unlimited prop research'],
]

export default function Pro() {
  return (
    <>
      <Head><title>Legendary Pro · Legendary Picks</title></Head>
      <section className="rounded-2xl border border-lp-line bg-lp-card p-6 sm:p-10">
        <div className="text-xs font-black uppercase tracking-wider text-lp-accent">Legendary Pro</div>
        <h1 className="mt-2 max-w-2xl text-4xl font-black leading-tight tracking-tight text-lp-text sm:text-5xl">
          See how often every player cleared every line.
        </h1>
        <p className="mt-3 max-w-2xl text-lp-muted">
          Every player and market on today&apos;s board, read against the last 5, 10 and 20 games, with the line each provider posted before the game.
        </p>
        <div className="mt-6 flex flex-wrap items-end gap-6">
          <div><span className="text-4xl font-black text-lp-text">$9.99</span><span className="text-lp-muted">/month</span></div>
          <div><span className="text-2xl font-black text-lp-text">$79.99</span><span className="text-lp-muted">/year</span></div>
        </div>
        <p className="mt-4 rounded-xl bg-lp-sunk px-4 py-3 text-sm text-lp-muted">
          Checkout isn&apos;t open yet. Today&apos;s free research cards are on the <Link href="/#research" className="font-bold text-lp-accent">homepage</Link>.
        </p>
      </section>
      <section className="overflow-x-auto rounded-2xl border border-lp-line bg-lp-card">
        <table className="w-full min-w-[480px] text-sm">
          <thead>
            <tr className="border-b border-lp-line text-left">
              <th className="px-5 py-3 text-lg font-black text-lp-text">Legendary Free</th>
              <th className="px-5 py-3 text-lg font-black text-lp-accent">Legendary Pro</th>
            </tr>
          </thead>
          <tbody>
            {ROWS.map(([free, pro]) => (
              <tr key={pro} className="border-b border-lp-line last:border-0">
                <td className="px-5 py-3 text-lp-text">{free}</td>
                <td className="px-5 py-3 font-semibold text-lp-text">{pro}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  )
}
