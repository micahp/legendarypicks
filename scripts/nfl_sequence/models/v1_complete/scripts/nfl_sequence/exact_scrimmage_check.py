"""Independent recorded-state reconciliation for exact ordinary scrimmage.

No reducer, contract validator or producer imports: recompute the legal
transition from the recorded start and physical ruling. No-play and kick
reconciliation remain explicitly outside this slice.
"""
import math

VERSION = 'ceg-play-4-exact-scrimmage'


def is_exact(play):
    return (play.get('autonomous_execution', {}).get('ceg_event', {}).get('contract')
            in (VERSION,'ceg-play-4-exact-extended','ceg-play-4-loose-fumble'))


def check_rpo_attribution(play, require):
    """Reconcile recorded branch, exchange actors and typed statistics independently."""
    execution = play['autonomous_execution']
    call = execution.get('call') or {}
    record = execution.get('result') or {}
    actual = (record.get('result') or {}).get('actual_family')
    read_task = (((call.get('assignments') or {}).get('offense') or {}).get('QB') or {}).get('rpo_read')
    if actual is None and read_task is None:
        return
    require(actual in ('run', 'pass') and isinstance(read_task, dict)
            and ((call.get('offense') or {}).get('call') or {}).get('family') == 'pass', 'rpo_contract')
    events = record.get('events')
    if events is None:
        events = (record.get('event_summary') or {}).get('rpo_execution_events')
    require(isinstance(events, list), 'rpo_evidence_missing')
    offense = call['offense']['lineup']
    qb, rb = offense['QB'], offense['RB']
    key = call['defense']['lineup'][read_task['defender_slot']]
    receive = [i for i, e in enumerate(events)
               if e.get('type') == 'snap_receive' and e.get('quarterback_id') == qb]
    reads = [i for i, e in enumerate(events) if e.get('type') == 'rpo_read']
    give = [i for i, e in enumerate(events)
            if e.get('type') == 'handoff' and e.get('kind') == 'rpo_give']
    require(len(receive) == len(reads) == 1 and receive[0] < reads[0], 'rpo_read_order')
    read = events[reads[0]]
    require(read.get('player_id') == qb and read.get('defender_id') == key
            and read.get('choice') == ('give' if actual == 'run' else 'pass'), 'rpo_read_actor')
    typed = execution['ceg_event']
    roles = typed['players']
    part = play['participants']
    if actual == 'run':
        require(len(give) == 1 and give[0] > reads[0], 'rpo_give_order')
        transfer = events[give[0]]
        require(transfer.get('from') == qb and transfer.get('to') == rb, 'rpo_give_actor')
        require(not any(e.get('type') in ('throw', 'catch', 'interception', 'pass_interference')
                        for e in events), 'rpo_give_pass_conflict')
        require(typed['event'] == 'run' and typed['call']['intent'] == 'designed_run'
                and play['event_type'] in ('run', 'fumble_lost'), 'rpo_give_classification')
        require(roles['rusher'].get('status') == 'named' and roles['rusher'].get('player_id') == rb
                and part.get('rusher_id') == rb and not part.get('passer_id')
                and not part.get('receiver_id') and roles['passer'].get('status') == 'none'
                and roles['receiver'].get('status') == 'none', 'rpo_give_stat_actor')
    else:
        require(not give and typed['call']['intent'] == 'dropback'
                and typed['event'] in ('pass_complete', 'pass_incomplete', 'interception', 'sack', 'scramble'),
                'rpo_pass_classification')
        require(not any(i <= reads[0] for i, e in enumerate(events)
                        if e.get('type') in ('throw', 'catch', 'interception', 'pass_interference')),
                'rpo_pass_order')


