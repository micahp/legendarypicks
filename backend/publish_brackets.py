"""Explicit operator-only publication; no upstream fetch in API request path."""
import argparse,json,hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import bracket_challenge as bc
from bracket_scouting import capture,drive_evidence

def refresh_results(manifest,sports_db):
    d=bc.draw(manifest['teams']); teams={t['id']:t['code'] for t in manifest['teams']};new={}; scores={}
    with closing(sqlite3.connect('file:'+str(Path(sports_db).resolve())+'?mode=ro',uri=True)) as c:
        for g,_,slots in d:
            game=manifest.get('fixtures',{}).get(g)
            if not game:continue
            a,b=bc.pair(slots,new)
            if not a or not b:continue
            rows=c.execute("SELECT payload FROM scoreboard_snapshots WHERE league='ncaaf' AND game_id=? ORDER BY fetched_at DESC LIMIT 1",(game,)).fetchone()
            if not rows:continue
            raw=json.loads(rows[0]);h=raw.get('home') or {};v=raw.get('away') or {}
            if raw.get('completed') is not True or raw.get('state')!='post' or not str(raw.get('status','')).lower().startswith('final'):continue
            if raw.get('season_type')!=3:raise ValueError('non-postseason game '+g)
            # LP normalized scoreboard has abbreviation, not provider team ID.
            # Use the reviewed manifest's canonical-code crosswalk; reject mismatches.
            by_code={code:tid for tid,code in teams.items()}
            hi=by_code.get(h.get('abbrev'));vi=by_code.get(v.get('abbrev'))
            if {hi,vi}!={a,b}:raise ValueError('scoreboard identity mismatch '+g)
            hs,vs=h.get('score'),v.get('score')
            if any(type(x) not in (int,str) or not str(x).isdigit() for x in (hs,vs)):raise ValueError('invalid final '+g)
            hs,vs=int(hs),int(vs)
            if hs==vs:raise ValueError('invalid final '+g)
            new[g]=hi if hs>vs else vi
            scores[g]={hi:hs,vi:vs}
    # Missing source is not a reversal. Explicit publish for adjudicated corrections.
    if set(manifest.get('results',{}))-set(new):raise ValueError('previous final missing from new capture')
    manifest['results']=new;manifest['finalScores']=scores;return manifest

def main():
    p=argparse.ArgumentParser();p.add_argument('--db',required=True);p.add_argument('--init',action='store_true');p.add_argument('--manifest');p.add_argument('--sports-db');p.add_argument('--refresh-results',action='store_true');p.add_argument('--drive-receipt');p.add_argument('--projected',action='store_true');a=p.parse_args()
    if a.init:bc.init_db(a.db)
    if a.projected:
        if not a.manifest: p.error('--manifest required')
        m=json.loads(Path(a.manifest).read_text());bc.validate_projected_manifest(m)
        if a.sports_db:
            # Current season only. Reviewed historical facts remain explicitly
            # historical and are never used as current-season capsule evidence.
            for t in m['teams']:
                t['facts']={**capture(a.sports_db,t,m['season'],m['publishedAt']),**{k:v for k,v in t.get('facts',{}).items() if v.get('season')==m['season']}}
        m['factsSeason']=m['season'] if a.sports_db else m.get('factsSeason',m['season'])
        bc.publish_projected(a.db,m);return
    if a.manifest:
        m=json.loads(Path(a.manifest).read_text());bc.validate_manifest(m)
        if a.sports_db and not a.refresh_results:
            for t in m['teams']:t['facts']={**capture(a.sports_db,t,m['season'],m['publishedAt']),**t.get('facts',{})}
        if a.drive_receipt:
            receipt=json.loads(Path(a.drive_receipt).read_text());capture_at=receipt['capturedAt'];path=Path(receipt['path'])
            if bc.instant(capture_at)>bc.instant(m['publishedAt']):raise ValueError('drive evidence after cutoff')
            if path.name!=f"play_by_play_{m['season']}.parquet":raise ValueError('wrong drive archive season')
            with path.open('rb') as h:
                if hashlib.file_digest(h,'sha256').hexdigest()!=receipt['sha256']:raise ValueError('drive archive hash mismatch')
            import pyarrow.parquet as pq
            import fbs_phase3_features_c as features
            raw=pq.read_table(path,columns=features.ALLOWED_C).to_pandas()
            game_ids={str(g) for t in m['teams'] for g in t.get('facts',{}).get('games',{}).get('gameIds',[])}
            raw=raw[raw['game_id'].astype(str).isin(game_ids)].copy()
            if not raw.empty:
                raw['season']=m['season'];rows=features.team_game_table_c(features.drive_table(raw)).to_dict('records')
                for t in m['teams']:
                    facts=t.setdefault('facts',{});ids=facts.get('games',{}).get('gameIds',[])
                    facts.update({k:{**v,'season':m['season']} for k,v in drive_evidence(rows,t['id'],ids,capture_at,'LP FBS drive features / '+receipt['sha256']).items()})
        bc.publish(a.db,m)
    if a.refresh_results:
        if not a.sports_db: p.error('--sports-db required')
        with closing(bc.connect(a.db)) as c:m=bc.load(c)
        if not m:raise ValueError('field unavailable')
        bc.publish(a.db,refresh_results(m,a.sports_db))
if __name__=='__main__':main()
