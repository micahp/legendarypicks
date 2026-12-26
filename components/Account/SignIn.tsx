import { useState } from 'react'
import { setSessionToken } from '../../lib/session'

// Email sign-in with a six-digit code: the same accounts as the app's CFP challenge
// (/api/compete/auth/start and /verify). No password is ever set or stored.
export default function SignIn({ onSignedIn, lead }: { onSignedIn: () => void; lead?: string }) {
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [challenge, setChallenge] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function post(path: string, body: object) {
    const r = await fetch(`/api/compete${path}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
    const d = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Something went wrong. Try again.')
    return d
  }

  async function send(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      const d = await post('/auth/start', { kind: 'email', value: email.trim() })
      setChallenge(d.challenge)
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      const d = await post('/auth/verify', { kind: 'email', value: email.trim(), challenge, code: code.trim() })
      setSessionToken(d.token)
      onSignedIn()
    } catch (err) { setError((err as Error).message) } finally { setBusy(false) }
  }

  const input = 'w-full rounded-xl border border-lp-line bg-lp-bg px-4 py-3 text-base text-lp-text placeholder:text-lp-muted focus:border-lp-accent focus:outline-none'
  const button = 'rounded-xl bg-lp-accent px-4 py-3 text-sm font-extrabold text-lp-on-accent hover:opacity-90 disabled:opacity-50'
  return (
    <div className="rounded-2xl border border-lp-line bg-lp-card p-5 sm:p-6" aria-label="Sign in">
      <div className="text-lg font-black text-lp-text">{challenge ? 'Enter your code' : 'Sign in to continue'}</div>
      <p className="mt-1 text-sm text-lp-muted">
        {challenge ? `We sent a six-digit code to ${email.trim()}. It expires in 10 minutes.`
          : lead || 'We’ll email you a six-digit code. Your Pro access follows this email on every device.'}
      </p>
      {!challenge ? (
        <form onSubmit={send} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input className={input} type="email" required autoComplete="email" placeholder="you@example.com"
            aria-label="Email address" value={email} onChange={(e) => setEmail(e.target.value)} />
          <button className={button} type="submit" disabled={busy || !email.trim()}>{busy ? 'Sending…' : 'Email me a code'}</button>
        </form>
      ) : (
        <form onSubmit={verify} className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input className={`${input} tracking-[0.3em]`} inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}"
            maxLength={6} required placeholder="123456" aria-label="Six-digit code" value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))} />
          <button className={button} type="submit" disabled={busy || code.length !== 6}>{busy ? 'Checking…' : 'Sign in'}</button>
        </form>
      )}
      {challenge && (
        <button type="button" onClick={() => { setChallenge(null); setCode(''); setError(null) }}
          className="mt-3 text-sm font-bold text-lp-accent">Use a different email</button>
      )}
      {error && <p role="alert" className="mt-3 text-sm text-lp-neg">{error}</p>}
    </div>
  )
}
