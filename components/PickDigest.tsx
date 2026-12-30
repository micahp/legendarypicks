import { useEffect, useState } from 'react'

type Fact = { title: string; text: string; url?: string; source?: string; refs?: number[] }
export type Digest = {
  ai: boolean
  asOf: string
  headline: string
  sections: Fact[]
  evidence: Fact[]
  preview?: string | null
}

function Source({ fact }: { fact?: Fact }) {
  if (!fact?.source || !fact.url?.startsWith('https://')) return null
  return <a href={fact.url} target="_blank" rel="noopener noreferrer"
    className="mr-3 text-xs text-emerald-300 hover:underline">{fact.source} ↗</a>
}

export default function PickDigest({ digest, start }: { digest: Digest; start: number }) {
  const [expired, setExpired] = useState(false)
  useEffect(() => {
    setExpired(start <= Date.now())
    const timer = setTimeout(() => setExpired(true), Math.max(0, start - Date.now()))
    return () => clearTimeout(timer)
  }, [start])
  if (expired || !digest.sections?.length) return null
  return <details className="group mt-4 rounded-xl bg-zinc-800/50 px-4 py-3">
    <summary className="cursor-pointer list-none">
      <span className="float-right text-xs text-zinc-400 group-open:hidden">Read ›</span>
      <span className="text-xs font-semibold text-emerald-300">✦ {digest.ai ? 'AI digest' : 'Matchup digest'}</span>
      <span className="mt-1 block font-semibold text-zinc-50">{digest.headline}</span>
    </summary>
    {digest.sections.map((part, i) => <div key={i} className="mt-4">
      <h3 className="font-semibold text-zinc-100">{part.title}</h3>
      <p className="mt-1 text-sm leading-6 text-zinc-300">{part.text}</p>
      <Source fact={part} />
      {part.refs?.map(n => <Source key={n} fact={digest.evidence[n]} />)}
    </div>)}
    <p className="mt-3 text-xs text-zinc-400">{digest.ai ? 'Generated' : 'Scoreboard updated'} {new Date(digest.asOf).toLocaleString()} · LP scoreboard{digest.ai ? ' · AI can make mistakes' : ''}</p>
    {digest.preview && <details className="mt-4">
      <summary className="cursor-pointer text-sm font-semibold text-emerald-300">Compare with LP preview</summary>
      <p className="mt-2 text-sm leading-6 text-zinc-300">{digest.preview}</p>
    </details>}
  </details>
}
