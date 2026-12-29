import { useEffect, useRef, useState } from 'react'
import { authFetch } from '../../lib/session'

type Row = {
  build_id: string; position: number; image_url?: string; player_name?: string; image_type: string
  built_at: string; surface: string; card_type: string; league: string; game_id?: string; headline?: string
  matchup?: string; body?: string; fallback_level: number; image_provider?: string; source_url?: string
  failure_reason?: string; card_json: string; image_query?: string
  slots: Record<string, { image_url?: string; failure_reason?: string }>
}
type Daily = { day: string; cards: number; pictures: number; coverage: number | null; browser: number | null }
type History = { rows: Row[]; daily: Daily[]; health: { failed: number; bad: number } }

const fields = [
  ['built_at_from', 'Built from'], ['built_at_to', 'Built through'],
  ['game_start_at_from', 'Game from'], ['game_start_at_to', 'Game through'],
  ['league', 'League'], ['game_id', 'Game ID'], ['player', 'Player name or ID'],
  ['card_type', 'Card type'], ['image_provider', 'Provider'], ['build_id', 'Build ID'],
]

function safe(url?: string) {
  return /^(https?:\/\/|\/api\/editorial\/)/i.test(url || '') ? url : undefined
}

export default function ImageAudit() {
  const [result, setResult] = useState<History>()
  const [error, setError] = useState('')
  const [filters, setFilters] = useState('')
  const [page, setPage] = useState(0)
  const request = useRef(0)

  async function load(query: string, offset = 0, format = '') {
    const id = ++request.current
    setError('')
    if (!format) {
      setResult(undefined)
      setFilters(query)
      setPage(offset)
    }
    try {
      const response = await authFetch('/api/admin/image-audit?' + query + '&page=' + offset + '&format=' + format)
      if (id !== request.current) return
      if (response.status === 403) {
        setResult(undefined)
        setError('Sign in with an authorized admin account to view image history.')
        return
      }
      if (!response.ok) throw new Error()
      if (format) {
        const link = document.createElement('a')
        link.href = URL.createObjectURL(await response.blob())
        link.download = 'image-audit.' + format
        link.click()
        setTimeout(() => URL.revokeObjectURL(link.href), 1000)
      } else {
        const data = await response.json()
        if (id === request.current) setResult(data)
      }
    } catch {
      if (id === request.current) setError('Image history unavailable. Try again.')
    }
  }

  useEffect(() => {
    const refresh = () => load('built_at_from=' + new Date().toISOString().slice(0, 10))
    refresh()
    window.addEventListener('lp-session-changed', refresh)
    return () => window.removeEventListener('lp-session-changed', refresh)
  }, [])
  const applied = new URLSearchParams(filters)
  const reconstructed = applied.get('origin') === 'reconstructed'
  const health = result?.health
  const total = result?.daily.reduce((n, d) => n + d.cards, 0) || 0
  return <main className="audit">
    <h1>Card image audit</h1>
    {error && <p role="alert">{error}</p>}
    {!result && !error && <p>Loading history…</p>}
    {health && <p>{health.failed} failed writes in this API process · {health.bad} unreadable lines in range</p>}
    <form hidden={!result} onSubmit={event => {
      event.preventDefault()
      const q = new URLSearchParams()
      new FormData(event.currentTarget).forEach((v, k) => { if (v) q.set(k, String(v)) })
      load(q.toString())
    }}>
      <details className="controls"><summary>Filter history</summary>
      <div className="filters">
        {fields.map(([name, label]) => <label key={name}>{label}
          <input type={name.includes('_at_') ? 'date' : 'text'} name={name} defaultValue={name === "built_at_from" ? new Date().toISOString().slice(0, 10) : ""} />
        </label>)}
        <label>Image slot<select name="slot"><option value="">All cards · desktop first</option><option value="hero">Desktop hero</option><option value="mobile">Mobile</option><option value="story">Story inset</option></select></label>
        <label>History<select name="origin"><option value="recorded">Recorded</option><option value="reconstructed">Reconstructed</option></select></label>
        <label>Count<select name="distinct"><option value="0">Every build</option><option value="1">Distinct per surface per day</option></select></label>
      </div>
      <div className="actions">
        {['missing', 'fallback', 'mismatch'].map(k => <label key={k}><input type="checkbox" name={k} value="1" /> {k}</label>)}
        <button>Apply filters</button>
      </div></details>
      <div className="actions">
        {['csv', 'json'].map(f => <button key={f} type="button" onClick={() => load(filters, 0, f)}>Export {f.toUpperCase()}</button>)}
      </div>
    </form>
    {result && <>
      <h2>{reconstructed ? 'Reconstructed history' : 'Recorded history'} · {total} cards</h2>
      <small>{applied.get('built_at_from') || 'Earliest available'} to {applied.get('built_at_to') || 'latest'} · {applied.get('slot') || 'all cards, desktop first'}</small>
      {!result.daily.length ? <p>No matching cards.</p> : <>
        <p>Coverage counts selected image URLs. {reconstructed ? 'Saved snapshots do not include browser reports.' : 'Browser failures are sitewide reports for each UTC day, independent of card filters.'}</p>
        <div className="days"><table>
          <thead><tr><th>UTC day</th><th>Selected / cards</th><th>Coverage</th><th>Browser failures</th></tr></thead>
          <tbody>{result.daily.map(d => <tr key={d.day}><td>{d.day}</td><td>{d.pictures} / {d.cards}</td><td>{d.coverage == null ? '—' : d.coverage + '%'}</td><td>{d.browser ?? '—'}</td></tr>)}</tbody>
        </table></div>
        <div className="actions">
          <button disabled={!page} onClick={() => load(filters, page - 1)}>Previous</button>
          Page {page + 1} of {Math.max(1, Math.ceil(total / 40))}
          <button disabled={(page + 1) * 40 >= total} onClick={() => load(filters, page + 1)}>Next</button>
        </div>
      </>}
      {result.rows.map(row => <article key={row.build_id + '-' + row.position}>
        {safe(row.image_url) ? <img src={safe(row.image_url)} loading="lazy" referrerPolicy="no-referrer" alt={row.player_name || row.image_type} /> : <strong>No photo</strong>}
        <div>
          <small>{row.built_at} · {row.surface} / {row.card_type} · {row.league} {row.game_id}</small>
          <h3>{row.headline || row.player_name || row.matchup || row.card_type}</h3>
          <p>{row.body}</p>
          <b>{row.image_type.replace(/_/g, ' ')} · level {row.fallback_level}</b> {row.image_provider} {safe(row.source_url) && <a href={safe(row.source_url)} target="_blank" rel="noreferrer">Source</a>}
          {Object.entries(row.slots || {}).map(([key, value]) => <div key={key}>
            {key === 'hero' ? 'Desktop' : key === 'mobile' ? 'Mobile' : 'Story'} · {safe(value.image_url)
              ? <a href={safe(value.image_url)} target="_blank" rel="noreferrer">{value.image_url}</a>
              : value.failure_reason || 'No photo'}
          </div>)}
          {!Object.keys(row.slots || {}).length && row.failure_reason && <p>{row.failure_reason}</p>}
          <details><summary>Card, selection and recent worker activity</summary>
            <pre>{JSON.stringify({ ...row, card_json: JSON.parse(row.card_json), image_query: JSON.parse(row.image_query || 'null') }, null, 2)}</pre>
          </details>
        </div>
      </article>)}
    </>}
    <style>{`
      .audit{max-width:1100px;margin:auto;padding:24px 16px;color:#e4e4e7;background:#111216;min-height:100vh;font:14px/1.5 system-ui;overflow-wrap:anywhere}
      .audit h1,.audit h2,.audit h3{font-weight:700;color:white}.audit h1{font-size:28px}.audit h2{font-size:20px;margin-top:24px}.audit h3{font-size:17px}
      .audit p,.audit small{color:#b6bdcb;margin:6px 0}.audit .filters{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:10px;margin:18px 0}
      .audit label{min-width:0}.audit input:not([type=checkbox]),.audit select,.audit button{box-sizing:border-box;background:#21252c;border:1px solid #454b56;padding:9px;border-radius:6px;color:white;color-scheme:dark}
      .audit .filters input,.audit select{width:100%;display:block}.audit .actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:16px 0}
      .audit button,.audit summary{cursor:pointer}.audit button:disabled{opacity:.45}.audit button:first-of-type{background:#21493f}.audit a,.audit summary{color:#6ee7b7}
      .audit .days{max-height:210px;overflow:auto}.audit table{width:100%;text-align:left;font-size:13px;color:inherit;overflow-wrap:normal;border-collapse:collapse}.audit td:first-child{white-space:nowrap}.audit .controls{margin-top:16px}.audit td,.audit th{padding:6px 3px}
      .audit article,.audit tr{border-bottom:1px solid #353943}.audit article{display:grid;grid-template-columns:160px minmax(0,1fr);gap:16px;padding:18px 0}
      .audit img{width:100%;max-height:170px;object-fit:contain}.audit pre{white-space:pre-wrap;font-size:12px}
      @media(max-width:540px){.audit article{grid-template-columns:1fr}.audit .filters{grid-template-columns:1fr 1fr}.audit table{font-size:12px}}
    `}</style>
  </main>
}
