import Head from 'next/head'
import Link from 'next/link'
import { useRouter } from 'next/router'
import { useEffect, useState } from 'react'
import { authFetch, safeReturn, sessionToken } from '../../lib/session'

// Where Stripe sends a buyer back. The server reads the checkout from Stripe itself
// (GET /api/billing/confirm) before it counts the account as Pro; the redirect alone proves
// nothing. Then the reader goes straight back to the player and market they were researching
// (docs/STRATEGY-monetization.md).
type State = 'checking' | 'done' | 'pending' | 'signin' | 'error'

export default function Welcome() {
  const router = useRouter()
  const [state, setState] = useState<State>('checking')
  const returnTo = safeReturn(router.query.return_to)
  const sessionId = typeof router.query.session_id === 'string' ? router.query.session_id : ''

  useEffect(() => {
    if (!router.isReady) return
    if (!sessionToken()) { setState('signin'); return }
    let live = true
    let tries = 0
    const check = () => {
      authFetch(`/api/billing/confirm?session_id=${encodeURIComponent(sessionId)}`)
        .then(async (r) => {
          if (r.status === 401) return setState('signin')
          if (!r.ok) throw new Error(String(r.status))
          const d = await r.json()
          if (!live) return
          if (d.complete && d.pro) {
            setState('done')
            setTimeout(() => { if (live) router.replace(returnTo === '/' ? '/#research' : returnTo) }, 1500)
          } else if (++tries < 10) {
            setState('pending'); setTimeout(check, 2000)  // Stripe can take a moment to finish
          } else setState('pending')
        })
        .catch(() => { if (live) setState('error') })
    }
    check()
    return () => { live = false }
  }, [router.isReady]) // eslint-disable-line react-hooks/exhaustive-deps

  const copy: Record<State, [string, string]> = {
    checking: ['Confirming your payment…', 'This takes a few seconds.'],
    pending: ['Stripe is still finishing your payment.', 'Your research unlocks as soon as it does. You can refresh this page in a minute.'],
    done: ['You have Legendary Pro.', 'Taking you back to your research.'],
    signin: ['Sign in to see your Pro access.', 'Use the email you signed in with before checkout.'],
    error: ['We couldn’t confirm the payment from here.', 'If you were charged, your access will appear on the Pro page shortly.'],
  }
  const [title, text] = copy[state]
  return (
    <>
      <Head><title>Welcome to Legendary Pro · Legendary Picks</title></Head>
      <section className="rounded-2xl border border-lp-line bg-lp-card p-6 sm:p-10" aria-live="polite">
        <div className="text-xs font-black uppercase tracking-wider text-lp-accent">Legendary Pro</div>
        <h1 className="mt-2 text-3xl font-black tracking-tight text-lp-text sm:text-4xl">{title}</h1>
        <p className="mt-2 text-lp-muted">{text}</p>
        <div className="mt-5 flex flex-wrap gap-3">
          {state === 'done' && (
            <Link href={returnTo === '/' ? '/#research' : returnTo} className="rounded-xl bg-lp-accent px-4 py-3 text-sm font-extrabold text-lp-on-accent hover:opacity-90">Go now</Link>
          )}
          {(state === 'signin' || state === 'error' || state === 'pending') && (
            <Link href={`/pro?return_to=${encodeURIComponent(returnTo)}`} className="rounded-xl bg-lp-accent px-4 py-3 text-sm font-extrabold text-lp-on-accent hover:opacity-90">Go to the Pro page</Link>
          )}
        </div>
      </section>
    </>
  )
}
