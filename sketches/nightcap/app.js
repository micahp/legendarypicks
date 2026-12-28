const games=['JAX 30 DAL 24','CAR 16 PIT 6','TB 26 ATL 9','NO 41 ARI 16','BAL 23 CLE 20','LAC 22 MIA 20','NYJ 34 NE 0','LV 16 TEN 10','KC 20 SF 9'].map(x=>x.split(' '))
const $=s=>document.querySelector(s),main=$('main')
const ids=[154,144,146,148,149,150,151,152,153]
const lead=[
[50898022,'One stop between Dallas and the end zone.','Dak Prescott had already thrown three touchdowns. Dallas needed a fourth. Watch Antonio Johnson break up the pass that sealed Jacksonville’s third straight win.'],
[50894262,'Baltimore had the ball. Cleveland needed a miracle.','Derrick Henry’s fumble gave the Browns a way back into the game. Cleveland forced overtime, where Baltimore finally escaped, 23–20.'],
[50894310,'A 58-yard kick. A two-point game.','Miami needed three points to beat the Chargers. Turn the sound up for the moment the ball reaches the upright.'],
[50895660,'How did Fred Warner catch that?','Warner picked off Patrick Mahomes, but Kansas City held the 49ers to 37 rushing yards and handed them their second loss.'],
[50894736,'One yard less and the pick flips.','Ashton Jeanty scored the opening touchdown. His final rushing total was 101 on 19 carries, just half a yard over our sample line of 100.5.'],
[50893765,'From 64 yards out.','Jake Moody gave Atlanta three of its nine points with one kick. Tampa Bay won the rushing battle 158 yards to 33.'],
[50894037,'Three turnovers in four plays.','Carolina and Pittsburgh kept handing the ball back. Will Howard finished with four interceptions in a 16–6 defeat.'],
[50893216,'One touch was all Kamara needed.','Alvin Kamara scored on his first play. New Orleans put up 41 at home against Arizona.'],
[50893685,'Klubnik finds Cooper.','Cade Klubnik threw for 260 yards and two touchdowns. The Jets shut New England out, 34–0.']]
let active=lead[0][0],mode='Nightcap',answer='',failed=new Set()
try{answer=localStorage.ncAnswer||''}catch{}
const by=id=>clips.find(c=>c.id===id),ok=c=>c&&Date.parse(c.end)>Date.now()&&!failed.has(c.id),game=c=>ids.indexOf(c.game),score=i=>games[i].join(' '),btn=(s,f,k='alt')=>'<button class="'+k+'" onclick="'+f+'">'+s+'</button>',tag=s=>'<div class=tag>'+s+'</div>',title=s=>'<div class=line><h2>'+s+'</h2></div>',stamp=d=>Math.floor(d/60)+':'+String(d%60).padStart(2,'0')
const order=[...new Set([...lead.map(a=>a[0]),...clips.map(c=>c.id)])].map(by)
const watched=new Set()
function playlist(){
 return order.filter(c=>ok(c)&&(!mode.startsWith('Game')||game(c)===+mode.slice(4)))
}
function pending(){
 const pos=order.findIndex(c=>c.id===active),available=new Set(playlist())
 return [...order.slice(pos+1),...order.slice(0,pos)].filter(c=>available.has(c)&&!watched.has(c.id))
}
function go(m){
 const v=$('video')
 if(v){v.pause();v.onended=v.onerror=v.onplay=null}
 if(mode!==m)watched.clear()
 mode=m;render();scrollTo(0,0)
}
function choose(id){
 if(!$('video')){active=id;go('Nightcap')}
 if(!$('video'))return
 switchClip(id,true)
 $('video').scrollIntoView({block:'nearest'})
}
function openGame(i){active=order.find(c=>game(c)===i&&ok(c))?.id||0;go('Game'+i)}
function item(c){
 let story=lead.find(a=>a[0]===c.id)
 return btn('<div class=thumb>LP<img alt="" loading=lazy src="'+c.thumb+'" onerror="this.remove()"><span>'+stamp(c.dur)+'</span></div><div><small>'+(watched.has(c.id)?'✓ ':'')+score(game(c))+'</small>'+(story?.[1]||c.title)+'</div>','choose('+c.id+')','item '+(active===c.id?'on':''))
}
function player(){return '<video playsinline controls preload=metadata></video><div id=status class=row aria-live=polite style="padding:14px 0;border-bottom:1px solid #303237"></div>'}
function updateList(){
 let list=playlist(),q=$('.queue')
 q.innerHTML='<h2>'+(mode==='Nightcap'?'Plays of the night':'Game clips')+'</h2>'+list.map(item).join('')
 let current=q.querySelector('.on')
 if(current&&q.scrollHeight>q.clientHeight)q.scrollTop+=current.getBoundingClientRect().top-q.getBoundingClientRect().top-44
 const extra=$('#extra')
 if(extra){
 let c=by(active),i=game(c),story=lead.find(a=>a[0]===active)
 $('.info').innerHTML=tag('ESPN &nbsp; / &nbsp; '+score(i)+' · Final')+'<h2>'+(story?.[1]||c.title)+'</h2><p>'+(story?.[2]||recaps[i])+'</p>'+btn('Full game recap →','openGame('+i+')','tag')
 const others=list.filter(x=>game(x)===i&&x.id!==active)
 extra.innerHTML=others.length?title('More from '+games[i][0]+' vs. '+games[i][2])+'<div class=cards>'+others.map(item).join('')+'</div>':''
 }
}
function statusLine(){
 const next=pending()[0]
 $('#status').innerHTML='<small>'+watched.size+' / '+playlist().length+' watched</small>'+(next?btn('Next › &nbsp; '+score(game(next)),'advance(false)','tag'):tag('Last clip'))
}
function switchClip(id,start){
 const v=$('video'),c=by(id)
 if(!v)return
 if(!ok(c)){advance(false,start);return}
 active=id
 watched.delete(id)
 v.onplay=()=>{if(watched.delete(id))updateList();statusLine()}
 v.onended=()=>{if(v.ended)advance(true)}
 v.onerror=()=>{if(v.error){failed.add(id);advance(false,start||!v.paused||v.currentTime>0)}}
 v.poster=c.thumb
 v.setAttribute('aria-label',c.title)
 v.src=c.url
 updateList();statusLine()
 if(start)v.play().catch(e=>{if(e.name==='NotAllowedError'&&id===active)$('#status').innerHTML=btn('Continue watching',"$('video').play()",'pill')})
}
function advance(ended,start=true){
 if(ended)watched.add(active)
 let next=pending()[0]
 if(next){switchClip(next.id,start);return}
 updateList()
 const total=playlist().length
 $('#status').innerHTML=tag(total?'Finished · '+total+' watched':'No clips available')+' '+btn('Restart playlist','restart()','alt')
}
function restart(){watched.clear();failed.clear();let first=playlist()[0];if(first)switchClip(first.id,true);else render()}
function quiz(){return '<section class="panel green">'+tag('Monday reveal')+'<h3>Who had more rushing yards Sunday?</h3><p>'+(answer?'Your call · '+answer:'One yard separated these two.')+'</p><div class=row>'+(answer?btn('Preview Monday morning →',"go('Monday')",'pill')+btn('Change','vote(0)'):btn('Chuba Hubbard','vote(1)')+btn('Sean Tucker','vote(2)'))+'</div></section>'}
function vote(i){answer=['','Chuba Hubbard','Sean Tucker'][i];try{localStorage.ncAnswer=answer}catch{}let panel=$('.green');if(panel)panel.outerHTML=quiz();else render()}
function pick(){return '<section class=panel>'+tag('Sample pick · Over 100.5 rushing yards')+'<h2>Ashton Jeanty</h2><p>19 carries. 101 yards. Half a yard to spare.</p>'+(ok(by(50894736))?btn('Watch the opening TD','choose(50894736)','pill'):btn('Raiders recap','openGame(7)'))+'</section>'}
function render(){
$('nav').innerHTML=['Nightcap','Scores','My picks','Daily quiz'].map(m=>btn(m,"go('"+m+"')",mode===m?'on':'')).join('')
let html='',featured=lead.map(a=>by(a[0])).filter(ok)
if(mode==='Nightcap'){
if(!ok(by(active)))active=(featured[0]||clips.find(ok))?.id
let c=by(active),story=lead.find(a=>a[0]===active)
html='<div class=ticker>'+games.map(([a,b,d,e],i)=>btn('<small>FINAL'+(i===4?' OT':'')+'</small> &nbsp; '+a+' <b>'+b+'</b> &nbsp; '+d+' '+e,'openGame('+i+')','')).join('')+'</div><div class=line><h1><b>☾</b> THE NIGHTCAP</h1><small>Sun, Dec 27 · NFL</small></div>'
if(c){html+='<div class=grid><div>'+player()+'<div class=info></div></div><aside class=queue></aside></div><div id=extra></div>'
}else html+='<p>Sunday’s ESPN clips are no longer available. Read the nine game stories below.</p>'+scores()
html+=title('Your night')+'<div class=cards>'+pick()+quiz()+'</div>'
}else if(mode==='Scores')html=title('Sunday finals')+scores()
else if(mode.startsWith('Game')){let i=+mode.slice(4),list=clips.filter(c=>game(c)===i&&ok(c));html=title(score(i)+' · Final')+'<div class=grid><div>'+(list.length?player(by(active)||list[0]):'')+'<p class=bodycopy>'+recaps[i]+'</p>'+btn('Back to Nightcap',"go('Nightcap')")+'</div><aside class=queue><h2>'+(list.length?'Game clips':'Sunday finals')+'</h2>'+(list.length?list.map(item).join(''):scores())+'</aside></div>'}
else if(mode==='Monday')html=title('Monday morning')+'<div class=panel>'+tag(answer==='Sean Tucker'?'Correct':'You picked Hubbard')+'<h2>Sean Tucker by a yard.</h2><p>Tucker ran for 125 on 30 carries. Hubbard had 124 on 27. Both scored.</p><div class=row>'+[50893128,50893430].filter(id=>ok(by(id))).map((id)=>btn(id===50893128?'Watch Tucker’s TD':'Watch Hubbard’s TD','choose('+id+')')).join('')+btn('Reset quiz',"vote(0);go('Daily quiz')")+'</div></div>'
else html=title(mode)+(mode==='My picks'?pick():quiz())
main.innerHTML=html+'<footer>Sunday, December 27, 2026 · Game footage from ESPN. Clips expire December 29–30 UTC. Sample pick and quiz.</footer>'
if($('video'))switchClip(active,false)
}
function scores(){return games.map(([a,b,c,d],i)=>btn('<span>'+a+' <b>'+b+'</b></span><span>'+c+' '+d+'</span><small>Final '+(i===4?'OT':'')+'</small> ›','openGame('+i+')','game')).join('')}
render()
