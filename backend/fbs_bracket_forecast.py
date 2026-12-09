"""Offline adapter to existing certified FBS G2h, not a new model.

Run only on authorized, cutoff-valid archive and canonical runtime. Scenario IDs are
never written into the FBS scheduled-game forecast store. No post-lock refresh.
"""
import argparse,hashlib,json
from pathlib import Path
import bracket_challenge as bc

def candidates(manifest):
    d=bc.draw(manifest['teams']);by={t['id']:t for t in manifest['teams']}; unique={}
    for p,_ in bc.possibilities(d,{}):
        for g,r,s in d:
            a,b=bc.pair(s,p);key='|'.join((g,a,b))
            unique[key]={'game_id':'bracket-scenario-'+key,'season':manifest['season'],'season_type':3,'kickoff_utc':manifest['slotKickoffs'][g], 'home_team_id':a,'away_team_id':b,'home_team':by[a]['name'],'away_team':by[b]['name'],'neutral_site':r>0,'week':None}
    return unique

def main():
    p=argparse.ArgumentParser();p.add_argument('--manifest',required=True);p.add_argument('--model-db',required=True);p.add_argument('--output',required=True);p.add_argument('--archive-receipt',required=True);a=p.parse_args()
    # Require operator-supplied archive receipt with source cutoff and immutable inputs.
    m=json.loads(Path(a.manifest).read_text());bc.validate_manifest(m);now=bc.utcnow()
    if now>=bc.instant(m['lockAt']):raise ValueError('tournament locked')
    receipt=json.loads(Path(a.archive_receipt).read_text());archive_at=bc.instant(receipt['capturedAt'])
    if archive_at>now or archive_at.date()!=now.date():raise ValueError('archive receipt is not current')
    for f,digest in receipt['files'].items():
        with open(f,'rb') as h:
            if hashlib.file_digest(h,'sha256').hexdigest()!=digest:raise ValueError('archive hash mismatch '+f)
    if not receipt['files']:raise ValueError('empty archive receipt')
    import pandas as pd
    import fbs_model_runner as runner
    import fbs_model_service as service
    ok,reason=runner.parity_certified(a.model_db)
    if not ok:raise ValueError(reason)
    unique=candidates(m);slate=pd.DataFrame(unique.values());slate['kickoff_utc']=pd.to_datetime(slate['kickoff_utc'],utc=True)
    if (slate['kickoff_utc']<=pd.Timestamp(now)).any():raise ValueError('past scenario kickoff')
    frame,team_games=service.build_frame(return_team_games=True)
    # Same-day history lacks complete ordering in the current date-based runner.
    # Fail instead of leaking a result from after the archive's cutoff.
    if (frame.loc[frame['y'].notna(),'utc_date']>=pd.Timestamp(now.date())).any():raise ValueError('same-day or future completed history; review archive')
    scored=runner.g2_for_slate(frame,slate).merge(runner.slate_features(team_games,frame,slate,now),on='game_id',how='inner')
    if len(scored)!=len(unique) or scored['game_id'].nunique()!=len(unique):raise ValueError('incomplete scenario coverage')
    if scored[runner.FEATURES_C].isna().any().any() or scored[['home_no_history','away_no_history','home_prior_season_only','away_prior_season_only']].any().any():raise ValueError('incomplete current-season drive features')
    state=service.fit(frame,now)
    if runner.g2h_effect_gaps(state,scored):raise ValueError('unfitted hierarchy effects')
    pred=service.predict(frame,state,scored);probs={str(r.game_id).removeprefix('bracket-scenario-'):float(r.p_g2h) for r in pred.itertuples()}
    finished=bc.utcnow()
    if finished>=bc.instant(m['lockAt']):raise ValueError('finished after tournament lock')
    m['publishedAt']=finished.isoformat();m['model']={'id':'g2h','source':'LP certified FBS hierarchical model; frozen tournament scenario forecasts','artifact':hashlib.sha256(bc.dump({'probs':probs,'receipt':receipt,'modelCode':runner.code_fingerprint()}).encode()).hexdigest(),'asOf':finished.isoformat(),'probabilities':probs,'archiveReceipt':receipt,'modelCode':runner.code_fingerprint(),'trainingGames':state['train_games'],'fittedThrough':str(state['train_last_date']),'parity':reason}
    bc.validate_manifest(m)
    with open(a.output,'x') as f:json.dump(m,f,indent=2)
if __name__=='__main__':main()
