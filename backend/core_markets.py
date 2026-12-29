"""Bovada market names -> the stat key a game log actually stores.

Lifted out of `_core.py` unchanged. Pure data plus one string normaliser: no
database, no network, nothing imported from `_core`, which is why it comes out
first and cleanly.

A market that maps to None is charted as "not available" rather than guessed —
a fabricated stat key does not raise, it draws the wrong line.
"""


_UFC_NUMERIC_MARKETS = {
    "significant_strikes": "sigStrikesLanded",
    "fight_time": "fight_time",
}
_UFC_METHOD_MARKETS = {
    "win_by_decision": "DEC",
    "win_by_ko": "KO/TKO",
    "knockouts": "KO/TKO",
    "win_by_submission": "SUB",
    "submissions": "SUB",
}
_UFC_FINISH_METHODS = {"KO/TKO", "SUB", "DQ"}


def ufc_actual(stats: dict, market: str):
    """Map UFCStats' published result/method fields to one prop actual."""
    canonical = (market or "").strip().lower()
    stat_key = _UFC_NUMERIC_MARKETS.get(canonical)
    if stat_key:
        value = stats.get(stat_key)
        try:
            return float(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    result = str(stats.get("result") or "").strip().upper()
    method = str(stats.get("method") or "").strip().upper()
    if canonical == "finishes":
        if result == "W":
            if not method:
                return None
            if method == "DEC":
                return 0.0
            return 1.0 if method in _UFC_FINISH_METHODS else None
        return 0.0 if result in {"L", "D", "NC"} else None

    wanted_method = _UFC_METHOD_MARKETS.get(canonical)
    if not wanted_method:
        return None
    if result == "W":
        return None if not method else float(method == wanted_method)
    return 0.0 if result in {"L", "D", "NC"} else None

_NFL_KICKING_POINTS = ["fg_made", "fg_made", "fg_made", "pat_made"]

# NFL markets where a player who was on the field and has no stat has a true zero, and the
# snap column that proves he was on the field. nflverse gives a role's fields only to a player
# who had that role that week, and no weekly row at all to a player with an empty line. So a
# receiver's no-target games and a pass rusher's quiet ones (T.J. Watt, 2026 week 5, 51 snaps)
# dropped out of the chart while settlement graded them 0, and over rates read high.
# No snap count means unknown, never zero.
NFL_ZERO_EVIDENCE = {
    **dict.fromkeys(("sacks", "tackles", "tackles_assists", "solo_tackles", "assisted_tackles"),
                    "def_snaps"),
    **dict.fromkeys(("passing_yards", "passing_tds", "passing_touchdowns", "total_passing_touchdowns",
                     "pass_attempts", "total_passing_attempts", "pass_completions", "total_completions",
                     "interceptions", "interceptions_thrown", "total_interceptions_thrown",
                     "passing_rushing_yards", "receptions", "targets", "receiving_yards", "receiving_tds",
                     "rushing_yards", "rushing_tds", "rushing_touchdowns",
                     "rush_attempts", "total_rush_attempts", "total_rushing_attempts", "carries",
                     "rushing_receiving_yards", "rushing_receiving_touchdowns"), "off_snaps"),
    **dict.fromkeys(("field_goals_made", "extra_points_made", "kicking_points", "total_kicking_points"),
                    "st_snaps"),
    **dict.fromkeys(("total_touchdowns", "fumbles_lost"), "any"),
}
# The longest-play ingest leaves its key out when a player's plays do not add up. In a game
# that has a stat row, that missing key means withheld, so it must not be read as zero.
NFL_WITHHOLDS = {"rec_long", "rush_long", "pass_long"}


_MARKET_STAT_KEY = {
    "mlb": {"total_bases": "TB", "hits": "H", "home_runs": "HR", "walks": "BB",
            "doubles": "2B", "total_doubles": "2B", "triples": "3B", "total_triples": "3B",
            "total_home_runs": "HR", "total_hits": "H", "total_walks": "BB",
            "total_bases_allowed": None,
            # compound: sum across 3 stat keys. Real Bovada market string is
            # "total_hits,_runs_and_rbis" (comma + "total_" prefix + spelled-out "and") —
            # mapping under the clean "hits_runs_rbis" name alone never matches what
            # _base_market() actually produces from real prop rows, so the chart silently
            # never fires from the real UI. Keep both keys: the real one so it actually
            # works, the clean one in case a future source names it plainly.
            "total_hits,_runs_and_rbis": ["H", "R", "RBI"],
            "hits_runs_rbis": ["H", "R", "RBI"],
            # Pitcher markets (ingest_mlb_pitcher_logs.py)
            "strikeouts": "K", "outs": "outs", "hits_allowed": "hits_allowed",
            "pitcher_walks": "BB", "total_pitcher_walks": "BB",
            "earned_runs": "earned_runs"},
    "nba": {"points": "PTS", "rebounds": "REB", "assists": "AST", "threes": "3PM",
            "total_made_3_points_shots": "3PM", "total_made_3_point_shots": "3PM",
            "steals": "STL", "blocks": "BLK", "turnovers": "TO",
            "pra": ["PTS", "REB", "AST"],
            "points_rebounds_assists": ["PTS", "REB", "AST"],
            "field_goals_made": "FGM", "total_field_goals_made": "FGM", "fgm": "FGM",
            "free_throws_made": "FTM", "total_free_throws_made": "FTM", "ftm": "FTM",
            # ESPN publishes the three components on every box score. Keep the
            # chart contract on those fields instead of requiring an ingest to
            # precompute a second, competing PRA value.
            },
    "nhl": {"goals": "goals", "assists": "assists", "points": "points",
            "shots": "shots", "shots_on_goal": "shots", "saves": "saves",
            "hits": "hits", "blocked_shots": "blockedShots",
            "time_on_ice": "toi", "goals_allowed": "goalsAgainst",
            "plus_minus": "plusMinus"},
    # CORRECTED 2026-08-26: every key here named a field that does not exist.
    # The map said `receiving_yards -> receiving_yards`; NFL logs are written by
    # `nflverse_weekly` and store `rec_yds`. All eight markets resolved to 0 rows,
    # so the ENTIRE NFL board charted nothing -- 0 of 488 player/market combos --
    # while 24,996 log rows sat there and 192 of 213 players with props had them.
    # Same defect as the Liga MX one fixed today: a map naming a key the store
    # does not use. Measured before mapping, not assumed: pass_yds 1,396,
    # rush_yds 4,713, rec_yds 8,987, rec 8,987, pass_td 1,396, rush_td 4,713,
    # rec_td 8,987, intc 1,396 -- against 0 for every name replaced.
    "nfl": {"passing_yards": "pass_yds", "rushing_yards": "rush_yds",
            "receiving_yards": "rec_yds", "receptions": "rec",
            "passing_tds": "pass_td", "rushing_tds": "rush_td",
            "receiving_tds": "rec_td", "interceptions": "intc",
            # Compounds the board prices and the logs can already answer. The
            # chart sums the listed fields, so these need no stored column.
            # A player touchdown is any score he is credited with, never a TD pass: the
            # market settles on returns and defensive scores too, so the chart counts them.
            "total_touchdowns": ["rush_td", "rec_td", "st_td", "def_td", "fum_rec_td"],
            "rushing_receiving_touchdowns": ["rush_td", "rec_td"],
            "passing_rushing_yards": ["pass_yds", "rush_yds"],
            "rushing_receiving_yards": ["rush_yds", "rec_yds"],
            # The weekly ingest now stores made field goals and PATs.
            "field_goals_made": "fg_made", "extra_points_made": "pat_made",
            "carries": "carries", "targets": "targets",
            # The market NAMES the RotoWire relay ships, mapped to the keys
            # nflverse_weekly stores. Added 2026-08-26 alongside the ingest that
            # started taking them; a prop that arrives with no map entry charts
            # "No history", which is how the eight keys above went unnoticed.
            # `rushing_touchdowns` is the relay's spelling of `rushing_tds`.
            "rushing_touchdowns": "rush_td",
            "passing_touchdowns": "pass_td",
            "total_passing_touchdowns": "pass_td",
            "interceptions_thrown": "intc",
            "total_interceptions_thrown": "intc",
            "rush_attempts": "carries",
            "total_rush_attempts": "carries",
            "pass_attempts": "att",
            "total_passing_attempts": "att",
            "pass_completions": "cmp",
            "total_completions": "cmp",
            "total_rushing_attempts": "carries",
            # Longest single play: ingest_nfl_longest_plays.py, from play-by-play.
            "longest_reception": "rec_long",
            "longest_rushing_attempt": "rush_long",
            "total_longest_rushing_attempt_o/u": "rush_long",
            "longest_pass_completion": "pass_long",
            # An individual's sacks. `sacks` in a log means the D/ST unit's.
            "sacks": "def_sacks",
            # Solo plus assisted, the box score's TOT.
            "tackles": ["def_tkl_solo", "def_tkl_with_ast", "def_tkl_ast"],
            "tackles_assists": ["def_tkl_solo", "def_tkl_with_ast", "def_tkl_ast"],
            # The box score's SOLO counts a tackle he made with help as his own.
            "solo_tackles": ["def_tkl_solo", "def_tkl_with_ast"],
            "assisted_tackles": "def_tkl_ast",
            "fumbles_lost": "fum_lost",
            # Every reader sums the listed fields, so listing a made field goal three
            # times IS three points for it, plus one per extra point.
            "kicking_points": _NFL_KICKING_POINTS,
            "total_kicking_points": _NFL_KICKING_POINTS},
    # NCAAF's durable ESPN logs use the same compact offensive vocabulary as
    # nflverse. Only map fields those rows actually store: completions, carries,
    # and kicking are intentionally absent until the history ingest publishes
    # them, while final-game settlement can still use ESPN's full boxscore.
    "ncaaf": {
            "passing_yards": "pass_yds",
            "passing_touchdowns": "pass_td",
            "interceptions_thrown": "intc",
            "pass_attempts": "att",
            "rushing_yards": "rush_yds",
            "rushing_touchdowns": "rush_td",
            "receiving_yards": "rec_yds",
            "receptions": "rec",
            "total_touchdowns": ["rush_td", "rec_td"],
            "passing_rushing_yards": ["pass_yds", "rush_yds"],
            "rushing_receiving_yards": ["rush_yds", "rec_yds"],
            "rushing_receiving_touchdowns": ["rush_td", "rec_td"],
            },
    "wc": {"goals": "goals", "assists": "assists", "shots": "shots",
           "shots_on_target": "sot", "shots_on_goal": "sot"},
    # MLS game logs store the same soccer stat shape as WC (goals/assists/shots/sot)
    "mls": {"goals": "goals", "assists": "assists", "shots": "shots",
            "shots_on_target": "sot", "shots_on_goal": "sot",
            # 1,169 MLS first-goal props sat on the board with no entry here at
            # all, which reads identically to "not chartable". `first_goal` is
            # written per appearance on 4,516 MLS rows.
            "first_goal_scorer": "first_goal",
            # Both already stored for MLS and both already mapped for lcup and
            # ligamx; this map had simply never been extended past the five
            # markets it launched with. goal_or_assist is COMPOUND -- the chart
            # sums the fields -- so it needs no stored column.
            "goal_or_assist": ["goals", "assists"], "goals_assists": ["goals", "assists"],
            "fouls_committed": "fouls_committed",
            # Goalkeeper markets. `saves` is on 4,516 MLS rows and 86 board
            # rows were rendering "No history" against it; the market has been
            # mapped for ligamx and lcup all along.
            "saves": "saves",
            "goals_allowed": "goals_conceded",
            # Bovada's card market, compound the same way ligamx maps it.
            "card_shown": ["yellow_cards", "red_cards"],
            # Kambi sends the raw key as the market name. `shots_on_target`
            # below already resolves to the same field; without this entry the
            # 21 kambi rows answer "not chartable" while identical rows from
            # another book chart.
            "sot": "sot",
            # CLOSED 2026-08-26. These five were held out because MLS carried 0
            # rows for them: ESPN's shallow ingest does not publish them and
            # FotMob had only ever been run for ligamx and lcup. `mls` was
            # configured in ingest_fotmob_soccer_logs.LEAGUES the whole time --
            # it was a run that had never happened, not a capability we lacked.
            #
            # Run: 9,679 rows from 314 fixtures, 8,955 resolved to the spine.
            # In `player_game_logs_all` now: tackles 8,955, passes 8,955,
            # clearances 8,955, chances_created 8,409, crosses 3,589.
            #
            # This also closes the settlement residue: 186 of the 322 MLS props
            # on these markets now have their OWN appearance covered, matched on
            # player AND match date rather than on the player existing somewhere.
            "tackles": "tackles",
            "clearances": "clearances",
            "chances_created": "chances_created",
            # PrizePicks "Shots Assisted" and Opta "chances created" are the same
            # stat, as already mapped for ligamx and lcup.
            "shots_assisted": "chances_created",
            "crosses": "crosses",
            # This is exact attempted passes from the provider-separated
            # RotoWire rows. FotMob's accurate/completed `passes` field is never
            # substituted for it.
            "passes_attempted": "passes_attempted",
            },
            # An earlier note here called these "FotMob-only" fields, which is
            # false about PUBLISHERS: eight days of the RotoWire relay archive
            # price Tackles 18, Clearances 50, Chances Created 57, Crosses 17 and
            # Passes Attempted 283. The separate RotoWire stats source now
            # supplies the attempted-pass game logs without changing FotMob's
            # accurate-pass semantics.
    # Leagues Cup. The stat keys are the ones ingest_soccer_logs actually writes
    # (see _STAT_ORDER), verified against real lcup rows rather than assumed.
    # `goal_or_assist` is a COMPOUND market: the chart sums the listed fields, so
    # it charts as goals+assists per game rather than needing a stored column.
    #
    # CORRECTED 2026-08-25: tackles, clearances, crosses, passes attempted and
    # shot assists were mapped to None here on the measurement "ESPN publishes
    # none of them, 0 of 1,640 log rows". That measured the SUMMARY endpoint,
    # which carries 14 per-player fields. The CORE api carries 108 for the same
    # fixture and publishes all five. The gap was the endpoint we asked, not the
    # publisher -- the exact rule stated at the top of ingest_soccer_logs.
    # `ingest_soccer_logs --deep` writes them; a row from a shallow run simply
    # lacks the key and charts as "no data" rather than as a zero.
    #
    # dribbles stays None because it is genuinely absent: the core api publishes
    # groundDuels and duelWinPct, which are NOT take-ons and must not stand in
    # for them.
    #
    # CORRECTED 2026-08-26: first_goal_scorer was None on the reasoning that it
    # is an ORDER market that no per-game stat answers. The ingest writes exactly
    # that stat -- `first_goal`, 1 when the player scored the opener and 0 when
    # he played and did not, derived from the published keyEvents -- so the
    # question was already answerable from the logs we hold. The claim described
    # the market rather than the stored row. It cost 1,249 board rows: 80 Liga MX
    # and 1,169 MLS first-goal props all rendered "No history", which is what a
    # market absent from this map looks like on the props tab.
    #
    # An absence still charts as no data rather than as a 0: a player who did not
    # appear has no row, and _PLAYED already drops the appearances=0 rows, so a
    # DNP never reads as "did not score first".
    # `/api/props` returns the PLAYER's league, so a Leagues Cup prop on a Liga
    # MX athlete asks the chart for `ligamx`, not `lcup`. There was no ligamx
    # entry at all, so every one of those rows answered "market not chartable"
    # and rendered "No history" -- while the MLS players on the same card
    # charted fine, because `mls` is in this map. Same markets, same stat keys:
    # one competition's props, two league labels reaching this table.
    "ligamx": {"goals": "goals", "assists": "assists", "shots": "shots",
               "shots_on_target": "sot", "shots_on_goal": "sot",
               "goal_or_assist": ["goals", "assists"], "goals_assists": ["goals", "assists"],
               "fouls_committed": "fouls_committed",
               "saves": "saves", "goals_allowed": "goals_conceded",
               "card_shown": ["yellow_cards", "red_cards"],
               "tackles": "tackles", "clearances": "clearances",
               "crosses": "crosses", "passes_attempted": "passes_attempted",
               "passes": "passes", "shots_assisted": "shots_assisted",
               # dribbles is answerable after all: FotMob publishes
             # `dribbles_succeeded` per appearance and ingest_fotmob_soccer_logs
             # merges it in. ESPN has groundDuels and duelWinPct, which are not
             # take-ons -- so this waited for a provider that measures the thing
             # rather than a near-miss field.
             "dribbles": "dribbles",
             # PrizePicks "Shots Assisted" and Opta "chances created" are the
             # same stat: a pass that leads to a shot. ESPN's shotAssists is
             # populated on 0 rows; FotMob's chances_created on 1,352.
             "shots_assisted": "chances_created",
             "chances_created": "chances_created",
             "interceptions": "interceptions",
             "first_goal_scorer": "first_goal"},
    "lcup": {"goals": "goals", "assists": "assists", "shots": "shots",
             "shots_on_target": "sot", "shots_on_goal": "sot",
             "goal_or_assist": ["goals", "assists"], "goals_assists": ["goals", "assists"],
             "fouls_committed": "fouls_committed",
             "saves": "saves", "goals_allowed": "goals_conceded",
             "card_shown": ["yellow_cards", "red_cards"],
             "tackles": "tackles", "clearances": "clearances",
             "crosses": "crosses", "passes_attempted": "passes_attempted",
             "passes": "passes", "shots_assisted": "shots_assisted",
             # dribbles is answerable after all: FotMob publishes
             # `dribbles_succeeded` per appearance and ingest_fotmob_soccer_logs
             # merges it in. ESPN has groundDuels and duelWinPct, which are not
             # take-ons -- so this waited for a provider that measures the thing
             # rather than a near-miss field.
             "dribbles": "dribbles",
             # PrizePicks "Shots Assisted" and Opta "chances created" are the
             # same stat: a pass that leads to a shot. ESPN's shotAssists is
             # populated on 0 rows; FotMob's chances_created on 1,352.
             "shots_assisted": "chances_created",
             "chances_created": "chances_created",
             "interceptions": "interceptions",
             "first_goal_scorer": "first_goal"},
    # UFCStats publishes the numeric values plus result and method on each
    # completed fighter row. The ingest materialises the four binary prop
    # actuals with the same ufc_actual() contract settlement uses.
    "ufc": {"significant_strikes": "sigStrikesLanded", "fight_time": "fight_time",
            "finishes": "finishes", "knockouts": "knockouts",
            "submissions": "submissions", "win_by_decision": "win_by_decision"},
    # Tennis match logs come from the official US Open point-by-point feed and
    # are read from their provider-separated table in routers/props.py.
    # total_sets is a match-level Bovada market (O/U 2.5, no player attribution) deferred from
    # _parse_tennis_props; listed here so the intent is explicit.
    # All six settle from countable point-history fields. Keep match-level
    # Bovada markets None because those contracts are not attributed to one
    # player log; the six Underdog player markets are chartable:
    #   aces -> aces, double_faults -> double_faults, games_won -> games_won,
    #   breakpoints_won -> breakpoints_won, points_won -> points_won,
    #   sets_won -> sets_won
    "atp": {"match_winner": "match_winner", "total_games": "total_games", "set_betting": None,
            "win_a_set": None, "total_sets": None,
            "aces": "aces", "double_faults": "double_faults",
            "games_won": "games_won", "breakpoints_won": "breakpoints_won",
            "points_won": "points_won", "sets_won": "sets_won"},
    "wta": {"match_winner": "match_winner", "total_games": "total_games", "set_betting": None,
            "win_a_set": None, "total_sets": None,
            "aces": "aces", "double_faults": "double_faults",
            "games_won": "games_won", "breakpoints_won": "breakpoints_won",
            "points_won": "points_won", "sets_won": "sets_won"},
}


def _base_market(m: str) -> str:
    return (m or "").split("___")[0].strip().lower()


# Sources that are ANONYMOUS chatter, not publishers: they feed the signal but
# are never served on the board and never become a card's receipt.
#
# X is NOT in this list (2026-08-10). Lumping it in with Bluesky meant 401
# collected posts — 126 of them real trades, injuries and staff moves from
# Schefter, Shams, Rapoport and Passan — were displayed nowhere at all. A vetted
# beat reporter is a publisher with a byline and a permalink; a random Bluesky
# account arguing about the cap is signal. Micah, 2026-08-10: "these posts we're
# getting might make more sense for the more news section."


# Export the underscore-prefixed helpers: `from _core import *` has to keep
# reaching them, and the default `import *` rule hides a leading underscore.
# _core.py does exactly this for the same reason.
__all__ = [n for n in dir() if not n.startswith("__")]
