import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { useEffect, useState } from 'react'
import SignIn from '../components/Account/SignIn'
import { authFetch, safeReturn, useAccount } from '../lib/session'

// Legendary Free and Pro, as docs/STRATEGY-monetization.md packages them for the 30-day pilot.
// Checkout is Stripe's hosted page (POST /api/billing/checkout); the browser never names an
// amount, the server's Stripe Price ids do. Spec: docs/specifications/PRO-CHECKOUT.md.
const ROWS: [string, string][] = [
  ['Live scores', 'Full props database'],
  ['News and shareable game stories', 'Historical prop performance'],
  ['Player profiles', 'Advanced matchup research'],
  ['Game predictions', 'Multi-provider line comparisons'],
  ['Public competitions', 'Advanced statistical filters'],
  ['Three to five free research cards a day', 'Unlimited prop research'],
]
type Plan = 'monthly' | 'annual'

function date(ts: number | null) {
  return ts ? new Date(ts * 1000).toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) : null
}

export default function Pro() {
  const router = useRouter()
  const returnTo = safeReturn(router.query.return_to)
  const account = useAccount()
  const [config, setConfig] = useState<{ open: boolean; test_mode: boolean } | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)    // chosen before signing in
  const [signInOnly, setSignInOnly] = useState(false)     // "Already have Pro?"
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetch('/api/billing/config').then((r) => r.json()).then(setConfig).catch(() => setConfig({ open: false, test_mode: false }))
  }, [])

  async function checkout(p: Plan, signedIn = account.signedIn) {
    setError(null)
    if (!signedIn) { setPlan(p); return }
    setBusy(p)
    try {
      const r = await authFetch('/api/billing/checkout', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ plan: p, return_to: returnTo }),
      })
      const d = await r.json().catch(() => ({}))
      if (!r.ok || typeof d.url !== 'string' || !d.url.startsWith('https://checkout.stripe.com/')) {
        throw new Error(typeof d.detail === 'string' ? d.detail : 'Checkout couldn’t start. Try again in a minute.')
      }
      window.location.assign(d.url)
    } catch (e) {
      setError((e as Error).message)
      setBusy(null)
      account.refresh()  // an account that turned out to be Pro already shows as Pro
    }
  }

  async function manage() {
    setError(null); setBusy('manage')
    try {
      const r = await authFetch('/api/billing/portal', { method: 'POST' })
      const d = await r.json().catch(() => ({}))
      if (!r.ok || typeof d.url !== 'string' || !d.url.startsWith('https://billing.stripe.com/')) {
        throw new Error(typeof d.detail === 'string' ? d.detail : 'Couldn’t open subscription settings.')
      }
      window.location.assign(d.url)
    } catch (e) { setError((e as Error).message); setBusy(null) }
  }

  const open = !!config?.open
  const renews = date(account.renewsAt)
  const button = 'inline-block rounded-xl px-4 py-3 text-sm font-extrabold disabled:opacity-50'
  const PLANS = [['monthly', '$9.99', '/month', 'Cancel anytime.'], ['annual', '$79.99', '/year', 'About $6.67 a month, billed once a year.']] as const
  return (
    <>
      <Head><title>Legendary Pro · Legendary Picks</title></Head>
      <section className="rounded-2xl border border-lp-line bg-lp-card p-6 sm:p-10">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-black uppercase tracking-wider text-lp-accent">Legendary Pro</span>
          {config?.test_mode && <span className="rounded bg-lp-live/15 px-2 py-0.5 text-[11px] font-black uppercase text-lp-live">Test mode: no real charges</span>}
        </div>
        <h1 className="mt-2 max-w-2xl text-4xl font-black leading-tight tracking-tight text-lp-text sm:text-5xl">
          See how often every player cleared every line.
        </h1>
        <p className="mt-3 max-w-2xl text-lp-muted">
          Every player and market on today&apos;s board, read against the last 5, 10 and 20 games, with the line each provider posted before the game.
        </p>

        {account.pro ? (
          <div className="mt-6 rounded-xl bg-lp-sunk px-4 py-4">
            <div className="text-lg font-black text-lp-text">You have Legendary Pro{account.plan ? ` (${account.plan})` : ''}.</div>
            <p className="mt-1 text-sm text-lp-muted">
              {renews ? (account.cancelAtPeriodEnd ? `Your access ends on ${renews}. It won’t renew.` : `It renews on ${renews}.`) : 'Your research is unlocked.'}
            </p>
            <div className="mt-3 flex flex-wrap gap-3">
              <Link href={returnTo === '/' ? '/#research' : returnTo} className={`${button} bg-lp-accent text-lp-on-accent hover:opacity-90`}>
                {returnTo === '/' ? 'Open today’s research' : 'Back to your research'}
              </Link>
              {account.canManage && open && (
                <button type="button" onClick={manage} disabled={busy === 'manage'} className={`${button} border border-lp-line text-lp-text hover:border-lp-accent`}>
                  {busy === 'manage' ? 'Opening…' : 'Manage subscription'}
                </button>
              )}
            </div>
          </div>
        ) : (
          <>
            <div className="mt-6 grid gap-3 sm:max-w-xl sm:grid-cols-2">
              {PLANS.map(([p, price, per, note]) => (
                <div key={p} className={`rounded-xl border p-4 ${plan === p ? 'border-lp-accent' : 'border-lp-line'}`}>
                  <div><span className="text-3xl font-black text-lp-text">{price}</span><span className="text-lp-muted">{per}</span></div>
                  <p className="mt-1 text-xs text-lp-muted">{note}</p>
                  <button type="button" disabled={!open || !!busy || account.loading} onClick={() => checkout(p)}
                    className={`${button} mt-3 w-full bg-lp-accent text-lp-on-accent hover:opacity-90`}>
                    {busy === p ? 'Opening checkout…' : `Get Pro ${p}`}
                  </button>
                </div>
              ))}
            </div>
            {!account.signedIn && !account.loading && !plan && (
              <button type="button" onClick={() => setSignInOnly(true)} className="mt-3 text-sm font-bold text-lp-accent">
                Already have Pro? Sign in
              </button>
            )}
            {config && !open && (
              <p className="mt-4 rounded-xl bg-lp-sunk px-4 py-3 text-sm text-lp-muted">
                Checkout isn&apos;t open yet. Today&apos;s free research cards are on the <Link href="/#research" className="font-bold text-lp-accent">homepage</Link>.
              </p>
            )}
            {open && (
              <p className="mt-4 max-w-xl text-xs text-lp-muted">
                Stripe handles the payment, and Legendary Picks never sees your card. Pro renews automatically until you cancel, which you can do anytime from this page.
                See the <Link href="/terms" className="font-bold text-lp-accent">terms</Link>, <Link href="/refunds" className="font-bold text-lp-accent">refund policy</Link> and <Link href="/privacy" className="font-bold text-lp-accent">privacy policy</Link>.
              </p>
            )}
          </>
        )}
        {error && <p role="alert" className="mt-3 text-sm text-lp-neg">{error}</p>}
      </section>

      {signInOnly && !plan && !account.signedIn && (
        <SignIn lead="Sign in with the email you used for Pro." onSignedIn={() => { setSignInOnly(false); account.refresh() }} />
      )}

      {plan && !account.signedIn && open && (
        <SignIn lead={`Sign in with your email, then we’ll take you to checkout for Pro ${plan}.`}
          onSignedIn={() => { const p = plan; setPlan(null); account.refresh(); checkout(p, true) }} />
      )}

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
