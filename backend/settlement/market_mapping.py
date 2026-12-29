#!/usr/bin/env python3
"""market_mapping.py — canonical market names, aliases, league→stat maps."""
from typing import Dict, Tuple, Optional

# ── Market → ESPN boxscore stat mapping ──────────────────────────
# (league, canonical_market) → (boxscore_category, stat_key)
# Canonical market = normalized form without player name suffix.
# boxscore_category = the statistics category name in ESPN's boxscore JSON
#   (e.g. "batting", "pitching", "defensive", "receiving", "passing", "rushing" etc.)
# stat_key = the field name inside that category (e.g. "SO", "H", "outs", "TB", "2B", "Pts", "Reb")

# ESPN MLB boxscore label sets (used to identify stat group when name is None)
_BATTING_LABELS  = {'AB', 'R', 'H', 'RBI', 'HR', 'BB', 'K', 'AVG', 'OBP', 'SLG', 'H-AB', '#P', 'TB', '2B', '3B', 'SB', 'CS'}
_PITCHING_LABELS = {'IP', 'H', 'R', 'ER', 'BB', 'K', 'HR', 'ERA', 'PC-ST', 'PC', 'SO', 'outs', 'BF'}
# The two sets share {BB, H, HR, K, R}, so membership in either proves nothing. Only
# the labels unique to one group identify it. See test_stat_group_identity.
_BATTING_ONLY = _BATTING_LABELS - _PITCHING_LABELS
_PITCHING_ONLY = _PITCHING_LABELS - _BATTING_LABELS

MARKET_STAT: Dict[Tuple[str, str], Tuple[str, str]] = {
    # ── MLB pitching ──
    ("mlb", "strikeouts"):    ("pitching", "K"),
    ("mlb", "hits_allowed"):  ("pitching", "H"),
    ("mlb", "outs"):          ("pitching", "outs"),
    ("mlb", "earned_runs"):   ("pitching", "ER"),
    ("mlb", "walks"):         ("pitching", "BB"),
    # ── MLB batting ──
    ("mlb", "total_bases"):           ("batting", "TB"),
    ("mlb", "hits_runs_rbis"):        (None, None),  # compound — sum H+R+RBI
    ("mlb", "home_run_any"):          ("batting", "HR"),
    ("mlb", "hit_any"):               ("batting", "H"),
    ("mlb", "rbi_any"):               ("batting", "RBI"),
    ("mlb", "run_any"):               ("batting", "R"),
    ("mlb", "stolen_base_any"):       ("batting", "SB"),
    ("mlb", "double_any"):            ("batting", "2B"),
    ("mlb", "triple_any"):            ("batting", "3B"),
    # ── NBA ──
    # NBA's stored ESPN box score publishes one unnamed statistics group with
    # `names` rather than `labels`. These fields cover the regular-season
    # markets while preseason ingestion remains limited to points and PRA.
    ("nba", "points"):        ("statistics", "PTS"),
    ("nba", "rebounds"):      ("statistics", "REB"),
    ("nba", "assists"):       ("statistics", "AST"),
    ("nba", "threes"):        ("statistics", "3PT"),
    ("nba", "blocks"):        ("statistics", "BLK"),
    ("nba", "steals"):        ("statistics", "STL"),
    ("nba", "turnovers"):     ("statistics", "TO"),
    ("nba", "field_goals_made"): ("statistics", "FG:made"),
    ("nba", "free_throws_made"): ("statistics", "FT:made"),
    # ── NFL ──
    ("nfl", "passing_yards"): ("passing", "Yds"),
    ("nfl", "passing_tds"):   ("passing", "TD"),
    ("nfl", "passing_touchdowns"): ("passing", "TD"),
    ("nfl", "interceptions_thrown"): ("passing", "INT"),
    ("nfl", "pass_completions"): ("passing", "C/ATT:made"),
    ("nfl", "pass_attempts"):    ("passing", "C/ATT:attempted"),
    ("nfl", "total_passing_attempts"): ("passing", "C/ATT:attempted"),
    ("nfl", "rushing_yards"): ("rushing", "Yds"),
    ("nfl", "rush_attempts"):  ("rushing", "CAR"),
    ("nfl", "total_rush_attempts"): ("rushing", "CAR"),
    ("nfl", "longest_rushing_attempt"): ("rushing", "LONG"),
    ("nfl", "receiving_yards"):("receiving", "Yds"),
    ("nfl", "receptions"):    ("receiving", "Rec"),
    ("nfl", "longest_reception"): ("receiving", "LONG"),
    ("nfl", "targets"):       ("receiving", "TGTS"),
    # The published label is TOT. It read "Tkl", which matches nothing, so every tackle
    # line on a player who appeared would have graded as zero.
    ("nfl", "tackles"):       ("defensive", "TOT"),
    ("nfl", "tackles_assists"): ("defensive", "TOT"),
    ("nfl", "solo_tackles"):  ("defensive", "SOLO"),
    ("nfl", "fumbles_lost"):  ("fumbles", "LOST"),
    ("nfl", "sacks"):         ("defensive", "SACKS"),
    ("nfl", "field_goals_made"):("kicking", "FG"),
    ("nfl", "extra_points_made"): ("kicking", "XP"),
    # Spellings one book uses. Entries here and not in MARKET_ALIASES, which every league
    # shares: an alias would also start grading college lines nobody has checked.
    ("nfl", "total_completions"): ("passing", "C/ATT:made"),
    ("nfl", "total_interceptions_thrown"): ("passing", "INT"),
    ("nfl", "total_rushing_attempts"): ("rushing", "CAR"),
    ("nfl", "total_longest_rushing_attempt_o/u"): ("rushing", "LONG"),
    ("nfl", "rushing_touchdowns"): ("rushing", "TD"),
    ("nfl", "receiving_touchdowns"): ("receiving", "TD"),
    # ── NCAAF ──
    # College football publishes the same site-boxscore groups as NFL, but the
    # RotoWire relay uses a slightly different market vocabulary. C/ATT is one
    # published cell, so the selector suffix tells the extractor which half is
    # the measured value instead of treating both markets as completions.
    ("ncaaf", "passing_yards"):       ("passing", "YDS"),
    ("ncaaf", "passing_touchdowns"):  ("passing", "TD"),
    ("ncaaf", "interceptions_thrown"): ("passing", "INT"),
    ("ncaaf", "pass_completions"):    ("passing", "C/ATT:made"),
    ("ncaaf", "pass_attempts"):       ("passing", "C/ATT:attempted"),
    ("ncaaf", "rushing_yards"):       ("rushing", "YDS"),
    ("ncaaf", "rushing_touchdowns"):  ("rushing", "TD"),
    ("ncaaf", "rush_attempts"):       ("rushing", "CAR"),
    ("ncaaf", "receiving_yards"):     ("receiving", "YDS"),
    ("ncaaf", "receiving_touchdowns"): ("receiving", "TD"),
    ("ncaaf", "receptions"):          ("receiving", "REC"),
    ("ncaaf", "field_goals_made"):    ("kicking", "FG"),
    ("ncaaf", "extra_points_made"):   ("kicking", "XP"),
    ("ncaaf", "kicking_points"):      ("kicking", "PTS"),
    # ── NHL ──
    # ESPN splits skaters into forwards and defenses. The synthetic skaters
    # group is present but empty, so the extractor expands this category into
    # both published groups. Goaltenders are published under goalies.
    ("nhl", "shots"):         ("skaters", "S"),
    ("nhl", "goals"):         ("skaters", "G"),
    ("nhl", "assists"):       ("skaters", "A"),
    ("nhl", "hits"):          ("skaters", "HT"),
    ("nhl", "faceoffs_won"):  ("skaters", "FW"),
    ("nhl", "time_on_ice"):   ("skaters", "TOI:minutes"),
    ("nhl", "blocked_shots"): ("skaters", "BS"),
    ("nhl", "saves"):         ("goalies", "SV"),
    ("nhl", "goals_allowed"): ("goalies", "GA"),
    ("nhl", "plus_minus"):    ("skaters", "+/-"),
}