def check(play):
    def require(ok, reason):
        if not ok:
            raise AssertionError('exact_scrimmage_reconciliation:' + reason)

    check_rpo_attribution(play, require)
    ev = play['autonomous_execution']['ceg_event']
    b, a, o = play['state_before'], play['state_after'], play['outcome']
    y, d, t = b['yardline_100'], b['down'], b['yards_to_go']
    require(type(y) in (int, float) and type(t) in (int, float) and 0 < t <= y < 100
            and type(d) is int and 1 <= d <= 4, 'illegal_snap')
    require(ev['legal_before'] == {'offense': b['offense_team'], 'defense': b['defense_team'],
            'yardline_100': y, 'to_go': t, 'down': d}, 'before_mismatch')
    if ev['contract']=='ceg-play-4-loose-fumble':
        return check_loose_fumble(play,require)
    if ev['contract'] != VERSION:
        return check_extended(play,require)
    ruling = ev['legal_ruling']
    if ev['event']=='no_play':
        return check_no_play(play,require)
    require(isinstance(ruling, dict), 'missing_legal_ruling')
    end, kind = ruling['dead_ball_yardline_100'], ruling['kind']
    require(type(end) in (int, float) and math.isfinite(end), 'nonfinite_spot')
    raw = play['autonomous_execution']['result']['result']
    direction = play['field']['before']['dir']
    require(direction in (-1, 1), 'invalid_direction')
    x = raw['final_ball_spot']['x_yards']
    penalty=ev.get('penalty')
    accepted_dpi=bool(penalty and penalty.get('disposition')=='accepted')
    if penalty and raw['event']=='incomplete':
        require(end==y,'incomplete_foul_play_moves_ball')
    else:
        require(abs(end - (100 - x if direction == 1 else x)) <= .003, 'raw_spot_mismatch')
    require((kind == 'touchdown' and end == 0 and raw['event'] == 'touchdown')
            or (kind == 'safety' and end == 100 and raw['event'] == 'safety')
            or (kind == 'down' and 0 < end < 100 and raw['event'] in
                ('tackle', 'sack', 'out_of_bounds', 'incomplete')), 'ruling_mismatch')
    def project(v):
        return int(v) if v in (0, 100) else min(99, max(1, math.floor(v + .5)))
    require(type(o['yards_gained']) is int and o['yards_gained'] == project(y) - project(end)
            and ev['yards_gained'] == o['yards_gained'], 'stat_projection_mismatch')
    require(not o.get('yardage_boundary_adjustment'), 'statistical_clip')
    offense, defense = b['offense_team'], b['defense_team']
    terminal = None
    first = False
    if accepted_dpi:
        foul=penalty['fouls'][0]['foul_spot']
        require(0<=foul<=y,'dpi_spot_invalid')
        ny= (1 if y>=2 else y/2) if foul==0 else foul
        nd,nt,first=1,min(10,ny),True
    elif kind != 'down':
        terminal = kind
        nd = nt = ny = None
    elif end <= y - t:
        first = True
        nd, nt, ny = 1, min(10, end), end
    elif d == 4:
        terminal = 'turnover_on_downs'
        offense, defense = defense, offense
        nd, ny = 1, 100 - end
        nt = min(10, ny)
    else:
        nd, nt, ny = d + 1, end - (y - t), end
    require(o['live_play_terminal'] == terminal, 'terminal_mismatch')
    require(bool(o['touchdown']) == (terminal == 'touchdown') and bool(o['safety']) == (terminal == 'safety')
            and bool(o['turnover_on_downs']) == (terminal == 'turnover_on_downs')
            and bool(o.get('first_down')) == first, 'flags_mismatch')
    require(o['dead_ball_position'] == {'offense': offense, 'defense': defense,
            'down': nd, 'togo': nt, 'yl': ny}, 'dead_ball_position_mismatch')
    if o.get('clock_only_terminal'):
        require(terminal is None and o['final_play_yardline_100'] == ny, 'clock_only_spot_mismatch')
        nd = nt = ny = None
    require((a['offense_team'], a['defense_team'], a['down'], a['yards_to_go'], a['yardline_100'])
            == (offense, defense, nd, nt, ny), 'after_mismatch')


