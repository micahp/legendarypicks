"""CFP fixed-draw competition. Separate application DB; no sports DB writes."""
from __future__ import annotations
import datetime as dt
import json
import math
import sqlite3
import secrets
from pathlib import Path
from contextlib import closing

ROUNDS = ('First round','Quarterfinals','Semifinals','Championship')
POINTS = (10,20,40,80)

def instant(x):
    t=dt.datetime.fromisoformat(x.replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('timezone required')
    return t

def utcnow(): return dt.datetime.now(dt.timezone.utc)
def dump(x): return json.dumps(x,sort_keys=True,separators=(',',':'))
def draw(teams):
    seeds={t['seed']:t['id'] for t in teams}
    if len(teams)!=12 or set(seeds)!=set(range(1,13)) or len(set(seeds.values()))!=12: raise ValueError('12 unique seeds and IDs required')
    return [(f'r1-{i}',0,(seeds[a],seeds[b])) for i,(a,b) in enumerate(((8,9),(5,12),(7,10),(6,11)))]+[(f'r2-{i}',1,(seeds[s],f'@r1-{i}')) for i,s in enumerate((1,4,2,3))]+[('r3-0',2,('@r2-0','@r2-1')),('r3-1',2,('@r2-2','@r2-3')),('r4-0',3,('@r3-0','@r3-1'))]

def pair(slots,picks): return tuple(picks.get(x[1:]) if x.startswith('@') else x for x in slots)
def validate(d,picks,complete=False):
    if not isinstance(picks,dict) or set(picks)-{g[0] for g in d}: raise ValueError('invalid pick keys')
    for gid,_,slots in d:
        if gid not in picks:
            if complete: raise ValueError('incomplete bracket')
            continue
        p=pair(slots,picks)
        if None in p or picks[gid] not in p: raise ValueError('invalid winner: '+gid)

def grade(d,picks,results):
    correct=sum(picks.get(g)==v for g,v in results.items()); wrong=len(results)-correct
    return dict(score=sum(POINTS[r] for g,r,_ in d if g in results and picks.get(g)==results[g]),correct=correct,wrong=wrong,perfect=wrong==0)

def possibilities(d,results,probs=None):
    validate(d,results)
    def go(i,p,w):
        if i==len(d): yield p,w; return
        g,r,s=d[i]; a,b=pair(s,p)
        if g in results:
            yield from go(i+1,{**p,g:results[g]},w); return
        q=0.5 if probs is None else probability(probs,g,a,b)
        for t,v in ((a,q),(b,1-q)): yield from go(i+1,{**p,g:t},w*v)
    yield from go(0,{},1.)

def probability(probs,g,a,b):
    k='|'.join((g,a,b)); rev='|'.join((g,b,a))
    if k in probs: return probs[k]
    if rev in probs: return 1-probs[rev]
    raise ValueError('missing probability for '+k)

def model_picks(d,probs):
    p={}
    for g,_,s in d:
        a,b=pair(s,p);p[g]=a if probability(probs,g,a,b)>=.5 else b
    return p

def paths(d,entries,results,probs=None):
    for e in entries: validate(d,e['picks'],True)
    out={e['id']:{**grade(d,e['picks'],results),'maxPossible':0,'soleWins':0,'tiedWins':0,'soleWinProbability':0.,'tiedWinProbability':0.,'example':None,'exampleType':None} for e in entries}
    count=0
    if not entries: return {'scenarioCount':0,'entries':out,'probabilityBasis':None}
    for p,w in possibilities(d,results,probs):
        count+=1; scores=[grade(d,e['picks'],p)['score'] for e in entries]; top=max(scores); sole=scores.count(top)==1
        for e,s in zip(entries,scores):
            o=out[e['id']];o['maxPossible']=max(o['maxPossible'],s)
            if s==top:
                key='sole' if sole else 'tied';o[key+'Wins']+=1;o[key+'WinProbability']+=w
                if o['example'] is None or (sole and o['exampleType']=='tied'):
                    o['example']={g:t for g,t in p.items() if g not in results};o['exampleType']=key
    return {'scenarioCount':count,'entries':out,'probabilityBasis':'model' if probs is not None else 'equal outcomes, not a forecast'}

PROJECTED_ID='cfp-2026-projected'

def validate_projected_manifest(m):
    """Projected (pre-Selection-Sunday) bracket. Not a competition: no lock,
    results, fixtures or model, and no entries may ever exist for it. Teams,
    facts and logos may be refreshed with each new ranking release."""
    if m.get('id')!=PROJECTED_ID or m.get('season')!=2026 or m.get('state')!='projected' or not m.get('source','').startswith('https://'): raise ValueError('projected CFP 2026 source required')
    for k in ('lockAt','results','fixtures','slotKickoffs','model','finalScores'):
        if m.get(k) is not None: raise ValueError('projected bracket may not carry '+k)
    instant(m['publishedAt'])
    for t in m['teams']:
        if not all(isinstance(t.get(k),str) and t[k] for k in ('id','name','code')) or any(c in t['id'] for c in '@|'): raise ValueError('invalid team')
        if t.get('logo') and not str(t['logo']).startswith('https://'): raise ValueError('team logo must be an HTTPS URL')
        rank=t.get('committeeRank')
        if rank is not None and (type(rank) is not int or not 1<=rank<=25): raise ValueError('committee rank out of range')
        rec=t.get('record')
        if rec is not None and not (isinstance(rec,str) and rec.count('-')==1 and all(p.isdigit() for p in rec.split('-'))): raise ValueError('record must be W-L')
    if len({t['code'] for t in m['teams']})!=12: raise ValueError('duplicate team code')
    d=draw(m['teams'])
    for t in m['teams']:
        for f in t.get('facts',{}).values():
            if not f.get('source') or instant(f['asOf'])>instant(m['publishedAt']): raise ValueError('invalid team evidence cutoff')
        from bracket_editorial import validate_report
        validate_report(t,m['season'],m['publishedAt'])
    return d

def publish_projected(path,m,now=None):
    now=now or utcnow();validate_projected_manifest(m)
    if instant(m['publishedAt'])>now: raise ValueError('future publication')
    with closing(connect(path)) as c, c:
        c.execute('BEGIN IMMEDIATE')
        c.execute('INSERT INTO tournament VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(m['id'],dump(m)))

def load_projected(c):
    r=c.execute("SELECT payload FROM tournament WHERE id=?",(PROJECTED_ID,)).fetchone();return json.loads(r[0]) if r else None

def validate_manifest(m):
    if m['id']!='cfp-2026' or m['season']!=2026 or m['state']!='official' or not m.get('source','').startswith('https://'): raise ValueError('official CFP 2026 source required')
    published=instant(m['publishedAt']); lock=instant(m['lockAt'])
    if published>=lock: raise ValueError('invalid publication/lock')
    for t in m['teams']:
        if not all(isinstance(t.get(k),str) and t[k] for k in ('id','name','code')) or any(c in t['id'] for c in '@|'): raise ValueError('invalid team')
    if len({t['code'] for t in m['teams']})!=12: raise ValueError('duplicate team code')
    d=draw(m['teams']);validate(d,m.get('results',{}))
    scores=m.get('finalScores',{})
    if not isinstance(scores,dict) or set(scores)-set(m.get('results',{})): raise ValueError('final scores require corresponding final results')
    for g,_,slots in d:
        if g not in scores: continue
        values=scores[g]; a,b=pair(slots,m['results'])
        if not isinstance(values,dict) or set(values)!={a,b} or any(type(v) is not int or v<0 for v in values.values()): raise ValueError('invalid final scores '+g)
        if values[a]==values[b] or max(values,key=values.get)!=m['results'][g]: raise ValueError('score/winner mismatch '+g)
    fixtures=m.get('fixtures',{})
    if set(fixtures)-{g for g,_,_ in d} or len(set(fixtures.values()))!=len(fixtures) or any(not isinstance(v,str) or not v for v in fixtures.values()): raise ValueError('invalid game mapping')
    for t in m['teams']:
        for f in t.get('facts',{}).values():
            if not f.get('source') or instant(f['asOf'])>published: raise ValueError('invalid team evidence cutoff')
        from bracket_editorial import validate_report
        validate_report(t,m['season'],m['publishedAt'])
    model=m.get('model')
    if model:
        if not model.get('id') or not model.get('source') or not model.get('artifact') or instant(model['asOf'])>published: raise ValueError('invalid model provenance')
        probs=model['probabilities']
        if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in probs.values()): raise ValueError('invalid probability')
        for k,v in probs.items():
            g,a,b=k.split('|'); reverse='|'.join((g,b,a))
            if reverse in probs and not math.isclose(v+probs[reverse],1): raise ValueError('contradictory model inputs')
        # Complete all legal matchups, not just model's chosen path.
        list(possibilities(d,{},probs))
    return d

DDL='''CREATE TABLE tournament(id TEXT PRIMARY KEY, payload TEXT NOT NULL);
CREATE TABLE groups(id TEXT PRIMARY KEY, name TEXT NOT NULL, private INTEGER NOT NULL, tournament TEXT NOT NULL);
CREATE TABLE entries(id TEXT PRIMARY KEY, tournament TEXT NOT NULL, group_id TEXT, name TEXT NOT NULL, picks TEXT NOT NULL, created TEXT NOT NULL, request_id TEXT NOT NULL UNIQUE);
CREATE INDEX entries_group ON entries(tournament,group_id);'''
def init_db(path):
    with closing(sqlite3.connect(path)) as c, c: c.executescript(DDL)
def connect(path):
    c=sqlite3.connect('file:'+str(Path(path).resolve())+'?mode=rw',uri=True,timeout=10);c.row_factory=sqlite3.Row;return c

def publish(path,m,now=None):
    now=now or utcnow();validate_manifest(m)
    if instant(m['publishedAt'])>now: raise ValueError('future publication')
    with closing(connect(path)) as c, c:
        c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT payload FROM tournament WHERE id=?',(m['id'],)).fetchone()
        if old:
            prev=json.loads(old[0]);locked=now>=instant(prev['lockAt']);has_entries=c.execute('SELECT 1 FROM entries LIMIT 1').fetchone()
            if prev.get('model') and prev['model']!=m.get('model'):raise ValueError('immutable model')
            if locked and (prev.get('publishedAt')!=m.get('publishedAt') or prev['teams']!=m['teams']):raise ValueError('scouting snapshot locked')
            if locked or has_entries:
                for k in ('id','season','state','source','lockAt'):
                    if prev.get(k)!=m.get(k): raise ValueError('immutable tournament field: '+k)
                if (locked or prev.get('model')) and prev.get('model')!=m.get('model'): raise ValueError('immutable model')
                if [(t['id'],t['seed'],t['code']) for t in prev['teams']]!=[(t['id'],t['seed'],t['code']) for t in m['teams']]: raise ValueError('immutable field')
                if any(m.get('fixtures',{}).get(g)!=v for g,v in prev.get('fixtures',{}).items()): raise ValueError('fixture mapping immutable')
        elif now>=instant(m['lockAt']): raise ValueError('cannot first publish after lock')
        if m.get('model') and instant(m['model']['asOf'])>=instant(m['lockAt']):raise ValueError('late model')
        if m.get('results') and now<instant(m['lockAt']): raise ValueError('results before lock')
        c.execute('INSERT INTO tournament VALUES (?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',(m['id'],dump(m)))

def load(c):
    r=c.execute("SELECT payload FROM tournament WHERE id='cfp-2026'").fetchone();return json.loads(r[0]) if r else None

def open_for_entries(m,now):
    if not m or m.get('state')=='projected': return False  # projected brackets are never competition
    return now<instant(m['lockAt']) and not m.get('results')

def public_entry(r,show_picks):
    return {'id':r['id'],'name':r['name'],'picks':json.loads(r['picks']) if show_picks else None}

def new_group(c,m,name,private,now):
    if not open_for_entries(m,now): raise ValueError('entries closed')
    if c.execute('SELECT COUNT(*) FROM groups WHERE tournament=?',(m['id'],)).fetchone()[0]>=10000:raise ValueError('group capacity reached')
    gid=secrets.token_urlsafe(24);c.execute('INSERT INTO groups VALUES (?,?,?,?)',(gid,name,int(private),m['id']));return {'id':gid,'name':name,'private':private}

def submit(c,m,name,picks,group,request_id,now):
    if not m: raise ValueError('field unavailable')
    d=draw(m['teams']);validate(d,picks,True)
    prior=c.execute('SELECT * FROM entries WHERE request_id=?',(request_id,)).fetchone()
    if prior:
        if (prior['name'],prior['picks'],prior['group_id'])!=(name,dump(picks),group): raise ValueError('request ID reused')
        return {'id':prior['id']}
    if not open_for_entries(m,now): raise ValueError('entries closed')
    if group and not c.execute('SELECT 1 FROM groups WHERE id=? AND tournament=?',(group,m['id'])).fetchone(): raise ValueError('unknown group')
    eid=secrets.token_urlsafe(24);c.execute('INSERT INTO entries VALUES (?,?,?,?,?,?,?)',(eid,m['id'],group,name,dump(picks),now.isoformat(),request_id));return {'id':eid}
