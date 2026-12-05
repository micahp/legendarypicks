import { useId } from 'react'

type Evidence = {value: unknown; source:string; asOf:string; season:number; gameIds?:string[]; logIds?:string[]}
type Passage = {text:string; evidenceIds:string[]}
type Capsule = {version:string; bundle:{teamId:string; teamName:string; season:number; asOf:string; facts:Record<string,Evidence>}; draft:{headline:Passage; analysis:Passage[]; championshipCase:Passage; vulnerability:Passage}; review:{status:string; at:string}}
type Team = {id:string; name:string; seed:number; record?:string; logo?:string; committeeRank?:number; editorial?:Capsule}
function valueText(value:unknown):string {
  if (typeof value==='number') return Number.isInteger(value)?String(value):value.toFixed(2)
  if (typeof value==='string') return value
  return JSON.stringify(value) ?? ''
}
export default function TeamEditorialCapsule({team,season,publishedAt}:{team:Team;season:number;publishedAt:string}) {
  const prefix=useId()
  const report=team.editorial
  const valid=report?.version==='team-capsule-v1' && report.review?.status==='approved' &&
    report.bundle?.teamId===team.id && report.bundle?.teamName===team.name && report.bundle?.season===season &&
    Date.parse(report.bundle.asOf)<=Date.parse(report.review.at) && Date.parse(report.review.at)<=Date.parse(publishedAt)
  const draft=valid?report!.draft:null
  const facts:Record<string,Evidence>=valid?report!.bundle.facts:{}
  const cited=draft?Array.from(new Set([draft.headline,...draft.analysis,draft.championshipCase,draft.vulnerability].flatMap(p=>p.evidenceIds))):[]
  const refs=(p:Passage)=>p.evidenceIds.map(id=>{const i=cited.indexOf(id);return <a key={id} className="text-xs text-emerald-500 underline ml-1" href={'#'+prefix+'-'+i} aria-label={'Evidence '+(i+1)} onClick={()=>{const details=document.getElementById(prefix+'-evidence') as HTMLDetailsElement|null;if(details)details.open=true}}>{i+1}</a>})
  return <article className="space-y-5 max-w-3xl mx-auto py-3" aria-label={'Scouting report for '+team.name}>
    <header className="flex items-center gap-3">
      {team.logo&&<img src={team.logo} alt="" width={48} height={48} className="object-contain shrink-0"/>}
      <div><h3 className="text-xl font-bold">{team.name}</h3><p className="text-sm text-zinc-500 dark:text-zinc-400">Seed {team.seed}{team.record?' · '+team.record:''} · {season} season</p></div>
    </header>
    {!draft?<p className="text-sm text-zinc-500 dark:text-zinc-400">A reviewed current-season scouting report has not been published for this team yet.</p>:<>
      <h4 className="text-2xl font-bold leading-tight">{draft.headline.text}{refs(draft.headline)}</h4>
      <p className="text-xs text-zinc-500 dark:text-zinc-400">Legendary Picks analysis · Evidence through {new Date(report!.bundle.asOf).toLocaleDateString('en-US',{timeZone:'UTC',year:'numeric',month:'short',day:'numeric'})} UTC</p>
      <div className="space-y-4 leading-relaxed">{draft.analysis.map((p,i)=><p key={i}>{p.text}{refs(p)}</p>)}</div>
      <div className="border-t border-zinc-300 dark:border-zinc-800 pt-4 space-y-4">
        <div><h5 className="font-semibold">Why they can win it all</h5><p className="mt-1 leading-relaxed">{draft.championshipCase.text}{refs(draft.championshipCase)}</p></div>
        <div><h5 className="font-semibold">What could send them home</h5><p className="mt-1 leading-relaxed">{draft.vulnerability.text}{refs(draft.vulnerability)}</p></div>
      </div>
      <details id={prefix+'-evidence'} className="border-t border-zinc-300 dark:border-zinc-800 pt-3">
        <summary className="cursor-pointer text-sm text-emerald-500">Evidence and methodology</summary>
        <ol className="list-decimal pl-5 space-y-3 mt-3 text-sm">{cited.map((id,i)=>{const f=facts[id];return f&&<li id={prefix+'-'+i} key={id} className="break-words"><div className="font-medium">{id.replace(/_/g,' ')}</div><div className="whitespace-pre-wrap">{valueText(f.value)}</div><div className="text-xs text-zinc-500 dark:text-zinc-400">{/^https:\/\//i.test(f.source)?<a href={f.source} rel="noreferrer" className="underline">{f.source}</a>:f.source} · {f.season} · {f.asOf}{f.gameIds?.length?' · '+f.gameIds.length+' captured games':''}</div></li>})}</ol>
        <p className="text-xs text-zinc-500 dark:text-zinc-400 mt-3">Evidence links document the source claims. Scouting judgments are editorial interpretations, not simulated probabilities.</p>
      </details>
    </>}
  </article>
}
