"""Opt-in deterministic two-staff research policy. No fixture defaults in live inputs."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json

VERSION = 'staff-v1'
DAYS = 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split()
# Companion looks share an install. These are ordinal fixture priorities, not NFL estimates.
PAIRS = [('inside_zone','slant_flat'), ('power_o','play_action'), ('jet_sweep','mesh'),
         ('pitch','flood'), ('power_o','stick'), ('inside_zone','four_verticals'),
         ('power_o','curls'), ('inside_zone','dagger'), ('pitch','smash'),
         ('jet_sweep','slant_flat'), ('inside_zone','mesh'), ('power_o','slant_flat')]
CUES = {'run','pass','pressure','soft_right','soft_left','noise','improvisation',
        'arm','missed_fit','uncomfortable','short_threat','inactive','limited_line',
        'quick_game','weak_edge','preferred'}


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             allow_nan=False).encode()).hexdigest()


def fixture():
    # Entirely synthetic scout observations on the two GP exhibition profiles.
    teams = {}
    for name, rate, size, cues in [
            ('RSU', 56, 24, ['pressure','pressure','soft_right','short_threat','noise','missed_fit']),
            ('CTU', 62, 12, ['run','run','soft_left','improvisation','limited_line','quick_game'])]:
        teams[name] = dict(pass_pct=rate, script=size, reps=64, aggression=1 if size == 12 else 0,
                           film=[dict(id=str(i), cue=x, event=-10, available=-6) for i,x in enumerate(cues)])
    return dict(version=VERSION, cutoff=0, teams=teams)


def install(team, profile, cutoff, catalog):
    # Days are integer offsets from scheduled kickoff. A missing cue stays unknown.
    if type(cutoff) is not int or cutoff > 0:
        raise ValueError('invalid kickoff cutoff')
    if any(type(row.get(k)) is not int for row in profile.get('film',[]) for k in ('available','event')):
        raise ValueError('expected integer day offsets')
    film = sorted((x for x in profile.get('film', []) if x['available'] <= cutoff),
                  key=lambda x:(x['available'], x['id']))
    if any(not isinstance(x.get('id'),str) or not x['id'] for x in film):
        raise ValueError('missing observation ID')
    if len({x['id'] for x in film}) != len(film):
        raise ValueError('duplicate scouting observation')
    for row in film:
        if row['cue'] not in CUES or row['event'] > row['available']:
            raise ValueError('invalid observation')
    def evidence(day):
        return Counter(x['cue'] for x in film if x['available'] <= day)
    def outs(day):
        return sorted({x['player'] for x in film if x['available'] <= day and x['cue']=='inactive'})
    rate = profile['pass_pct']
    length = profile.get('script', 16)
    budget = profile.get('reps', 54)
    if not (0 <= rate <= 100 and 0 <= length <= 24 and 14 <= budget <= 200):
        raise ValueError('invalid staff parameters')
    chain = []
    def save(**output):
        day = len(chain)
        item = dict(day=DAYS[day], team=team, prior=chain[-1]['hash'] if chain else VERSION,
                    cutoff=min(day-6,cutoff), output=deepcopy(output))
        item['hash'] = digest(item)
        chain.append(item)
    if not all(type(x) is int for x in (rate, length, budget, profile.get('aggression',0))):
        raise ValueError('staff parameters must be integers')
    monday = evidence(-6)
    save(scout=dict(monday), self_review='repair gap fits' if monday['missed_fit'] else 'review base fits',
         unknowns=[key for key in ('pressure','short_threat','arm') if not monday[key]])
    t = evidence(-5)
    side = 'left' if t['soft_left'] > t['soft_right'] else 'right'
    priority = ['inside_zone','slant_flat','power_o','stick']
    if t['pressure']: priority += ['mesh','curls']
    if t['preferred']: priority += ['play_action']
    concepts = list(dict.fromkeys(priority + [x for pair in PAIRS for x in pair]))
    legal = set(catalog['run'] + catalog['pass'])
    menu = [x for x in concepts if x in legal]
    if not set(priority[:4]).issubset(menu):
        raise ValueError('missing required install')
    limit = 'short throws' if t['short_threat'] else 'edge runs' if t['run']>t['pass'] else 'explosives'
    save(attack=side, take_away=limit, candidates=menu, excluded=sorted(set(concepts)-legal),
         contingency='rally and tackle after catch', coverage=catalog['defense'])
    w = evidence(-4)
    # A rep consumes one unit period. No simultaneous use of the scout group.
    reps = Counter()
    def spend(task, n=1):
        if sum(reps.values()) + n <= budget:
            reps[task] += n
            return True
        return False
    for item in ('kick','punt','short','two_minute','backup','base_fit'):
        spend(item)
    for concept in menu[:4]:
        spend(concept,2)
    if w['noise']: spend('silent_count',2)
    if w['missed_fit']: spend('base_fit',2)
    for item in ('man','zone','man_blitz','zone_blitz','double','zero'):
        spend(item)
    for concept in menu[4:]:
        spend(concept,2)
    installed = [x for x in menu if reps[x] >= 2]
    impossible = 'arm' if w['arm'] else 'improvisation' if w['improvisation'] else None
    save(install=installed, practices=dict(reps), budget=budget, unrehearsable=impossible,
         fallback={'arm':'play deep thirds for tips','improvisation':'keep safety help'}.get(impossible))
    th = evidence(-3)
    for tag in ('flat_first','keep_back','switch'):
        spend(tag,2)
    save(checks=[tag for tag in catalog['tags'] if reps[tag]>=2],
         weakness='retain extra protection' if th['limited_line'] else 'preserve outlet',
         late_roles={'QB':'declare tempo','HC':'preserve timeout','OC':'quick outlet',
                     'DC':'protect sticks','ST':'stage field goal unit'},
         situations={'short':'power_o','pressure':'slant_flat','medium':'stick',
                     'goal':'inside_zone','backed_up':'inside_zone','two_minute':'slant_flat'})
    f = evidence(-2)
    draft = []
    for i, pair in enumerate(PAIRS):
        for concept in pair:
            if concept not in installed: continue
            if len(draft) >= length: break
            direction = side if i%2==0 else ('right' if side=='left' else 'left')
            tag = 'base'
            if concept=='slant_flat' and i>0 and reps['flat_first']>=2: tag='flat_first'
            if concept=='mesh' and i>4 and reps['switch']>=2: tag='switch'
            draft.append(dict(concept=concept,side=direction,tag=tag))
    if f['uncomfortable']:
        draft.sort(key=lambda x:x['concept'] in ('four_verticals','dagger'))
    if draft: spend('opener:'+draft[0]['concept'])
    save(shortlist=draft, exact_opener_reps=reps['opener:'+draft[0]['concept']] if draft else 0)
    spend('two_minute')
    spend('backup')
    script = [x for x in draft if not (outs(-1) and x['tag']=='switch')]
    save(script=script, walk_through=dict(reps), inactive=outs(-1),
         backup='remove switches and use base quick game', reviewed='timeout and try assignments')
    unavailable = outs(0)
    script = [x for x in script if not (unavailable and x['tag']=='switch')]
    save(active=script, inactive=unavailable, changes=sorted(set(unavailable)-set(outs(-1))),
         opening='kick deep and cover', return_plan='standard return lanes',
         tempo='silent' if reps['silent_count'] else 'normal')
    return dict(days=chain, team=team, film=digest(film), script=script, install=installed, reps=dict(reps),
                attack=side, limit=limit, cannot=impossible, prior=rate, unavailable=unavailable,
                cues=dict(evidence(0)), aggression=profile.get('aggression',0))


def fourth(s):
    margin, q, clock, distance = s['margin'], s['quarter'], s['clock'], s['yl']+17
    late = q>=4 and clock<=120
    if late and margin < -3:
        return 'go','Three points leave a deficit. Preserve the touchdown path.'
    if late and margin < 0 and distance > 55:
        return 'go','Trailing outside the installed field goal range.'
    if distance <= 55 and ((late and margin<=0) or (q==2 and clock<=10) or s['togo']>1):
        return 'fg',f'{distance}-yard field goal within range, margin {margin}, {clock}s left.'
    if s['togo']<=1 and s['yl']<=58:
        return 'go','One yard or less near midfield or better.'
    return 'punt','Outside preferred kick or conversion situation. Protect field position.'


def rank(scores):
    return sorted(scores, key=lambda name:(-scores[name],name))


class Week:
    def __init__(self, source, catalog):
        if source['version'] != VERSION or catalog['version'] != VERSION or len(source['teams'])!=2:
            raise ValueError('wrong staff contract')
        self.catalog = deepcopy(catalog)
        self.plans = {t:install(t, p, source['cutoff'], catalog) for t,p in sorted(source['teams'].items())}
        self.live = {t:dict(pending=list(range(len(p['script']))), offense=[], defense=[],
                            outs=list(p['unavailable']), adjustments=[], half=False, used=Counter())
                     for t,p in self.plans.items()}
        self.seen = {}
        self.ledger = []
        self.special = []
        self.series_team = None

    def checkpoint(self):
        # JSON round trip, including idempotence keys. No live shared references.
        return json.loads(json.dumps(dict(plans=self.plans, catalog=self.catalog, live=self.live,
                                         series_team=self.series_team, special=self.special, ledger=self.ledger),sort_keys=True))

    @classmethod
    def resume(cls, state):
        obj=cls.__new__(cls)
        vars(obj).update(deepcopy(state))
        for m in obj.live.values():
            m['used']=Counter(m['used'])
        obj.seen={obj.key(r['state']):digest([r['state'],r['decision'],r['observation']])
                  for r in obj.ledger}
        return obj

    @staticmethod
    def key(s):
        return s['index'],s.get('pending'),s.get('attempt',0)

    def series_review(self,team):
        # A new offensive series can use reviewed evidence from the previous drive.
        mem=self.live[team]
        recent=mem['offense'][-6:]
        if not recent: return
        pressure=sum(x['pressure'] for x in recent)
        losses=Counter(x['side'] for x in recent if x['action']=='run' and x['stopped'])
        side=rank(losses)[0] if losses else None
        mem['adjustments'].append(dict(reason='series',through=len(mem['offense']),
            protect=pressure>=2, avoid=side if losses[side]>=2 else None,
            evidence=dict(pressure=pressure,stops=dict(losses))))

    def review(self, s):
        for team, mem in self.live.items():
            if not mem['half'] and s['quarter']>=3:
                mem['half']=True
                off, defense = mem['offense'], mem['defense']
                run = sum(x['action']=='run' for x in defense)
                pressure = sum(x['pressure'] for x in off)
                mem['adjustments'].append(dict(reason='halftime', snaps=len(defense),
                    answer='protect' if pressure*4>len(off) else 'release',
                    priority='fit' if run*2>len(defense) else 'depth'))
                mem['pending'].clear()

    def special_decision(self, team, opponent, kind, yl, index):
        self.special.append(dict(team=team,opponent=opponent,kind=kind,yl=yl,index=index,
            kicking='cover in lanes' if kind=='kickoff' else 'pin return' if kind=='punt' else 'protect operation',
            receiving='contest kick' if kind=='field_goal' else 'secure return behind blockers'))

    def remove(self, team, player):
        mem=self.live[team]
        if player not in mem['outs']:
            mem['outs'].append(player)
            mem['pending']=[i for i in mem['pending'] if self.plans[team]['script'][i]['tag']!='switch']
            mem['adjustments'].append(dict(reason='unavailable',player=player))

    def offense(self, s):
        team=s['team']
        p, mem=self.plans[team],self.live[team]
        recent=mem['offense'][-6:]
        n=len(recent)
        pressure=sum(x['pressure'] for x in recent)
        rush=pressure>=2 or n<3 and p['cues'].get('pressure',0)>0
        half=next((a for a in mem['adjustments'] if a['reason']=='halftime'),{})
        review=next((a for a in reversed(mem['adjustments']) if a['reason']=='series'),{})
        protect=review.get('protect') or p['cues'].get('limited_line') or half.get('answer')=='protect'
        long=s['down']>=3 and s['togo']>=6
        short=s['togo']<=2
        urgent=s['quarter']>=4 and s['margin']<0 and s['clock']<=120
        salt=s['quarter']>=4 and s['margin']>0 and s['clock']<=120
        scripted=not (long or short or urgent or salt or s['down']==4 or s['yl']<=10)
        index=next((i for i in mem['pending'] if scripted and
                    (s['yl']>=20 or p['script'][i]['concept'] not in ('dagger','four_verticals'))),None)
        entry=p['script'][index] if index is not None else None
        counts=Counter(x['concept'] for x in recent)
        passes=sum(x['action']=='pass' for x in recent)
        scores={}
        for c in p['install']:
            run=c in self.catalog['run']
            fit=(50-p['prior'] if run else p['prior']-50)//3
            fit+= (passes*2-n if run else n-passes*2)
            if short and c in ('power_o','inside_zone','stick'): fit+=10
            if urgent or long: fit+=14 if not run else -14
            if salt: fit+=15 if run else -9
            if long and c in ('dagger','flood','curls','mesh'):fit+=6
            if (urgent or rush) and c in ('slant_flat','stick','mesh'):fit+=9
            if c=='play_action' and n>=2 and passes<=n//2:fit+=6
            if s['yl']<=12 and c in ('four_verticals','dagger'):fit-=18
            if s['yl']>=92 and c=='inside_zone':fit+=6
            if mem['outs'] and c in ('stick','slant_flat'):fit+=3
            if p['cues'].get('uncomfortable') and s['down']>=3 and c in ('dagger','four_verticals'):fit-=12
            scores[c]=fit-4*counts[c]+(40 if entry and c==entry['concept'] else 0)
        order=rank(scores)
        c=order[0]
        used=bool(entry and entry['concept']==c)
        side=p['attack']
        if mem['used'][c]%2: side='left' if side=='right' else 'right'
        attack=deepcopy(entry) if used else dict(concept=c,side=side,tag='base')
        why=[f"Opening entry {index+1}" if used else f"Situation {s['down']} and {s['togo']}, {passes} passes in last {n}"]
        if long: why.append('prioritize routes to the sticks')
        if urgent: why.append('preserve clock while trailing')
        if salt: why.append('protect lead')
        if rush: why.append(f'pressure watch ({pressure} recent, scout {p["cues"].get("pressure",0)})')
        if not used and mem['used'][c]%2: why.append('change side on repeat')
        if not used and review.get('avoid')==attack['side'] and c in self.catalog['run']:
            attack['side']='right' if attack['side']=='left' else 'left'
            why.append('two stopped runs on that side in series review')
        if half:
            why.append('halftime order: '+half['answer'])
        if not used and c=='play_action': why.append('pair the run look with a pass')
        if protect and c in ('slant_flat','curls','stick','smash','dagger') and p['reps'].get('keep_back'):
            attack['tag']='keep_back'
            why.append('protect the line, lose RB outlet')
        elif rush and c=='slant_flat' and p['reps'].get('flat_first'):
            attack['tag']='flat_first'
            why.append('check flat first')
        why.append(f'{c} {scores[c]} vs {order[1]} {scores[order[1]]}' +
                   (' (stable ID tie)' if scores[c]==scores[order[1]] else ''))
        return attack, '; '.join(why), scores, index if used else None

    def defense(self, s):
        # Only public state and this defense's observed history, never current offensive intent.
        team=s['opponent']
        p,mem=self.plans[team],self.live[team]
        history=mem['defense'][-6:]
        runs=sum(x['action']=='run' for x in history)
        targets=Counter(x['target'] for x in history if x.get('target'))
        hot=rank(targets)[0] if targets else None
        half=next((a for a in mem['adjustments'] if a['reason']=='halftime'),{})
        short=s['togo']<=3
        deep=s['down']>=3 and s['togo']>=7
        risk=p['aggression']
        repeat=Counter(x['shell'] for x in history[-3:])
        scores=dict(man=5+runs+3*(p['limit']=='short throws')+2*(half.get('priority')=='fit'),
                    zone=6+6*deep+3*(p['cannot']=='arm')+2*(half.get('priority')=='depth'),
                    man_blitz=2+4*short+2*runs+risk,
                    zone_blitz=3+4*(s['down']==3)+risk,
                    zero=7*short+2*risk-9*(p['cannot']=='improvisation')-6*deep)
        # A traveling double must follow a visible identity, never a stale WR number.
        current=s.get('receivers',{slot:slot for slot in ('WR1','WR2','WR3')})
        target_id=hot
        hot=next((slot for slot,pid in current.items() if pid==target_id),None)
        if hot and targets[target_id]>=2:
            scores['double']=5+targets[target_id]*3+2*(s['down']>=3)
        if s.get('motion')=='across' and p['reps'].get('base_fit',0)>1:
            scores['zone']+=5
        scores={k:v-3*repeat[k] for k,v in scores.items()
                if k in self.catalog['defense'] and (k in ('man','zone') or p['reps'].get(k))}
        order=rank(scores)
        shell=order[0]
        reason={'man':'match eligible receivers and keep a deep safety',
                'zone':'protect deep thirds and rally underneath',
                'man_blitz':'bring the strong safety, sacrifice underneath help',
                'zone_blitz':'send the middle linebacker, vacate his short zone',
                'zero':'send both linebackers, no free deep safety',
                'double':f'shift free safety to {hot} after {targets[target_id]} targets, concede deep help'}[shell]
        return dict(shell=shell,help=hot if shell=='double' else None), (
            f"{runs} runs in {len(history)}, priority {p['limit']}. {reason}. "
            f"{shell} {scores[shell]} vs {order[1]} {scores[order[1]]}" +
            (' (stable ID tie)' if scores[shell]==scores[order[1]] else '')),scores

    def decide(self,s):
        self.review(s)
        k=s.get('pending')
        reason=''
        if not k and self.series_team!=s['team']:
            self.series_review(s['team'])
            self.series_team=s['team']
        if k=='xp' and s['quarter']>=4 and s['margin'] in (-2,-5,-10,1,5):
            k='two'
        if not k and s['down']==4:
            k,reason=fourth(s)
        if k in ('punt','fg','xp','kickoff','safety_kick'):
            return dict(kind=k,oc=reason or ('Secure one point.' if k=='xp' else 'Kick deep, preserve lane spacing.'),
                        dc='Contest the kick.' if k in ('xp','fg') else 'Protect the returner, maintain return lanes.')
        attack,oc,oscores,entry=self.offense(s)
        defense,dc,dscores=self.defense(s)
        family='run' if attack['concept'] in self.catalog['run'] else 'pass'
        # Both checks use the same pre-check public snapshot. No extra time
        # is invented when the upstream caller has no visible cues.
        if (s.get('box',0)>=8 and s.get('play_clock',0)>=6 and family=='run'
                and self.plans[s['team']]['reps'].get('backup') and s.get('can_reset')):
            attack=dict(concept='slant_flat',tag='base',side=attack['side'])
            family='pass'
            entry=None
            oc+='; checked to installed slant-flat against visible eight-man box'
        return dict(kind='two' if k=='two' else family,attack=attack,defense=defense,
                    oc=(reason+' '+oc).strip(),dc=dc,entry=entry,ranking=[oscores,dscores])

    def observe(self,s,d,result):
        key=self.key(s)
        fingerprint=digest([s,d,result])
        if key in self.seen:
            if self.seen[key]!=fingerprint: raise ValueError('conflicting snap evidence')
            return
        self.seen[key]=fingerprint
        self.ledger.append(dict(state=deepcopy(s),decision=deepcopy(d),observation=deepcopy(result)))
        if not result.get('snapped') or 'attack' not in d: return
        o,b=self.live[s['team']],self.live[s['opponent']]
        if d['entry'] is not None:
            o['pending'].remove(d['entry'])
        concept=d['attack']['concept']
        o['used'][concept]+=1
        # Each side retains its own call. The other side gets visible football only.
        o['offense'].append(dict(concept=concept,pressure=result['pressure'],action=result['action'],
                                 side=d['attack']['side'],stopped=result.get('yards',0)<=0))
        b['defense'].append(dict(shell=d['defense']['shell'],target=s.get('receivers',{}).get(result['target'],result['target']),action=result['action']))
        if len(o['offense'])>=32: o['pending'].clear()
        if result.get('possession_changed'): self.series_team=None


class Rotation:
    """A fixed hazard threshold and maximum-weight selection replace sampling."""
    def random(self):
        return .5

    def choices(self, population, weights, k):
        if k != 1 or len(population)!=len(weights):
            raise ValueError('unexpected rotation request')
        return [population[max(range(len(weights)),key=lambda i:weights[i])]]


def from_snapshot(path, snapshot, session):
    from pathlib import Path
    from pregame_snapshot import parse_as_of
    source=json.loads(Path(path).read_text(encoding='utf-8'))
    schedule=snapshot['schedule']
    kickoff=parse_as_of(schedule['scheduled_kickoff_utc'])
    cutoff=parse_as_of(snapshot['as_of'])
    if (source['snapshot_sha256']!=snapshot['snapshot_sha256'] or cutoff>=kickoff or
            set(source['teams'])!={schedule['home_team'],schedule['away_team']}):
        raise ValueError('staff plan and snapshot do not match')
    source['cutoff']=(cutoff.date()-kickoff.date()).days
    for profile in source['teams'].values():
        retained=[]
        for row in profile.get('film',[]):
            available=parse_as_of(row['available_at'])
            if available>cutoff:
                continue
            event=parse_as_of(row['event_at'])
            if event>available:
                raise ValueError('future scouting observation')
            retained.append(dict(row,event=(event.date()-kickoff.date()).days,
                                 available=(available.date()-kickoff.date()).days))
        profile['film']=retained
    return Week(source,session.request('staff_catalog')['value'])


def bind(session, call, decision):
    response=session.request('staff_assignments',attack=decision['attack'],defense=decision['defense'])['value']
    action=call['offense']['call']
    if action['family']!=response['family'] or call['offense']['formation']!='singleback_11':
        raise ValueError('incompatible staff play')
    action.update(concept=response['concept'],direction=decision['attack']['side'])
    call['defense']['call']['coverage']=response['coverage']
    call['assignments']=response['assignments']


def observe_result(week,call,result,provenance):
    events=result['events']
    thrown=next((e for e in events if e['type']=='throw'),None)
    handed=any(e['type'] in ('handoff','pitch_release') for e in events)
    sack=result['result']['event']=='sack'
    target=next((slot for slot,pid in call['offense']['lineup'].items()
                 if thrown and pid==thrown.get('target_id')),None)
    week.observe(provenance['staff_state'],provenance['staff_decision'],dict(
        action='pass' if thrown or sack else 'run' if handed else 'unknown',
        pressure=sack or bool(thrown and (thrown.get('pressure_yards') if thrown.get('pressure_yards') is not None else 99)<2),
        target=target,snapped=any(e['type']=='snap' for e in events),
        reason=result['result']['event'],yards=result['result']['yards_gained'],
        possession_changed=result['result'].get('turnover',False)))