def check_extended(play,require):
    """Exact placement reconciliation; independent of the production reducer."""
    ev=play['autonomous_execution']['ceg_event']
    b,a,o=play['state_before'],play['state_after'],play['outcome']
    dead,restart=ev['legal_dead_ball_yardline_100'],ev['legal_restart_yardline_100']
    kick=ev.get('kick')
    raw=play['autonomous_execution']['result']['result']
    offense,defense=b['offense_team'],b['defense_team']
    terminal=o['live_play_terminal']
    if kick and kick['result']=='missed':
        require(restart==min(80,100-min(99,b['yardline_100']+7)) and o['field_goal_restart_yardline_100']==restart,'miss_restart')
    elif dead is not None:
        if kick:
            if kick['result']!='touchback' and not (kick['result']=='muff' and kick.get('receiving_restart_spot')):
                require(abs(dead-(100-raw['dead_ball_at']['x']))<=.003,'kick_raw_spot')
            role=kick['possession_after']
            retained=kick['result']=='blocked' and role=='kicking_team'
        else:
            direction=play['field']['before']['dir']
            x=(raw['fumble']['dead_ball_spot']['x'] if raw.get('fumble') else raw['final_ball_spot']['x_yards'])
            require(abs(dead-min(100,max(0,100-x if direction==1 else x)))<=.003,'turnover_raw_spot')
            chain=ev.get('turnover_chain')
            role=chain['final_possession_team'] if chain else ev['possession']['team']
            retained=ev['fumble'] and role=='offense' and not chain
        penalty=ev.get('penalty')
        if penalty and penalty['disposition']=='accepted':
            foul=penalty['fouls'][0]; spot=foul['foul_spot']; y=b['yardline_100']
            require(foul['penalty_type']=='defensive_pass_interference' and foul['team']=='defense' and 0<=spot<=y,'combined_dpi_fact')
            ny=spot if spot else min(1,y/2)
            require(o['live_play_terminal'] is None and not o['turnover'] and not o['fumble'] and not o['touchdown'] and not o['safety'] and o['first_down'],'combined_dpi_flags')
            require(o['penalty_enforcement']['accepted'] and not o['penalty_enforcement']['play_counts'],'combined_dpi_enforcement')
            require(o['dead_ball_position']=={'offense':offense,'defense':defense,'down':1,'togo':min(10,ny),'yl':ny},'combined_dpi_spot')
            if not o.get('clock_only_terminal'):
                require((a['offense_team'],a['defense_team'],a['down'],a['yards_to_go'],a['yardline_100'])==(offense,defense,1,min(10,ny),ny),'combined_dpi_after')
            return
        if ev.get('scoring'):
            require(terminal==ev['scoring']['kind'] and o['dead_ball_position']=={'offense':offense,'defense':defense,'down':None,'togo':None,'yl':None},'score_terminal')
            return
        if retained:
            y,t,d=b['yardline_100'],b['yards_to_go'],b['down']
            if dead<=y-t:
                ny,nd,nt=dead,1,min(10,dead)
            elif d==4:
                offense,defense=defense,offense
                ny,nd=100-dead,1
                nt=min(10,ny)
                require(terminal=='turnover_on_downs','retained_turnover_terminal')
            else:
                ny,nd,nt=dead,d+1,dead-(y-t)
        else:
            same=role in ('offense','kicking_team')
            if not same: offense,defense=defense,offense
            ny=restart if restart is not None else dead if same else 100-dead
            nd,nt=1,min(10,ny)
        require(o['dead_ball_position']=={'offense':offense,'defense':defense,'down':nd,'togo':nt,'yl':ny},'extended_dead_ball_position')
        if not o.get('clock_only_terminal'):
            require((a['offense_team'],a['defense_team'],a['down'],a['yards_to_go'],a['yardline_100'])==(offense,defense,nd,nt,ny),'extended_after')


