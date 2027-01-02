"""Device rewards from settled pick points. A redemption is the only new write."""
import datetime as dt
import json
from decimal import Decimal, ROUND_HALF_UP


import collectibles as core

PRICE = 20

SCHEMA = (
    "CREATE TABLE pack_redemptions (device_id TEXT NOT NULL, sequence INTEGER NOT NULL, "
    "pack_id INTEGER NOT NULL UNIQUE, cost INTEGER NOT NULL CHECK(cost>=0), "
    "created_at INTEGER NOT NULL, PRIMARY KEY(device_id,sequence))"
)


def ready(con):
    return core._has_table(con, "pack_redemptions")


def _history(con, device):
    # The source tables use different identifiers. Only a settled decision counts.
    rows = []
    for table, league, key in (("predictions", "league", "match_key"),
                               ("ufc_picks", "'ufc'", "fight_key"),
                               ("esports_picks", "'esports'", "match_key")):
        if not core._has_table(con, table):
            continue
        rows.extend(con.execute(
            f"SELECT settled_at, {league}, {key}, result, points, lock_at FROM {table} "
            f"WHERE device_id=? AND settled_at IS NOT NULL AND {key} IS NOT NULL "
            "AND result IN ('win','loss') ORDER BY id DESC", (device,)))
    unique = {}
    for row in rows:
        unique.setdefault((row[1], row[2]), tuple(row))
    return sorted(unique.values(), key=lambda r: (r[0], r[5] or 0, r[1], r[2]))