_NFL_KICKING_POINTS = (
    ("kicking", "FG"), ("kicking", "FG"), ("kicking", "FG"), ("kicking", "XP"),
)

# NFL markets the box score has no cell for, graded from our play-by-play game log.
# Value: the key in player_game_logs.stats.
NFL_LOG_MARKETS = {"longest_pass_completion": "pass_long", "assisted_tackles": "def_tkl_ast"}

# Compounds are explicit component lists rather than invented stored keys.
# A football athlete missing from one component group recorded zero in that
# category; at least one component still has to identify the athlete.
COMPOUND_MARKET_STAT = {
    ("mlb", "hits_runs_rbis"): (
        ("batting", "H"), ("batting", "R"), ("batting", "RBI"),
    ),
    ("ncaaf", "passing_rushing_yards"): (
        ("passing", "YDS"), ("rushing", "YDS"),
    ),
    ("ncaaf", "rushing_receiving_yards"): (
        ("rushing", "YDS"), ("receiving", "YDS"),
    ),
    ("ncaaf", "rushing_receiving_touchdowns"): (
        ("rushing", "TD"), ("receiving", "TD"),
    ),
    ("ncaaf", "total_touchdowns"): (
        ("rushing", "TD"), ("receiving", "TD"),
        ("kickReturns", "TD"), ("puntReturns", "TD"),
        ("defensive", "TD"),
    ),
    ("nfl", "passing_rushing_yards"): (
        ("passing", "YDS"), ("rushing", "YDS"),
    ),
    ("nfl", "rushing_receiving_yards"): (
        ("rushing", "YDS"), ("receiving", "YDS"),
    ),
    ("nfl", "rushing_receiving_touchdowns"): (
        ("rushing", "TD"), ("receiving", "TD"),
    ),
    # Three per made field goal, one per extra point. Not the published PTS cell: on 7 of
    # 381 kicker lines in 2026 it contradicts the FG and XP cells beside it (Jake Moody,
    # week 12: FG 0/0, XP 2/2, PTS 3), and nflverse agrees with FG and XP every time.
    ("nfl", "kicking_points"): _NFL_KICKING_POINTS,
    ("nfl", "total_kicking_points"): _NFL_KICKING_POINTS,
    # A player touchdown is a score credited to the player, not a passing TD.
    ("nfl", "total_touchdowns"): (
        ("rushing", "TD"), ("receiving", "TD"),
        ("kickReturns", "TD"), ("puntReturns", "TD"),
        ("defensive", "TD"),
    ),
    ("nhl", "points"): (
        ("skaters", "G"), ("skaters", "A"),
    ),
    ("nba", "points_rebounds_assists"): (
        ("statistics", "PTS"),
        ("statistics", "REB"),
        ("statistics", "AST"),
    ),
}


