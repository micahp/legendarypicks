"""Independent public archive reconstruction; never an exact host replay.
No synthetic players, fake timestamps, or relaxed structural/score checks."""
import csv, gzip, hashlib, json, os, sqlite3, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/nfl_sequence'),str(ROOT/'scripts'),str(ROOT/'backend'),str(ROOT)]
import pregame_snapshot as ps
import roster_preflight as rp
import snap_update
import team_codes
import gridiron_bridge as bridge
from scripts import nfl_team_codes
from ingest_nfl_pbp_logs import _PLAY_COLS
GAME='2026_12_LV_CLE'
CUTOFF='2026-11-28T12:00:00Z'
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def dump(p,x): Path(p).write_text(json.dumps(x,sort_keys=True,allow_nan=False)+'\n')
def records(df): return df.astype(object).where(df.notna(),None).to_dict('records')
def dbteam(x): return team_codes.normalize('nfl',str(x))
def main():
    out,engine,dev=map(Path,sys.argv[1:])
    raw=out/'raw'; raw.mkdir(parents=True,exist_ok=True)
    manifest=json.loads((ROOT/'docs/research/lv-cle-public-archive-assets-2026-11-28.json').read_text())
    for item in manifest:
        p=raw/item['name']
        if not p.exists():
            subprocess.run(['curl','-fL','--retry','2','--max-time','120','-o',str(p),item['url']],check=True)
        if sha(p)!=item['sha256']: raise ValueError('archive hash mismatch '+item['name'])
    print('ARCHIVE_ASSETS_VERIFIED',len(manifest),flush=True)
    dump(out/'source-manifest.json',{'class':'retrospective_public_reconstruction','cutoff':CUTOFF,'assets':manifest,'original_host_hash_parity':False})
    # RDS is the publisher's historical release format. Use base R, not a
    # different Python environment. Convert only the pinned source files.
    subprocess.run(['Rscript','-e','a<-commandArgs(TRUE); for (f in a) { x<-readRDS(f); o<-sub("\\\\.rds$",".csv",f); write.csv(x,o,row.names=FALSE,na="") }',*[str(raw/a['name']) for a in manifest]],check=True)
    games=pd.read_csv(raw/'games.csv',low_memory=False)
    game=games[games.game_id==GAME]
    if len(game)!=1: raise ValueError('archive schedule missing or ambiguous')
    g=records(game)[0];kickoff=datetime.fromisoformat(g['gameday']+'T'+g['gametime']).replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
    cutoff=ps.parse_as_of(CUTOFF)
    if cutoff>=kickoff: raise ValueError('archive cutoff after kickoff')
    print('ARCHIVE_GAME',GAME,kickoff.isoformat(),flush=True)
    depth=pd.read_csv(raw/'depth_charts_2026.csv',low_memory=False)
    roster=pd.read_csv(raw/'roster_weekly_2026.csv',low_memory=False)
    injury=pd.read_csv(raw/'injuries_2026.csv',low_memory=False)
    players=pd.read_csv(raw/'players.csv',low_memory=False)
    # Preserve source IDs. No result, postgame roster, or week 12 player
    # performance is used to build ratings/snap usage.
    rosters={}; ids=set()
    depth['stamp']=pd.to_datetime(depth['dt'],utc=True)
    for side in ('home','away'):
        team=g[side+'_team']
        selected=depth[(depth.team==team)&(depth.stamp<=cutoff)&depth.gsis_id.notna()&depth.pos_rank.notna()]
        stamp=selected.stamp.max()
        selected=selected[selected.stamp==stamp]
        if selected.empty: raise ValueError('no archived depth chart '+team)
        selected=selected.drop_duplicates(['gsis_id','pos_abb','pos_rank'])
        rows=[{'player_id':x['gsis_id'],'gsis_id':x['gsis_id'],'player_name':x['player_name'],'team':dbteam(team),'pos_abb':x['pos_abb'],'pos_rank':int(x['pos_rank']),'snapshot_at':stamp.isoformat(),'source':'nflverse_archive'} for x in records(selected)]
        ir=injury[(injury.team==team)&(injury.week==12)&injury.gsis_id.notna()&injury.report_status.notna()]
        irows=[{'gsis_id':x['gsis_id'],'report_status':x['report_status'],'source':'nflverse_archive'} for x in records(ir)]
        ip=next(x for x in manifest if x['name']=='injuries_2026.rds')
        rosters[side]={'team':dbteam(team),'snapshot_at':stamp.isoformat(),'source':'nflverse_archive','players':rows,'injury_report':{'players':irows,'source_available_utc':ip['published'],'source_timestamp_semantics':'hash_pinned_source_capture','source_sha256':ip['sha256']}}
    snap={'schema':ps.SCHEMA,'as_of':CUTOFF,'evaluation':{'class':'exploratory_replay','verified':False,'unverified_inputs':['public archive reconstruction, not original LP capture']},'roster_snapshot_id':'public-archive:'+ps._canonical_hash(rosters),'schedule':{'game_id':GAME,'season':2026,'week':12,'game_type':'REG','home_team':dbteam(g['home_team']),'away_team':dbteam(g['away_team']),'gameday':g['gameday'],'gametime':g['gametime'],'scheduled_kickoff_utc':kickoff.isoformat().replace('+00:00','Z'),'source':'nflverse_archive','availability_classification':'retrospective_public_reconstruction'},'rosters':rosters,'model_reference':{'play_pool':'2022-2025 regular season archived source','rule_version':'NFL-2026-GAME-STATE-RULES.md','participant_assignment_version':'pregame-role-usage-v1'}}
    rp.attach_membership(snap,records(roster[roster.week==12]),'archive-2026-11-28')
    checks,res=rp.check(snap);print(rp.render('PUBLIC ROSTER PREFLIGHT',checks),flush=True)
    dump(out/'roster-preflight.json',{'checks':checks,'resolved':res})
    if rp.failed(checks): raise ValueError('public archive roster preflight failed')
    rp.apply_exclusions(snap,res);snap['roster_resolution']=res;ps.reseal(snap);dump(out/'snapshot.json',snap)
    # Build a fresh reference DB from real publisher rows. The actual original
    # DB used a wider identity spine; differences remain documented.
    db=out/'reference.db'
    with sqlite3.connect(db) as con:
        hist=games[(games.season>=2022)&(games.season<=2026)&((games.season<2026)|(games.week<12))].copy()
        for c in ['home_team','away_team']: hist[c]=hist[c].map(dbteam)
        hist[['season','week','game_id','gameday','game_type','home_team','away_team','home_score','away_score']].to_sql('nfl_schedule',con,index=False)
        p=players[players.gsis_id.notna()].drop_duplicates('gsis_id').copy()
        p['league']='nfl';p=p.rename(columns={'gsis_id':'nfl_gsis_id','display_name':'name'})
        p['id']=range(1,len(p)+1);p[['id','name','nfl_gsis_id','position','league']].to_sql('players',con,index=False)
        for year in range(2022,2026):
            src=raw/f'play_by_play_{year}.csv';df=pd.read_csv(src,low_memory=False)
            df=df[(df.season_type=='REG')&(df.week<=18)].copy()
            fields=list(dict.fromkeys([*_PLAY_COLS,'fumble_lost','penalty']))
            missing=set(fields)-set(df.columns)
            if missing: raise ValueError('missing published PBP fields '+str(missing))
            for c in ['posteam','defteam','home_team','away_team']: df[c]=df[c].map(lambda x:dbteam(x) if pd.notna(x) else None)
            df[fields].to_sql('nfl_pbp',con,if_exists='append',index=False)
            # Existing participation-table builder needs original publisher
            # team vocabulary; compress the unmodified public source.
            with src.open('rb') as f,gzip.open(raw/f'pbp_{year}.csv.gz','wb') as z:
                import shutil
                shutil.copyfileobj(f,z)
        con.execute('CREATE INDEX idx_rebuild_pbp ON nfl_pbp(game_id,play_id)')
    print('PUBLIC_REFERENCE_DB_BUILT',sha(db),flush=True)
    # Reuse the committed participation builders from frozen dev, not a
    # fabricated lineup table. Parameters are explicit research choices.
    tables=out/'tables';tables.mkdir()
    subprocess.run([sys.executable,str(dev/'scripts/nfl_sequence/participation_tables.py'),'--raw-dir',str(raw),'--out-dir',str(tables),'--report',str(out/'participation-table-report.json'),'--seasons','2022,2023,2024,2025','--skip-usage'],check=True)
    subprocess.run([sys.executable,str(dev/'scripts/nfl_sequence/participation_export.py'),'--tables',str(tables/'scrimmage_participation.csv.gz'),'--raw-dir',str(raw),'--out',str(out/'participation.json'),'--seasons','2022,2023,2024,2025','--decay','0.75','--leave-power','1.5'],check=True)
    for sub,df,name in [('weekly_rosters',roster,'roster_weekly_2026'),('snap_counts',pd.read_csv(raw/'snap_counts_2026.csv',low_memory=False),'snap_counts_2026')]:
        (raw/sub).mkdir(exist_ok=True);df.to_parquet(raw/sub/(name+'.parquet'),index=False)
    counts=snap_update.load_published(raw,2026,raw/'players.csv')
    for key in ('team_snaps','player_snaps','active'): counts[key]=[x for x in counts[key] if x[1]<=11]
    counts['through_week']=11;dump(out/'snap-counts.json',counts)
    # Use the existing GridIron rating estimator on frozen GSIS roster rows.
    # Do not apply a post-cutoff current ESPN roster or infer cognition from THP.
    sys.path.insert(0,str(engine/'pipeline'));import ratings as rt
    rt.RAW=str(raw);rt.SEASON=2026;rt.PREV=2025;rt.GAME_WEEK=12
    cmrows=list(csv.DictReader((raw/'combine.csv').open()))
    cm=rt.CombineModel(cmrows);stats,pos=rt.load_stats();sm=rt.SkillModel(stats,pos)
    byid={x['gsis_id']:x for x in csv.DictReader((raw/'players.csv').open()) if x['gsis_id']}
    comb={x['pfr_id']:x for x in cmrows if x.get('pfr_id')}
    week=roster[roster.week==12];weekly={x['gsis_id']:x for x in records(week) if x['gsis_id']}
    rated={}
    for side in ('home','away'):
        for row in res[side]['players']:
            if not row['official_eligible']: continue
            pid=row['gsis_id'];p=byid[pid];w=weekly[pid]
            weight=rt.num(w.get('weight')) or rt.num(p.get('weight'))
            height=rt.height_in(str(w.get('height') or '')) or rt.height_in(str(p.get('height') or ''))
            if not weight or not height: raise ValueError('missing roster physical measurements '+pid)
            pos=w['position'];s=stats.get(pid);rush=(s.get('def_sacks',0)+.5*s.get('def_qb_hits',0))/s['games'] if s and s.get('games',0)>=4 else None
            c=comb.get(p.get('pfr_id'),{})
            x={'gsis':pid,'name':row['name'],'pos':pos,'group':rt.group_of(pos,weight,rush),'height_in':height,'weight_lb':weight,
               'age':rt.age_from(p.get('birth_date')),'experience':int(rt.num(p.get('years_of_experience')) or 0),'draft_round':int(rt.num(p.get('draft_round')) or 0) or None,'draft_pick':int(rt.num(p.get('draft_pick')) or 0) or None,
               'combine':{d:rt.num(c.get(d)) for d in rt.DRILLS}}
            rated[pid]=rt.rate(x,cm,sm)
    dump(out/'ratings.json',{'meta':{'schema':'gridiron-player-ratings-provenance-v1','season':2026,'through_week':11,'game_id':GAME,'cutoff_utc':CUTOFF,'roster_snapshot_sha256':sha(out/'snapshot.json'),'rating_source_class':'estimated','evidence_source_class':'nfl_derived','reconstruction':'public archive, not original host ratings'},'players':rated})
    # Recover the exact committed playbook artifact, no substitute.
    candidates=[p for p in (engine/'data/playbooks').rglob('*.json') if 'manifest' in p.name and sha(p)==bridge.PLAYBOOK_MANIFEST_SHA256]
    if not candidates: raise ValueError('pinned playbook manifest unavailable')
    candidates=sorted(candidates)  # exact digest matches are byte-identical
    dump(out/'built-inputs.json',{'snapshot':sha(out/'snapshot.json'),'ratings':sha(out/'ratings.json'),'participation':sha(out/'participation.json'),'snap_counts':sha(out/'snap-counts.json'),'db':sha(db),'playbook_manifest':str(candidates[0]),'playbook_manifest_sha256':sha(candidates[0])})
    print('PUBLIC_RECONSTRUCTION_READY',flush=True)
if __name__=='__main__': main()
