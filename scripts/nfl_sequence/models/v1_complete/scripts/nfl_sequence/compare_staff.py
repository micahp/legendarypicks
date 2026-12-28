"""Replay identical GP exhibition inputs with original LP policy vs coaching week."""
import json
import subprocess
import sys
import random
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import autonomous_game as ag


def ordinary(team, index, s, seed, profile):
    # Reuse actual LP functions without constructing a production ratings session.
    src = object.__new__(ag.AutonomousGameExecution)
    src.seed = seed
    src.team_by_side = {'A': team}
    src._play_prior_cache = {team: {'pass_rate': profile['pass_pct'] / 100}}
    src.current_score_diff = s['margin']
    why = ''
    if s['down'] == 4:
        opt, decision = src._select_fourth_down(s, 'A', index)
        why = f"Fourth down, seeded choice over expected points {decision['candidate_expected_points']}. "
        if opt in ('field_goal', 'punt'):
            return dict(kind='fg' if opt == 'field_goal' else opt, oc=why + opt,
                        dc='Receive the kick with the standard special teams unit.')
    family = src._choose_family(s, 'A', index, {'supported_families': ['run', 'pass']})
    concept = 'inside_zone' if family == 'run' else 'slant_flat'
    base = profile['pass_pct']/100
    adjustment = .02 if s['down']==1 else min(.25,max(-.1,(s['togo']-5)*.035)) if s['down']==3 else 0
    threshold = min(.95,max(.05,base+adjustment))
    draw = random.Random(src._decision_seed(index,'play_family')).random()
    return dict(ordinary=True,kind=family, attack=dict(concept=concept, side='right', tag='base'),
                defense=dict(shell='man', help=None),
                oc=why + f"Draw {draw:.3f} vs {threshold:.3f} pass threshold ({profile['pass_pct']}% prior). Fixed {concept}.",
                dc='Fixed nickel Cover 1, four rushers. No independent defensive decision.')


def play(root, seed, coached):
    from coaching_week import Week, fixture
    source = fixture()
    with subprocess.Popen(['node', str(root / 'test/staff-game.mjs'), str(seed)], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        start = json.loads(p.stdout.readline())
        book = Week(source, start['catalog']) if coached else None
        s = start['state']
        log = []
        while s['period'] != 'Final':
            t, k = s['team'], s['pending']
            if book:
                d = book.decide(s)
            elif k and k != 'two':
                d = dict(kind=k, oc='Standard ' + k + ' unit.', dc='Standard return or kick defense.')
            else:
                d = ordinary(t, s['index'], s, seed, source['teams'][t])
            print(json.dumps(d), file=p.stdin, flush=True)
            line = p.stdout.readline()
            if not line:
                raise RuntimeError((s, d))
            out = json.loads(line)
            if book:
                book.observe(s, d, out['outcome'])
            log.append(dict(before=s, decision=d, outcome=out['outcome']))
            s = out['state']
        p.stdin.close()
        if p.wait():
            raise RuntimeError('engine failed')
    return dict(week=book.plans if book else {}, memory=book.live if book else {}, log=log, final=s, seed=seed,
                fixture=source, reducer='GP exhibition', arm='week' if coached else 'ordinary')


def replay_coverages(root, game, event_index):
    """Hold the physical prefix and next offensive call fixed. Change one coverage only."""
    if game['arm'] != 'week':
        raise ValueError('use a coached game')
    replay = {}
    original = game['log'][event_index]['decision']['defense']
    for shell in dict.fromkeys((original['shell'], 'man','zone')):
        with subprocess.Popen(['node',str(root/'test/staff-game.mjs'),str(game['seed'])],
                              text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            current=json.loads(proc.stdout.readline())['state']
            for i,row in enumerate(game['log'][:event_index+1]):
                if current != row['before']:
                    raise ValueError(f'replay state divergence at {i}')
                choice=dict(row['decision'])
                if i==event_index and shell!=original['shell']:
                    choice['defense']=dict(shell=shell,help=None)
                print(json.dumps(choice),file=proc.stdin,flush=True)
                out=json.loads(proc.stdout.readline())
                current=out['state']
                if (i<event_index or shell==original['shell']) and out['outcome']!=row['outcome']:
                    raise ValueError(f'replay event divergence at {i}')
            replay[shell]=out['outcome']
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError('replay failed')
    return replay


if __name__ == '__main__':
    if sys.argv[2]=='replay':
        result=replay_coverages(Path(sys.argv[1]),json.loads(Path(sys.argv[3]).read_text()),int(sys.argv[4]))
    elif sys.argv[2] in ('week','ordinary'):
        result=play(Path(sys.argv[1]),300001,sys.argv[2]=='week')
    else:
        raise SystemExit('expected ordinary, week or replay')
    print(json.dumps(result, sort_keys=True))
