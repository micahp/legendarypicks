// Design fixture only. Never loaded on the public home page.
import { useState } from 'react'
import { Feed } from './ForYou'
import { Breakdown } from '../Game/Community'

const panel = 'rounded-2xl border border-lp-line bg-lp-card p-4'
const link = 'text-sm font-bold text-lp-accent'
const areas = ['Houston','Alief','Texas Longhorns']
const options = ['Adrian Kempe','Brock Boeser']
export default function ForYouPreview({ art }: { art: string }) {
  const [area,select] = useState('All')
  const [follows,follow] = useState(areas)
  const [edit,toggle] = useState(false)
  const [view,show] = useState('')
  const [choice,choose] = useState('')
  const [picked,save] = useState('')
  function portrait(x: number,y: number,size: number) {
    return <span aria-hidden className="inline-block h-9 w-9 shrink-0 rounded-full bg-lp-sunk" style={{
      backgroundImage:'url('+art+')',backgroundSize:153600/size+'% auto',
      backgroundPosition:x/(1536-size)*100+'% '+y/(1024-size)*100+'%'
    }} />
  }
  const live = <div className={panel}>
    <div className="flex items-center justify-between text-xs font-bold">
      <span className="text-lp-live">● LIVE　2nd · 08:42</span><span>DAL 1 – 1 COL</span>
    </div>
    <div className="my-3 flex items-center gap-3">{portrait(1055,355,85)}
      <div><div className="text-xs text-lp-muted">Your pick · Anytime goal</div>
        <b>Jason Robertson</b><div className="text-sm text-lp-muted">0 goals · 3 shots</div></div>
    </div>
    <button className={link} onClick={() => show('live')}>See live picks →</button>
  </div>
  const next = <div className={panel}>
    <p className="text-xs font-bold text-lp-muted">LAK at VAN　·　Tonight, 9 PM CT</p>
    <h3 className="my-2 text-xl font-black">{picked ? 'Your pick' : 'Who scores tonight?'}</h3>
    {options.map((name,i) => (!picked || name === picked) && <button key={name} disabled={!!picked}
      className="flex w-full items-center gap-3 border-t border-lp-line py-2 text-sm font-bold"
      aria-pressed={choice === name} onClick={() => choose(name)}>
      {portrait(1054,i ? 786 : 695,78)}{name}
      <span className="ml-auto text-xl text-lp-accent">{choice === name ? '✓' : '○'}</span>
    </button>)}
    {picked ? <button className={link} onClick={() => save('')}>Change pick</button> :
      <button className="mt-2 w-full rounded-full bg-lp-accent p-3 text-sm font-bold text-lp-on-accent disabled:opacity-60"
        disabled={!choice} onClick={() => save(choice)}>Make a pick</button>}
  </div>
  const texas = area === areas[2]
  return <Feed tabs={['All',...follows]} selected={area} select={v => { select(v); show('') }}
    action={<button className={link} onClick={() => toggle(!edit)}>{edit ? 'Done' : 'Personalize'}</button>}
    aside={<>{live}{next}</>}>
    {edit && <div className={panel}><b>Your communities</b>
      {areas.map(a => <label key={a} className="flex gap-3 py-2"><input type="checkbox" checked={follows.includes(a)}
        onChange={() => {follow(follows.includes(a) ? follows.filter(f => f !== a) : [...follows,a]); select('All'); show('')}} />{a}</label>)}
    </div>}
    {view ? <div className={panel}>
      <button className={link} onClick={() => show('')}>← Back to feed</button>
      <h3 className="mt-4 text-2xl font-black">{view === 'live' ? 'DAL 1 – 1 COL' : 'EDM 4 – 2 CGY'}</h3>
      <p className="mb-4 mt-1 font-bold text-lp-accent">Community · {view === 'live' ? 'Live' : 'Final'}</p>
      {view === 'live' ? <><p className="mb-3">12 of 40 picked Robertson to score.</p>
        <p>You need one goal. Robertson has three shots through the second period so far.</p></> :
        <><h4 className="font-bold">Maya R. · Alief</h4>
        <p className="my-2 text-sm">6:42 PM CT · Picked Connor McDavid to score before the 7 PM start.</p>
        <p className="mb-5 font-bold text-lp-accent">1 goal · Card earned</p>
        <h4 className="mb-2 font-bold">Houston · McDavid to score</h4>
        <Breakdown counts={{countA:8,countB:23,countDraw:0,total:31}} away="Yes" home="No" /></>}
    </div> : texas ? <div className={panel}><h3 className="text-xl font-black">Texas Longhorns</h3>
      <p className="mt-2 text-lp-muted">No public cards yet today. Make a pick for tonight’s games.</p></div> :
    <article className={panel}>
      <div className="flex items-center gap-2 text-sm">{portrait(49,260,79)}
        <div><b>Maya R.</b><div className="text-xs text-lp-muted">Alief · 12m ago</div></div>
        <span className="ml-auto text-xs font-bold text-lp-accent">✦ Card earned</span>
      </div>
      <h3 className="my-3 text-[clamp(19px,5.2vw,32px)] font-black leading-tight tracking-tight">Maya called McDavid’s goal</h3>
      <button aria-label="See McDavid card and pick" className="relative mt-5 block w-full rounded-xl" onClick={() => show('final')}
        style={{aspectRatio:'755/344',backgroundImage:'url('+art+')',backgroundSize:'203.444% auto',backgroundPosition:'5% 60%',backgroundRepeat:'no-repeat',backgroundColor:'#101012'}}>
        <span className="absolute inset-y-0 right-0 w-[34%] rounded-r-xl bg-gradient-to-l from-black via-black to-transparent" />
        <span className="absolute -top-[7%] right-0 h-[113%] aspect-[325/477]" style={{
          backgroundImage:'url('+art+')',backgroundSize:'472.615% auto',backgroundPosition:'53.1% 66.7%',
          clipPath:'polygon(19% 4%,98% 0,99% 4%,82% 99%,1% 94%,0 91%)'
        }} />
      </button>
      <div className="mt-5 font-black">EDM 4 – 2 CGY　<span className="text-xs text-lp-muted">FINAL</span></div>
      <p className="text-sm text-lp-muted">Picked before puck drop · 1 goal scored</p>
      <div className="mt-3 border-t border-lp-line pt-3 text-sm">
        {area === 'Alief' ? '2 of 6 Alief fans picked McDavid' : '8 of 31 Houston fans picked McDavid'}
        <button className={'mt-2 block '+link} onClick={() => show('final')}>Game community ↗</button>
      </div>
    </article>}
  </Feed>
}
