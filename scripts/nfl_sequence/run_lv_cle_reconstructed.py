"""Reconstructed public archive replay; isolated research admission only."""
import hashlib, json, os, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'scripts/nfl_sequence'),str(ROOT),str(ROOT/'backend')]
import gridiron_bridge as bridge
import simulate_autonomous_gridiron as launcher

ORDINARY='2e8b5a5c1ca52d3c2760295f9825272bbb1c5b19'
REGRESSED='ae6c8d401b5d7939f093b667bd773a35a8775023'
CANDIDATE='028be57e06150fc14b31bbc2a8797853b055a206'
BLOBS={'CLE':'528a217ebdf54060d34e8f83fa82d73f1ab370b4','LV':'e86070f2b02d5819dbda4dcd5cddd729cbe9e348'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(root,*args):return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
def main():
    out,ordinary,engine=map(Path,sys.argv[1:4]);arm=sys.argv[4]
    if git(ordinary,'rev-parse','HEAD')!=ORDINARY:raise ValueError('prior source checkout mismatch')
    expected={'ordinary':ORDINARY,'qb-change':REGRESSED,'thp':CANDIDATE,'thp-qb':CANDIDATE}[arm]
    if git(engine,'rev-parse','HEAD')!=expected:raise ValueError('engine mismatch')
    if git(engine,'status','--porcelain','--','engine'):raise ValueError('dirty engine')
    rows=[];profiles=ordinary/'data/playbooks'
    for team,blob in sorted(BLOBS.items()):
        p=profiles/(team+'-2025.json')
        if git(ordinary,'hash-object',str(p.resolve()))!=blob:raise ValueError('prior profile blob mismatch '+team)
        value=json.loads(p.read_text())
        if value.get('team_id')!=team or int(value.get('season',-1))!=2025:raise ValueError('prior profile identity mismatch')
        rate=value['offense']['profile']['run_pass']['categories']['pass']['rate']
        if not isinstance(rate,(float,int)) or not 0<=rate<=1:raise ValueError('prior rate invalid')
        rows.append({'team':team,'season':2025,'output':p.name,'output_sha256':sha(p),'git_blob':blob,'pass_rate':rate})
    manifest={'schema_version':'retrospective-public-two-team-profile-manifest-v1','source_commit':ORDINARY,'original_manifest_sha256':'220af2a590b2e7ddf5c28a32977aadd4d5a5e6e128ca8392da8bac37ef0917ac','team_seasons':rows}
    mp=out/'reconstructed-playbook-manifest.json';mp.write_text(json.dumps(manifest,sort_keys=True,separators=(',',':'))+'\n')
    # Only in this research process, after strict source-blob verification.
    bridge.PLAYBOOK_MANIFEST_SHA256=sha(mp)
    os.environ.pop('GRIDIRON_THROW_POWER',None);os.environ.pop('GRIDIRON_QB_ATTRIBUTES',None)
    if arm in ('thp','thp-qb'):
        os.environ['GRIDIRON_THROW_POWER']='thp-v1'
        if arm=='thp-qb':os.environ['GRIDIRON_QB_ATTRIBUTES']='qb-attributes-v1'
    else:bridge.ENGINE_COMMIT=expected
    sources={name:sha(out/name) for name in ('snapshot.json','ratings.json','participation.json','snap-counts.json','reference.db','source-manifest.json')}
    assert sources['reference.db']=='7d16e625089597eaf45c0ef3038426b52c0207b2bc2188fb5a89e73415964924'
    assert sources['participation.json']=='23786a4a762953b0b666e480ded5603a0af24899c0c3ee2f06004cba0ba3842e'
    print('RECONSTRUCTED_INPUTS',json.dumps({'arm':arm,'engine':expected,'manifest_sha256':sha(mp),'profiles':rows,'input_hashes':sources,'original_host_parity':False}),flush=True)
    path=out/(arm+'.json')
    args=['--snapshot',str(out/'snapshot.json'),'--game-id','2026_12_LV_CLE','--db',str(out/'reference.db'),
      '--participation-field',str(out/'participation.json'),'--participation-sha256',sources['participation.json'],
      '--participation-snap-counts',str(out/'snap-counts.json'),'--participation-snap-counts-sha256',sources['snap-counts.json'],
      '--playbook-dir',str(profiles),'--playbook-manifest',str(mp),'--rating-profile',str(out/'ratings.json'),
      '--engine-root',str(engine),'--seed','300025','--games','1','--no-exact-legal-placement','--allow-unverified-snapshot','--output',str(path)]
    code=launcher.main(args)
    if not path.is_file():raise ValueError('missing game record')
    p=json.loads(path.read_text())
    print('GAME_RESULT '+json.dumps({'arm':arm,'summary':p['summary'],'accepted':p['accepted'],'validation_error':p.get('validation_error'),'score_quality':p.get('score_quality'),'input_hashes':sources,'engine':expected,'launcher_exit':code}),flush=True)
    return code
if __name__=='__main__':raise SystemExit(main())