def check_no_play(play,require):
    ev=play['autonomous_execution']['ceg_event']
    b,a,o=play['state_before'],play['state_after'],play['outcome']
    require(ev['legal_ruling'] is None and ev['play_void'] and ev['yards_gained'] is None,'no_play_facts')
    p=ev['penalty']; y=b['yardline_100']; t=b['yards_to_go']
    require(p['phase']=='pre_snap' and o['yards_gained']==0,'no_play_phase')
    if p['disposition']=='offsetting':
        ny,nt,nd=y,t,b['down']
    else:
        require(p['disposition']=='accepted' and len(p['fouls'])==1,'no_play_disposition')
        f=p['fouls'][0]; role=f['team']
        require(role in ('offense','defense') and f['penalty_type'] in
            ('false_start','delay_of_game','neutral_zone_infraction','encroachment') and f['yards_assessed']==5,'no_play_foul')
        ny=y+min(5,(100-y)/2) if role=='offense' else y-min(5,y/2)
        if role=='defense' and ny<=y-t:
            nd,nt=1,min(10,ny)
        else:
            nd,nt=b['down'],ny-(y-t)
    expected={'offense':b['offense_team'],'defense':b['defense_team'],'down':nd,'togo':nt,'yl':ny}
    require(o['dead_ball_position']==expected,'no_play_enforcement')
    require((a['offense_team'],a['defense_team'],a['down'],a['yards_to_go'],a['yardline_100'])==
        (expected['offense'],expected['defense'],nd,nt,ny),'no_play_after')


def check_loose_fumble(play,require):
    ev=play['autonomous_execution']['ceg_event']; b,a,o=play['state_before'],play['state_after'],play['outcome']
    raw=play['autonomous_execution']['result']['result']; f=raw['loose_ball_ruling']
    direction=play['field']['before']['dir']
    frame=lambda x:100-x if direction==1 else x
    release,exit=frame(f['release']['x']),frame(f['boundary']['x'])
    require(raw['event']=='fumble_out_of_bounds' and raw['carrier_id'] is None and raw['fumble'] is None
            and f['impetus']=='fumbler','loose_raw_evidence')
    require(abs(raw['final_ball_spot']['x_yards']-f['boundary']['x'])<1e-8
            and (release,exit)==(ev['release_yardline_100'],ev['exit_yardline_100']),'loose_geometry')
    kind='safety' if exit>=100 or release>=100 else 'touchback' if exit<=0 else 'retained'
    require(kind==f['kind']==ev['disposition'],'loose_disposition')
    offense,defense=b['offense_team'],b['defense_team']; terminal=None; first=False
    y,d,t=b['yardline_100'],b['down'],b['yards_to_go']
    legal=100 if kind=='safety' else 0 if kind=='touchback' else max(release,exit)
    project=lambda v:int(v) if v in (0,100) else max(1,min(99,math.floor(v+.5)))
    require(o['yards_gained']==ev['yards_gained']==project(y)-project(release if kind=='touchback' else legal),
            'loose_stat_projection')
    require(o['fumble'] and o['fumbler_id']==f['fumbler_id'] and not o.get('recoverer_id'),'loose_actor')
    require(abs(frame(f['legal_x_yards'])-legal)<1e-8,'loose_legal_spot')
    if kind=='safety':
        require(o['safety'] and o['scoring_team']==defense and o['live_play_terminal']=='safety'
                and o['dead_ball_position']=={'offense':offense,'defense':defense,'down':None,'togo':None,'yl':None},'loose_safety')
        return
    if kind=='touchback':
        require(ev['restart_yardline_100']==80 and o['fumble_lost_team']==offense,'loose_touchback')
        offense,defense=defense,offense; ny,nd,nt=80,1,10; terminal='turnover'
    elif legal<=y-t:
        ny,nd,nt=legal,1,min(10,legal); first=True
    elif d==4:
        offense,defense=defense,offense; ny,nd=100-legal,1; nt=min(10,ny); terminal='turnover_on_downs'
    else:
        ny,nd,nt=legal,d+1,legal-(y-t)
    require(o['live_play_terminal']==terminal and bool(o.get('first_down'))==first,'loose_series')
    require(o['dead_ball_position']=={'offense':offense,'defense':defense,'down':nd,'togo':nt,'yl':ny},'loose_after')
    if not o.get('clock_only_terminal'):
        require((a['offense_team'],a['defense_team'],a['down'],a['yards_to_go'],a['yardline_100'])==
                (offense,defense,nd,nt,ny),'loose_recorded_after')