def normalize_market(raw_market: str) -> str:
    """Strip player-specific suffix from Bovada-style market names.

    'total_bases___alec_bohm_(phi)' → 'total_bases'
    'total_hits,_runs_and_rbis___bryce_harper_(phi)' → 'total_hits,_runs_and_rbis'
    """
    import re
    # Remove double-underscore player suffix
    m = re.match(r'^(.+?)___.+$', raw_market)
    if m:
        return m.group(1).strip().rstrip('_')
    return raw_market.strip().lower().replace(' ', '_').replace('-', '_')


# Aliases from Bovada's market descriptions → canonical keys
MARKET_ALIASES = {
    "total_bases": "total_bases",
    "total_hits": "hit_any",
    "total_runs": "run_any",
    "total_rbis": "rbi_any",
    "total_doubles": "double_any",  # 2B not in ESPN basic labels — will return None (unmappable without expanded boxscore)
    "total_triples": "triple_any",
    "total_home_runs": "home_run_any",
    "total_stolen_bases": "stolen_base_any",
    "total_hits,_runs_and_rbis": "hits_runs_rbis",
    "total_strikeouts": "strikeouts",
    "total_hits_allowed": "hits_allowed",
    "total_pitcher_outs": "outs",
    "total_pitcher_walks": "walks",
    "total_earned_runs": "earned_runs",
    "total_walks": "walks",
    "total_points": "points",
    "total_rebounds": "rebounds",
    "total_assists": "assists",
    "total_threes": "threes",
    "total_blocks": "blocks",
    "total_steals": "steals",
    "total_turnovers": "turnovers",
    "total_made_3_points_shots": "threes",
    "total_made_3_point_shots": "threes",
    "field_goals_made": "field_goals_made",
    "total_field_goals_made": "field_goals_made",
    "fgm": "field_goals_made",
    "free_throws_made": "free_throws_made",
    "total_free_throws_made": "free_throws_made",
    "ftm": "free_throws_made",
    "pra": "points_rebounds_assists",
    "total_points_rebounds_assists": "points_rebounds_assists",
    "passing_yards": "passing_yards",
    "passing_tds": "passing_tds",
    # Bovada prices college passing TDs as total_passing_touchdowns while the
    # NCAAF map canonicalises passing_touchdowns. All 322 such props sat in the
    # unlinked Bovada population, so the missing alias was invisible until the
    # fixtures folded (2026-10-03); unaliased they would grade unmappable.
    "total_passing_touchdowns": "passing_touchdowns",
    "rushing_yards": "rushing_yards",
    "receiving_yards": "receiving_yards",
    "total_receptions": "receptions",
    "total_tackles": "tackles",
    "total_sacks": "sacks",
    "total_shots": "shots",
    "total_goals": "goals",
    "total_saves": "saves",
}


def resolve_market(league: str, raw_market: str) -> Optional[Tuple[str, str]]:
    """Resolve a raw market string → (boxscore_category, stat_key) for the league.
    Returns None if the market can't be mapped (should go to unmappable queue)."""
    canonical = normalize_market(raw_market)
    canonical = MARKET_ALIASES.get(canonical, canonical)
    direct = MARKET_STAT.get((league, canonical))
    if direct is not None:
        return direct
    if (league, canonical) in COMPOUND_MARKET_STAT:
        return (None, canonical)
    return None


def resolve_compound_market(league: str, raw_market: str):
    """Return the published component fields for a supported compound."""
    normalized = normalize_market(raw_market)
    canonical = MARKET_ALIASES.get(normalized, normalized)
    return COMPOUND_MARKET_STAT.get((league, canonical))
