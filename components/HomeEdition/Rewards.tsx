import { useState } from 'react'
import { authFetch } from '../../lib/session'
import { getDeviceId } from '../../lib/deviceId'

export type Wallet = {
  balance: number; price: number; sequence: number; free: boolean
  earned: number; bonus: number; spent: number
  achievements: { name: string; detail: string; earned: boolean; progress: number; target: number; reward?: string }[]
}

export default function Rewards({ wallet, onRedeemed }: {
  wallet: Wallet; onRedeemed: (next: Wallet, code: string) => void
}) {
  const [show, toggle] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { balance, price, sequence, free, achievements, earned, bonus, spent } = wallet
  const cost = free ? 0 : price
  async function redeem() {
    if (busy || balance < cost) return
    setBusy(true)
    setError('')
    try {
      const res = await authFetch('/api/collectibles/standard', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Device-Id': getDeviceId() },
        body: JSON.stringify({ sequence, cost }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Could not get the pack.')
      onRedeemed(data.rewards, data.pack.code)
      toggle(false)
    } catch (e) { setError(e instanceof Error ? e.message : 'Try again.') }
    finally { setBusy(false) }
  }
  return <section aria-label="Rewards" className="rounded-xl bg-lp-card p-4">
    <button className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 text-left" aria-expanded={show} onClick={() => toggle(!show)}>
      <span className="text-lg font-black">{balance} <span className="text-lp-brand">$LGNDRY</span></span>
      <span className="text-sm text-lp-muted">{achievements.filter(a => a.earned).length}/{achievements.length} achievements</span>
      <span className="ml-auto text-sm font-bold text-lp-accent">{show ? 'Close ↑' : free ? 'Free pack ↓' : 'Rewards ↓'}</span>
    </button>
    {show && <div className="mt-4 grid gap-6 md:grid-cols-2">
      <div className="space-y-3">
        <div className="text-sm text-lp-muted">This browser · {earned} from picks + {bonus} bonus − {spent} spent. Each point earns 10 $LGNDRY. Your record stays intact.</div>
        <h3 className="font-black">Standard pack</h3>
        <p className="text-sm text-lp-muted">Three team cards from wins in the past seven days.</p>
        <button className="rounded-lg bg-lp-accent px-4 py-3 text-sm font-bold text-lp-on-accent disabled:opacity-60" disabled={busy || balance < cost} onClick={redeem}>
          {busy ? 'Getting pack…' : free ? 'Claim free pack' : balance < price ? (price - balance) + ' more for a ' + price + ' $LGNDRY pack' : 'Redeem for ' + price + ' $LGNDRY'}
        </button>
        {error && <p role="alert">{error}</p>}
      </div>
      <div className="space-y-3">
        <h3 className="font-black">Achievements</h3>
        {achievements.map(a => <div key={a.name} className="flex items-center justify-between gap-3 text-sm">
          <div><strong>{a.name}</strong><div className="text-lp-muted">{a.detail}{a.reward && ' · ' + a.reward}</div></div>
          <div className={'shrink-0 font-bold ' + (a.earned ? 'text-lp-brand' : 'text-lp-muted')}>{a.earned ? '✓ Earned' : a.progress + '/' + a.target}</div>
        </div>)}
      </div>
    </div>}
  </section>
}
