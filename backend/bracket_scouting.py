"""Opponent-independent, cutoff-safe scouting from LP's paired team box scores."""
from __future__ import annotations
import json, sqlite3, math
from contextlib import closing
from pathlib import Path
from statistics import mean
from bracket_challenge import instant


def capture(db,team,season,as_of):
    cutoff=instant(as_of); code=team['code']
    with closing(sqlite3.connect('file:'+str(Path(db).resolve())+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row
        rows=c.execute('''SELECT r.game_id,r.game_date,r.opponent,r.score_for,r.score_against,
          s.stats,s.captured_at,o.stats opponent_stats,o.captured_at opponent_capture
          FROM team_game_results r JOIN team_game_results q ON q.league=r.league AND q.game_id=r.game_id AND q.team=r.opponent AND q.opponent=r.team AND q.score_for=r.score_against AND q.score_against=r.score_for
          JOIN team_game_stats s ON s.league=r.league AND s.game_id=r.game_id AND s.team_abbrev=r.team
          JOIN team_game_stats o ON o.league=q.league AND o.game_id=q.game_id AND o.team_abbrev=q.team
          WHERE r.league='ncaaf' AND r.season=? AND q.season=? AND r.team=? AND r.game_date<? ORDER BY r.game_date,r.game_id''',(season,season,code,cutoff.date().isoformat())).fetchall()
    data=[]
    for row in rows:
        r=dict(row)
        try:
            # SQLite timestamps from ingest may be naive UTC. Do not assume zone.
            if any(instant(r[k])>cutoff for k in ('captured_at','opponent_capture')):continue
            r['stats']=json.loads(r['stats']);r['opponent_stats']=json.loads(r['opponent_stats'])
            if not isinstance(r['stats'],dict) or not isinstance(r['opponent_stats'],dict):continue
        except (ValueError,TypeError,AttributeError):continue
        if r['score_for']==r['score_against']:continue
        data.append(r)
    if not data:return {}
    facts={};ids=[r['game_id'] for r in data]
    def put(k,v,rs=data):
        facts[k]={'value':v,'asOf':as_of,'source':'LP team_game_results + team_game_stats','gameIds':[r['game_id'] for r in rs],'sample':len(rs),'season':season}
    wins=sum(r['score_for']>r['score_against'] for r in data)
    put('gameResults',[{'gameId':r['game_id'],'date':r['game_date'],'opponentCode':r['opponent'],'pointsFor':r['score_for'],'pointsAgainst':r['score_against']} for r in data]);put('record',f'{wins}-{len(data)-wins}');put('pointsFor',mean(r['score_for'] for r in data));put('pointsAgainst',mean(r['score_against'] for r in data));put('games',len(data))
    for side,keys in [('stats',{'rushing_yards':'rushYards','net_passing_yards':'passYards','total_yards':'totalYards','turnovers':'turnovers'}),('opponent_stats',{'rushing_yards':'oppRushYards','net_passing_yards':'oppPassYards','total_yards':'oppTotalYards','turnovers':'takeaways'})]:
        for key,out in keys.items():
            if all(type(r[side].get(key)) in (int,float) and math.isfinite(r[side][key]) for r in data):put(out,mean(r[side][key] for r in data))
    last=data[-min(5,len(data)):];lw=sum(r['score_for']>r['score_against'] for r in last)
    put('recentRecord',f'{lw}-{len(last)-lw}',last);put('recentMargin',mean(r['score_for']-r['score_against'] for r in last),last)
    put('closeRecord',f"{sum(r['score_for']>r['score_against'] for r in data if abs(r['score_for']-r['score_against'])<=8)}-{sum(r['score_for']<r['score_against'] for r in data if abs(r['score_for']-r['score_against'])<=8)}",[r for r in data if abs(r['score_for']-r['score_against'])<=8])
    return facts


def drive_evidence(rows, team_id, game_ids, as_of, source):
    """Reuse LP per-game drive metrics; only attach a full matching game cohort.

    `rows` are output from fbs_phase3_features_c.team_game_table_c. Rates are
    explicitly means of game rates, not pooled play/drive percentages.
    """
    expected=set(map(str,game_ids));selected=[r for r in rows if str(r['game_id']) in expected and str(r['pos_team'])==str(team_id)]
    if not expected or len(selected)!=len(expected) or {str(r['game_id']) for r in selected}!=expected:return {}
    out={}
    for col,key in [('off_points_per_drive','offPointsPerDrive'),('def_points_per_drive','defPointsPerDrive'),('off_third_down_rate','offThirdDownRate'),('def_third_down_rate','defThirdDownRate'),('off_rz_td_rate','offRedZoneRate'),('def_rz_td_rate','defRedZoneRate'),('off_explosive_drive_rate','offExplosiveDriveRate'),('def_explosive_drive_rate','defExplosiveDriveRate')]:
        values=[r.get(col) for r in selected]
        if all(type(v) in (int,float) and math.isfinite(v) for v in values):out[key]={'value':mean(values),'asOf':as_of,'source':source,'gameIds':sorted(expected),'sample':len(expected),'aggregation':'mean of per-game rates'}
    return out