def wallet(con, device):
    history = _history(con, device)
    points = Decimal(0)
    streak = best = wins = 0
    leagues = {}
    for settled, league, _, result, score, lock in history:
        if result == 'loss':
            streak = 0
            continue
        wins += 1
        streak += 1
        best = max(best, streak)
        if score is not None and 1 <= score <= 2:
            points += Decimal(str(score))
        if lock:
            day = core._local_date(dt.datetime.fromtimestamp(lock / 1000, dt.timezone.utc).isoformat())
            leagues.setdefault(day, set()).add(league)
    opened = con.execute("SELECT COUNT(*) FROM collectible_packs WHERE device_id=? "
                         "AND opened_at IS NOT NULL", (device,)).fetchone()[0]
    spent, count, used = con.execute(
        "SELECT COALESCE(SUM(cost),0), COUNT(*), COUNT(CASE WHEN cost=0 THEN 1 END) "
        "FROM pack_redemptions WHERE device_id=?", (device,)).fetchone()
    badges = []

    def badge(name, detail, progress, target, reward=None):
        badges.append(dict(name=name, detail=detail, progress=min(progress, target),
                           target=target, earned=progress >= target, reward=reward))

    badge("Called It", "Win your first pick", wins, 1)
    badge("Heating Up", "Win three picks in a row", best, 3, "+10 $LGNDRY")
    badge("On Fire", "Win five picks in a row", best, 5, "Free standard pack")
    badge("Multisport Athlete", "Win in three leagues on one game day",
          max((len(v) for v in leagues.values()), default=0), 3)
    badge("First Rip", "Open your first pack", opened, 1)
    earned = int((points * 10).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    bonus = 10 if best >= 3 else 0
    return dict(points=float(points), earned=earned, bonus=bonus, spent=spent,
                balance=max(0, earned + bonus - spent), price=PRICE, sequence=count,
                free=best >= 5 and not used, achievements=badges)


def _winners(con, device, now):
    """Newest three uncollected winning teams from distinct, unambiguous recent finals."""
    if not core._has_table(con, "scoreboard_snapshots"):
        return []
    since = dt.datetime.fromtimestamp(now / 1000, dt.timezone.utc) - dt.timedelta(days=7)
    rows = con.execute("""
        SELECT league, game_id, game_date, payload, start_time
        FROM scoreboard_snapshots s WHERE state='post' AND start_time>=?
        AND league IN ('nba','nfl','nhl','ncaaf','mlb','mls')
        AND NOT EXISTS (SELECT 1 FROM collectible_cards c WHERE c.device_id=?
            AND c.league=s.league AND c.game_id=s.game_id AND c.kind='standard')
        ORDER BY start_time DESC, league, game_id, fetched_at DESC LIMIT 256
    """, (since.date().isoformat(), device))
    found, conflicts = {}, set()
    for league, gid, day, raw, start in rows:
        key = (league, str(gid))
        try:
            when = core._iso_ms(start)
            if not when or not now - 7 * 86400000 <= when <= now:
                continue
            g = json.loads(raw)
            if g.get('state') != 'post' or g.get('completed') is False or any(
                    w in str(g.get('status', '')).lower() for w in ('cancel','postpon','abandon','suspend')):
                conflicts.add(key)
                continue
            a, b = g['away'], g['home']
            x, y = float(a['score']), float(b['score'])
            if not (x.is_integer() and y.is_integer() and min(x,y) >= 0 and x != y
                    and a.get('abbrev') and b.get('abbrev') and a['abbrev'] != b['abbrev']):
                conflicts.add(key)
                continue
            winner, loser = (a,b) if x > y else (b,a)
            if loser.get('winner') is True or winner.get('winner') is False:
                conflicts.add(key)
                continue
            line = f"{a['abbrev']} {int(x)} · {b['abbrev']} {int(y)}"
            if key in found and found[key][-1] != line:
                conflicts.add(key)
            found[key] = (league, str(gid), day, winner, a['abbrev'], b['abbrev'], line)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            conflicts.add(key)
    teams, cards = set(), []
    for key, row in found.items():
        team = (row[0], row[3]['abbrev'])
        if key not in conflicts and team not in teams:
            teams.add(team)
            cards.append(row)
            if len(cards) == core.PACK_CARDS:
                break
    return cards


def redeem(con, device, account, sequence, cost):
    """Compare the displayed offer under a write lock. A retry returns the original pack."""
    con.execute("BEGIN IMMEDIATE")
    try:
        previous = con.execute("SELECT pack_id, cost FROM pack_redemptions WHERE device_id=? AND sequence=?",
                               (device, sequence)).fetchone()
        if previous:
            if previous[1] != cost:
                raise core.PickError(409, "Reload your balance and try again.")
            pack_id = previous[0]
        else:
            w = wallet(con, device)
            expected = 0 if w['free'] else PRICE
            if sequence != w['sequence'] or cost != expected or w['balance'] < expected:
                raise core.PickError(409, "Your balance or offer changed. Refresh before redeeming.")
            now = core.now_ms()
            cards = _winners(con, device, now)
            if len(cards) != core.PACK_CARDS:
                raise core.PickError(409, "Waiting for more final scores. No rewards spent.")
            code = core._code()
            pack_id = con.execute("""INSERT INTO collectible_packs
                (code,device_id,account_id,league,game_id,title,picks_correct,picks_total,card_count,created_at)
                VALUES (?,?,?,'standard',?,'Standard',0,0,?,?)""",
                (code, device, account, code, len(cards), now)).lastrowid
            for i, (lg, gid, day, team, away, home, line) in enumerate(cards):
                con.execute("""INSERT INTO collectible_cards
                    (code,source,device_id,account_id,kind,league,game_id,subject,team_abbrev,
                     team_name,ribbon,away_abbrev,home_abbrev,game_date,event_label,stat_line,pack_id,created_at)
                    VALUES (?,?,?,?,'standard',?,?,'team',?,?,'Standard pack',?,?,?,'Final',?,?,?)""",
                    (core._code(), f"standard:{pack_id}:{i}", device, account, lg, gid, team['abbrev'],
                     team.get('name') or team['abbrev'], away, home, day, line, pack_id, now))
            con.execute("INSERT INTO pack_redemptions(device_id,sequence,pack_id,cost,created_at) VALUES(?,?,?,?,?)",
                        (device, sequence, pack_id, expected, now))
        pack = con.execute(core._PACKS + " WHERE p.id=?", (pack_id,)).fetchone()
        result = dict(pack=core.pack_view(dict(pack)), rewards=wallet(con, device))
        con.commit()
        return result
    except Exception:
        con.rollback()
        raise
