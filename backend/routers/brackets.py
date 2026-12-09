"""Public reads; explicitly enabled anonymous, immutable contest entries only."""
import os
import sqlite3
from contextlib import contextmanager,closing
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StrictStr
import bracket_challenge as bc
router=APIRouter(prefix='/api/brackets/cfp-2026')

@contextmanager
def db(write=False):
    path=os.environ.get('LP_BRACKETS_DB')
    if not path: raise HTTPException(503,'Bracket store not configured')
    if write and os.environ.get('LP_BRACKETS_ANONYMOUS_WRITES')!='1': raise HTTPException(503,'Anonymous entries not enabled')
    try:
        with closing(bc.connect(path)) as c, c:
            if write: c.execute('BEGIN IMMEDIATE')
            yield c
    except ValueError as e: raise HTTPException(400,str(e)) from e
    except sqlite3.Error as e: raise HTTPException(503,'Bracket store unavailable') from e

class Group(BaseModel):
    name: StrictStr=Field(min_length=1,max_length=60)
    private: bool=True
class Entry(BaseModel):
    name: StrictStr=Field(min_length=1,max_length=40)
    picks: dict[str,StrictStr]=Field(max_length=11)
    group: StrictStr|None=Field(default=None,max_length=80)
    requestId: StrictStr=Field(min_length=32,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')

def clean(s):
    s=s.strip()
    if not s or any(ord(c)<32 for c in s) or s.casefold()=='legendary picks model': raise ValueError('invalid display name')
    return s

@router.get('')
def tournament(response:Response):
    response.headers['Cache-Control']='no-store'
    with db() as c:
        m=bc.load(c)
        if m:
            public={**m}
            if m.get('model'): public['model']={k:v for k,v in m['model'].items() if k!='archiveReceipt'}
            return {**public,'projectedAvailable':bc.load_projected(c) is not None,'writesEnabled':os.environ.get('LP_BRACKETS_ANONYMOUS_WRITES')=='1','entriesOpen':bool(bc.open_for_entries(m,bc.utcnow()))}
        p=bc.load_projected(c)
        if p:return {**p,'writesEnabled':False,'entriesOpen':False}
        return {'state':'awaiting_field','writesEnabled':False}

@router.get('/projected')
def projected(response:Response):
    response.headers['Cache-Control']='no-store'
    with db() as c:
        p=bc.load_projected(c)
        if not p:raise HTTPException(404,'No projected bracket published')
        return {**p,'writesEnabled':False,'entriesOpen':False}

@router.get('/groups')
def groups():
    with db() as c:return [dict(r) for r in c.execute('SELECT id,name FROM groups WHERE private=0 ORDER BY name LIMIT 100')]

@router.post('/groups',status_code=201)
def create_group(body:Group):
    with db(True) as c:return bc.new_group(c,bc.load(c),clean(body.name),body.private,bc.utcnow())

@router.post('/entries',status_code=201)
def enter(body:Entry):
    with db(True) as c:return bc.submit(c,bc.load(c),clean(body.name),body.picks,body.group,body.requestId,bc.utcnow())

@router.get('/leaderboard')
def leaderboard(response:Response,group:str|None=None,entry:str|None=None):
    response.headers['Cache-Control']='no-store'
    with db() as c:
        m=bc.load(c)
        if not m:raise HTTPException(404,'Official field unavailable; leaderboards open with competition')
        if m.get('state')!='official':raise HTTPException(404,'Projected brackets are not competition entries')
        if group:
            g=c.execute('SELECT * FROM groups WHERE id=? AND tournament=?',(group,m['id'])).fetchone()
            if not g:raise HTTPException(404,'Group unavailable')
            group_info={'id':g['id'],'name':g['name'],'private':bool(g['private'])}
        else: group_info=None
        rows=c.execute('SELECT * FROM entries WHERE tournament=? AND group_id IS ? ORDER BY created,id',(m['id'],group)).fetchall()
        locked=not bc.open_for_entries(m,bc.utcnow());results=m.get('results',{});d=bc.draw(m['teams']);model=m.get('model')
        data=[bc.public_entry(r,True) for r in rows]
        if model:data.append({'id':'model','name':'Legendary Picks model','picks':bc.model_picks(d,model['probabilities'])})
        standings=[{**e,**bc.grade(d,e['picks'],results)} for e in data]
        standings.sort(key=lambda e:(-e['score'],e['id']))
        for e in standings:
            e['rank']=1+sum(x['score']>e['score'] for x in standings)
            if not locked:e['picks']=None
        # All entries are scored; path calculation is deliberately bounded, never sample competitors.
        analysis=None;reason=None
        if entry and locked:
            if not any(e['id']==entry for e in data):raise HTTPException(404,'Entry not found in pool')
            if len(data)>200:reason='Pool exceeds exact interactive analysis limit (200 entries)'
            else:analysis=bc.paths(d,data,results,model['probabilities'] if model else None)['entries'][entry]
        humans=[e for e in standings if e['id']!='model']
        return {'group':group_info,'locked':locked,'standings':standings,'perfectCount':sum(e['perfect'] for e in humans) if locked else None,'entryCount':len(humans),'path':analysis,'pathUnavailable':reason,'probabilityBasis':'frozen model' if model else 'equal outcomes, not a forecast'}
