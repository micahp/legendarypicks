import {useEffect,useMemo,useState} from 'react'
import {CFP_ROUNDS,participants,modelBracket} from '../../lib/bracketEngine.mjs'
import {postseasonSummary,matchupProbability} from '../../lib/cfpPostseason.mjs'
import {requestCfp} from '../../lib/cfpApi'
import TeamEditorialCapsule from './TeamEditorialCapsule'

const panel='bg-zinc-900 rounded-lg p-4 space-y-3'
const muted='text-sm text-zinc-400'
const button='border border-zinc-700 rounded px-3 py-2 text-sm'
const pct=(p:number|null)=>p===null?'—':(100*p).toFixed(1)+'%'
const when=(s?:string)=>s&&Number.isFinite(Date.parse(s))?new Date(s).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'}):null
type Team={id:string;seed:number;name:string;record?:string;logo?:string;committeeRank?:number|null;qualification?:string;editorial?:any}
type Field={id:string;season:number;state:'official'|'projected';teams:Team[];source:string;publishedAt:string;results?:Record<string,string>;finalScores?:Record<string,Record<string,number>>;model?:any;slotKickoffs?:Record<string,string>;slotLabels?:Record<string,string>;entriesOpen?:boolean;writesEnabled?:boolean;selection?:{source:string;firstOut?:{rank:number;name:string;record:string}[]}}
function TeamName({team}:{team:Team}) {
  return <span className="flex items-center gap-2 min-w-0">{team.logo&&<img src={team.logo} alt="" width={24} height={24} className="shrink-0 object-contain"/>}<span className="text-xs text-zinc-400 tabular-nums">{team.seed}</span><span>{team.name}</span></span>
}
export default function CfpPostseason({mode}:{mode:'race'|'bracket'}) {
  const [field,setField]=useState<Field|null>(null),[loaded,setLoaded]=useState(false),[error,setError]=useState(''),[scout,setScout]=useState<string|null>(null),[forecastView,setForecastView]=useState(false)
  useEffect(()=>{
    let stopped=false, timer:ReturnType<typeof setTimeout>, controller:AbortController
    const refresh=async()=>{
      controller=new AbortController()
      try {
        const data=await requestCfp('',undefined,controller.signal)
        if(stopped)return
        if(!['official','projected','awaiting_field'].includes(data?.state))throw Error('Unexpected tournament response')
        setField(data.state==='awaiting_field'?null:data);setError('')
      } catch(e) {if(!stopped)setError(String(e.message||e))}
      finally {if(!stopped){setLoaded(true);timer=setTimeout(refresh,30000)}}
    }
    refresh()
    return ()=>{stopped=true;clearTimeout(timer);controller?.abort()}
  },[])
  const computation=useMemo(()=>{
    if(!field)return null
    try{return {summary:postseasonSummary(field.teams,field.results||{},field.state==='official'?field.model:null),error:''}}
    catch(e){return {summary:null,error:String(e.message||e)}}
  },[field])
  const summary=computation?.summary
  const modelPicks=useMemo(()=>{
    if(!summary?.forecastAvailable||!field?.model)return null
    try{return modelBracket(summary.draw,(g,a,b)=>matchupProbability(field.model,g,a,b))}
    catch{return null}
  },[summary,field])
  const title=mode==='race'?'Playoff Race':'College Football Playoff Bracket'
  if(!loaded)return <section className={panel}><h2 className="text-xl font-semibold">{title}</h2><p role="status" className={muted}>Loading CFP field…</p></section>
  if(!field||!summary)return <section className={panel}><h2 className="text-xl font-semibold">{title}</h2><p role="status" className={muted}>{error||computation?.error?'Tournament data unavailable. '+(error||computation?.error):'No verified field has been published to Legendary Picks yet.'}</p><a href="/brackets" className="text-emerald-400 text-sm">Bracket Challenge</a></section>
  const official=field.state==='official',results=field.results||{},teams=[...field.teams].sort((a,b)=>a.seed-b.seed),by=Object.fromEntries(teams.map(t=>[t.id,t]))
  const selected=by[scout||'']||teams[0]
  const showModel=mode==='bracket'&&forecastView&&!!modelPicks
  const shown=showModel?modelPicks:results
  const active=teams.filter(t=>!summary.rows[t.id].eliminated)
  const ranked=[...teams].sort((a,b)=>summary.forecastAvailable?(summary.rows[b.id].title-summary.rows[a.id].title||a.seed-b.seed):a.seed-b.seed)
  const label=(id:string)=>field.slotLabels?.[id]||''
  const feeder=(id:string):string=>{if(field.slotLabels?.[id])return field.slotLabels[id];const g=summary.draw.find(x=>x.id===id);return g?g.slots.map(s=>s.team?'No. '+by[s.team].seed:feeder(s.game!)).join(' / '):'TBD'}
  const selectedRow=summary.rows[selected.id]
  return <div className="space-y-4">
    <section className={panel}>
      <div className="flex items-start justify-between gap-3 flex-wrap"><div><p className="text-xs uppercase tracking-wide text-emerald-400">{field.season}–{String(field.season+1).slice(-2)} postseason</p><h2 className="text-xl font-bold">{title}</h2><p className={muted}>{official?'Official field':'Projected field — not official qualification'} · <a className="underline" href={field.source} rel="noreferrer">Source</a> · {when(field.publishedAt)||'Publication time unavailable'}</p></div><a className="rounded bg-emerald-700 text-white px-3 py-2 text-sm font-semibold" href="/brackets">{official&&field.entriesOpen&&field.writesEnabled?'Enter Bracket Challenge':'Explore Bracket Challenge'}</a></div>
      {error&&<p role="status" className="text-sm text-amber-300">Refresh failed; showing last successful publication. {error}</p>}
      <div className="grid grid-cols-3 gap-3 border-t border-zinc-800 pt-3">
        <div><p className={muted}>{official?'Qualified':'Projected field'}</p><p className="text-2xl font-bold">{teams.length}</p></div>
        <div><p className={muted}>{summary.champion?'Champion':official?'Still alive':'Projected byes'}</p><p className="text-xl font-bold">{summary.champion?by[summary.champion].name:official?active.length:teams.filter(t=>t.seed<=4).length}</p></div>
        <div><p className={muted}>{official?'Games remaining':'Projected games'}</p><p className="text-2xl font-bold">{summary.remaining}</p></div>
      </div>
    </section>
    {mode==='race'?<section className={panel}>
      <h3 className="font-semibold">{official?'Championship race':'Projected playoff field'}</h3>
      <p className={muted}>{summary.forecastAvailable?'Advancement probabilities condition the frozen LP forecast on recorded final results; not live in-game odds. Model as of '+(when(field.model.asOf)||'unknown'):'No approved tournament-wide model forecast. Dashes are unavailable, not zero.'}{summary.forecastError?' Forecast validation failed: '+summary.forecastError:''}</p>
      <div className="overflow-x-auto"><table className="w-full text-sm min-w-[740px] text-left"><thead className="text-xs text-zinc-400"><tr>{['Team / seed','Record','Selection rank','Status','Quarterfinal','Semifinal','Final','Champion'].map(h=><th key={h} className="p-2 font-medium">{h}</th>)}</tr></thead><tbody>{ranked.map(t=>{const r=summary.rows[t.id];return <tr key={t.id} className="border-t border-zinc-800"><td className="p-2"><button className="text-left hover:text-emerald-400" onClick={()=>setScout(t.id)}><TeamName team={t}/></button></td><td className="p-2">{t.record||'—'}</td><td className="p-2">{t.committeeRank??'—'}</td><td className="p-2">{summary.champion===t.id?'Champion':r.eliminated?'Eliminated':r.wins?'Advanced':t.seed<=4?'Bye':'First round'}{t.qualification&&<span className="block text-xs text-zinc-400">{t.qualification}</span>}</td>{[1,2,3].map(i=><td key={i} className="p-2 tabular-nums">{pct(r.reach?.[i]??null)}</td>)}<td className="p-2 tabular-nums font-semibold">{pct(r.title)}</td></tr>})}</tbody></table></div>
      {field.selection?.firstOut?.length>0&&<div className="border-t border-zinc-800 pt-3"><h4 className="font-medium">Highest-ranked teams left out</h4><p className={muted}>{field.selection.firstOut.map(t=>'No. '+t.rank+' '+t.name+' ('+t.record+')').join(' · ')} · <a href={field.selection.source} className="underline" rel="noreferrer">Committee rankings</a></p></div>}
    </section>:<section className={panel}>
      <div className="flex items-center justify-between flex-wrap gap-2"><h3 className="font-semibold">{showModel?'Frozen model bracket':official?'Official tournament bracket':'Projected bracket'}</h3>{modelPicks&&<button className={button} onClick={()=>setForecastView(v=>!v)}>{showModel?'Show actual bracket':'Show model bracket'}</button>}</div>
      <p className={muted}>{showModel?'Pre-tournament prediction, not actual results.':'Actual advancement follows published finals. Unknown opponents are shown as prior-game winners.'}</p>
      <div className="overflow-x-auto pb-2"><div className="grid grid-cols-4 gap-4 min-w-[850px]">{CFP_ROUNDS.map((round,i)=><section key={round} className="flex flex-col gap-3"><h4 className="font-semibold text-sm">{round}</h4><div className="flex flex-1 flex-col justify-around gap-3">{summary.draw.filter(g=>g.round===i).map(g=><article key={g.id} className="border border-zinc-700 rounded p-2 space-y-1"><p className="text-xs text-zinc-400">{[label(g.id),when(field.slotKickoffs?.[g.id])].filter(Boolean).join(' · ')}</p>{participants(g,shown).map((id,j)=><div key={j} className={'py-2 px-1 border-t border-zinc-800 '+(id&&shown[g.id]===id?'text-emerald-400':'')}>{id?<button className="w-full text-left" onClick={()=>setScout(id)}><span className="flex justify-between gap-2 items-center"><TeamName team={by[id]}/>{!showModel&&field.finalScores?.[g.id]?.[id]!==undefined&&<span className="font-semibold tabular-nums">{field.finalScores[g.id][id]}</span>}</span>{shown[g.id]===id&&<span className="text-xs pl-2">{showModel?'Pick':'Won'}</span>}</button>:<span className={muted}>Winner of {feeder(g.slots[j].game!)}</span>}</div>)}</article>)}</div></section>)}</div></div>
      <p className={muted}>Make your picks, compare with the model and track your pool in the <a className="text-emerald-400 underline" href="/brackets">Bracket Challenge</a>.</p>
    </section>}
    <section className={panel}>
      <h3 className="font-semibold">Championship paths</h3><p className={muted}>Select a contender to see all possible remaining opponents by round. These are structural possibilities, not guarantees or predicted opponents.</p>
      <div className="flex gap-2 flex-wrap">{teams.map(t=><button key={t.id} className={button+(t.id===selected.id?' border-emerald-400 text-emerald-400':'')} aria-pressed={t.id===selected.id} onClick={()=>setScout(t.id)}>{t.seed} {t.name}</button>)}</div>
      <h4 className="font-medium">{selected.name}</h4>
      {summary.champion===selected.id?<p>National champion</p>:selectedRow.eliminated?<p className={muted}>Eliminated from the tournament.</p>:<><p className={muted}>{selectedRow.remainingGames.length} wins still required to become champion</p><div className="space-y-2">{selectedRow.remainingGames.map(i=><div key={i} className="border-t border-zinc-800 pt-2"><p className="text-xs text-zinc-400">{CFP_ROUNDS[i]}</p><p className="text-sm">{selectedRow.opponents[i].map(id=>'No. '+by[id].seed+' '+by[id].name).join(' / ')}</p></div>)}</div></>}
      <TeamEditorialCapsule team={selected} season={field.season} publishedAt={field.publishedAt}/>
    </section>
  </div>
}
