"""Published NFL log values and the participation evidence for a missing row."""

import math

from core_markets import NFL_WITHHOLDS, NFL_ZERO_EVIDENCE, _MARKET_STAT_KEY


_ROLE_SILENCE = {
    **dict.fromkeys(("rec", "rec_yds", "rec_td"), ("targets", "rec", "rec_yds", "rec_td")),
    **dict.fromkeys(("rush_yds", "rush_td"), ("carries", "rush_yds", "rush_td")),
    **dict.fromkeys(("pass_yds", "pass_td", "intc", "cmp"), ("att", "pass_yds", "pass_td", "intc", "cmp")),
}


def actual_from_log(stats, market):
    """Read a numeric value without turning a missing or invalid cell into a zero."""
    fields = _MARKET_STAT_KEY["nfl"].get(market)
    if not fields:
        return None
    keys = fields if isinstance(fields, list) else [fields]
    components = stats.get("prop_components") or {}
    values = []
    for key in keys:
        raw = stats.get(key)
        if raw is None:
            raw = components.get(key)
        if raw is None:
            role = _ROLE_SILENCE.get(key)
            if role and stats.get(role[0]) == 0 and all(stats.get(k) in (None, 0) for k in role[1:]):
                raw = 0
            else:
                return None
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(value):
            return None
        values.append(value)
    return sum(values)


def inactive_games(con, player_id, *, game_id=None):
    """Use the durable availability table's confirmed DNPs, never unknown rows."""
    columns = {row[1] for row in con.execute("PRAGMA table_info(player_game_availability)")}
    if not {"league", "player_id", "played", "game_id"}.issubset(columns):
        return set()
    match = " AND game_id=?" if game_id is not None else ""
    params = (player_id, game_id) if game_id is not None else (player_id,)
    return {row[0] for row in con.execute(
        "SELECT game_id FROM player_game_availability WHERE league='nfl' AND player_id=? "
        "AND played=0" + match, params,
    )}



def snap_zero_games(con, player_id, market, *, game_id=None):
    """No weekly player row implies zero only with role snaps and a published game.

    Both clubs must have stats from the weekly release. A player's existing row
    with a missing field is ambiguous. Longest-play values are only supported by
    the reconciled play-by-play, including the zeros that ingest writes.
    """
    column = NFL_ZERO_EVIDENCE.get(market)
    fields = _MARKET_STAT_KEY["nfl"].get(market)
    if not column or (isinstance(fields, str) and fields in NFL_WITHHOLDS):
        return []
    tables = {row[0] for row in con.execute(
        "SELECT name FROM sqlite_master WHERE name IN ('nfl_snap_counts', 'nfl_schedule')")}
    if len(tables) != 2:
        return []
    columns = {row[1] for row in con.execute("PRAGMA table_info(player_game_logs)")}
    if "source" not in columns:
        return []
    if column == "any":
        snap_columns = {row[1] for row in con.execute("PRAGMA table_info(nfl_snap_counts)")}
        parts = ["s.off_snaps", "s.def_snaps"]
        if "st_snaps" in snap_columns:
            parts.append("s.st_snaps")
        participation = "(" + " OR ".join(f"{part}>0" for part in parts) + ")"
    elif column == "st_snaps" and not any(
        row[1] == column for row in con.execute("PRAGMA table_info(nfl_snap_counts)")
    ):
        return []
    else:
        participation = f"s.{column}>0"
    game_filter = "AND g.game_id=?" if game_id is not None else ""
    params = (player_id, game_id) if game_id is not None else (player_id,)
    return con.execute(
        f"""SELECT g.game_id, g.gameday AS game_date,
                   CASE WHEN g.home_team=s.team THEN g.away_team ELSE g.home_team END AS opponent,
                   NULL AS home_away,
                   0 AS val, s.season, s.week
              FROM nfl_snap_counts s
              JOIN nfl_schedule g ON g.season=s.season AND g.week=s.week
                                 AND s.team IN (g.home_team, g.away_team)
             WHERE s.player_id=? AND {participation} {game_filter}
               AND 2=(SELECT COUNT(DISTINCT a.team) FROM player_game_logs a
                        WHERE a.league='nfl' AND a.season=s.season AND a.game_id=g.game_id
                          AND a.team IN (g.home_team, g.away_team) AND a.source='nflverse_weekly')
               AND NOT EXISTS (SELECT 1 FROM player_game_logs l
                                WHERE l.player_id=s.player_id AND l.league='nfl'
                                  AND l.season=s.season AND CAST(l.game_no AS INTEGER)=s.week)""",
        params,
    ).fetchall()
