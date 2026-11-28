"""Independent recorded-state reconciliation for exact ordinary scrimmage.

No reducer, contract validator or producer imports: recompute the legal
transition from the recorded start and physical ruling. No-play and kick
reconciliation remain explicitly outside this slice.
"""
import math

VERSION = 'ceg-play-4-exact-scrimmage'


def is_exact(play):
    return (play.get('autonomous_execution', {}).get('ceg_event', {}).get('contract') == VERSION)


def check(play):
    def require(ok, reason):
        if not ok:
            raise AssertionError('exact_scrimmage_reconciliation:' + reason)

    ev = play['autonomous_execution']['ceg_event']
    b, a, o = play['state_before'], play['state_after'], play['outcome']
    y, d, t = b['yardline_100'], b['down'], b['yards_to_go']
    require(type(y) in (int, float) and type(t) in (int, float) and 0 < t <= y < 100
            and type(d) is int and 1 <= d <= 4, 'illegal_snap')
    require(ev['legal_before'] == {'offense': b['offense_team'], 'defense': b['defense_team'],
            'yardline_100': y, 'to_go': t, 'down': d}, 'before_mismatch')
    ruling = ev['legal_ruling']
    require(isinstance(ruling, dict) and ev['event'] != 'no_play', 'unsupported_no_play')
    end, kind = ruling['dead_ball_yardline_100'], ruling['kind']
    require(type(end) in (int, float) and math.isfinite(end), 'nonfinite_spot')
    raw = play['autonomous_execution']['result']['result']
    direction = play['field']['before']['dir']
    require(direction in (-1, 1), 'invalid_direction')
    x = raw['final_ball_spot']['x_yards']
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
    if kind != 'down':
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
    require(bool(o['touchdown']) == (kind == 'touchdown') and bool(o['safety']) == (kind == 'safety')
            and bool(o['turnover_on_downs']) == (terminal == 'turnover_on_downs')
            and bool(o.get('first_down')) == first, 'flags_mismatch')
    require(o['dead_ball_position'] == {'offense': offense, 'defense': defense,
            'down': nd, 'togo': nt, 'yl': ny}, 'dead_ball_position_mismatch')
    if o.get('clock_only_terminal'):
        require(terminal is None and o['final_play_yardline_100'] == ny, 'clock_only_spot_mismatch')
        nd = nt = ny = None
    require((a['offense_team'], a['defense_team'], a['down'], a['yards_to_go'], a['yardline_100'])
            == (offense, defense, nd, nt, ny), 'after_mismatch')
