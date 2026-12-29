"""Shared, versioned evidence for background pregame lead evaluations."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import sqlite3
from functools import lru_cache
from pathlib import Path

import story_lead


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode()).hexdigest()


class LeadInputs:
    def __init__(self, con, now):
        self.con = con
        self.now = now
        self.pending_histories = {}
        self.team_coverage = {}
        root = Path(__file__).resolve().parent
        files = ("home_lead_inputs.py", "story_lead.py", "routers/props.py", "core_markets.py", "nfl_prop_actuals.py")
        self.code = _digest([hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files])
        con.execute("""CREATE TABLE IF NOT EXISTS home_story_histories (
            league TEXT NOT NULL, player_id INTEGER NOT NULL, market TEXT NOT NULL,
            evidence TEXT NOT NULL, games TEXT NOT NULL, calculated_at TEXT NOT NULL,
            PRIMARY KEY(league, player_id, market)
        )""")
        story_lead._ensure(con)
        self.loaders = {**story_lead.LOADERS, "team_logs_through": self._team_through, "history": self._history}
        for name in ("game", "props", "last_final", "strength", "stakes", "provider_health"):
            self.loaders[name] = lru_cache(maxsize=None)(self.loaders[name])

    def _team_through(self, con, league, team):
        # The recent slice answers the common case for every team in one query. A club with
        # no recent box keeps the exact legacy lookup so an older date still describes the gap.
        if league not in self.team_coverage:
            since = (self.now - dt.timedelta(days=14)).date().isoformat()
            sql = "SELECT team, MAX(game_date) FROM {} WHERE league=? AND game_date>=? GROUP BY team"
            try:
                rows = con.execute(sql.format("player_game_logs_all"), (league, since)).fetchall()
            except sqlite3.OperationalError:
                rows = con.execute(sql.format("player_game_logs"), (league, since)).fetchall()
            self.team_coverage[league] = dict(rows)
        coverage = self.team_coverage[league]
        if team not in coverage:
            coverage[team] = story_lead.load_team_logs_through(con, league, team)
        return coverage[team]

    @lru_cache(maxsize=2048)
    def _player_evidence(self, league, player_id):
        from routers.props import _CHART_LOG_LEAGUES

        if league == "nfl":
            rows = self.con.execute("""SELECT p.*, s.gameday FROM player_game_logs p LEFT JOIN nfl_schedule s
                ON s.game_id=p.game_id AND s.season=p.season
                WHERE p.player_id=? AND p.league='nfl' ORDER BY p.id""", (player_id,))
        else:
            leagues = _CHART_LOG_LEAGUES.get(league, (league,))
            placeholders = ",".join("?" for _ in leagues)
            rows = self.con.execute(f"""SELECT * FROM player_game_logs_all
                WHERE player_id=? AND league IN ({placeholders})
                ORDER BY game_date, season, game_no, game_id, league""", (player_id, *leagues))
        return _digest([tuple(row) for row in rows])

    @lru_cache(maxsize=4096)
    def _market_evidence(self, league, player_id, market):
        player = self._player_evidence(league, player_id)
        if league != "nfl":
            return _digest((self.code, player))
        # These are the same supplemental DNP and proven-zero inputs the chart consumes.
        from nfl_prop_actuals import inactive_games, snap_zero_games

        zeros = [tuple(row) for row in snap_zero_games(self.con, player_id, market)]
        return _digest((self.code, player, sorted(inactive_games(self.con, player_id)), zeros))

    def _history(self, league, player_id, market, line):
        key = (league, player_id, market)
        if key not in self.pending_histories:
            evidence = self._market_evidence(*key)
            row = self.con.execute("""SELECT games FROM home_story_histories
                WHERE league=? AND player_id=? AND market=? AND evidence=?""", (*key, evidence)).fetchone()
            if row:
                games = json.loads(row[0])
            else:
                # The lead grades each past value against its own line. The chart's line-specific
                # hit flags would make identical appearances impossible to share across lines.
                history = story_lead.load_history(*key, line)
                games = [{k: v for k, v in game.items() if k != "hit"} for game in history.get("games", [])]
            self.pending_histories[key] = (evidence, games, row is None)
        return {"games": self.pending_histories[key][1]}

    def signature(self, con, league, game_id, game, now, L):
        start = story_lead._parse((game or {}).get("start_time"))
        if not start:
            return _digest((self.code, game))
        sides = (game.get("home") or {}, game.get("away") or {})
        teams = {side.get("abbrev") for side in sides} - {None}
        coverage = {team: (L["last_final"](con, league, team, start), L["team_logs_through"](con, league, team))
                    for team in sorted(teams)}
        excluded = story_lead.unusable_providers(L["provider_health"](con, league, now))
        props = story_lead._main_lines(L["props"](con, league, game_id, start), league, teams, excluded)
        props = [prop for prop in props if prop["captured"] <= now]
        histories = {(prop["player_id"], prop["market"]): self._market_evidence(league, prop["player_id"], prop["market"])
                     for prop in props}
        return _digest((self.code, start, game.get("state"), game.get("season"), story_lead._when_word(start, now),
                        [tuple(side.get(key) for key in ("abbrev", "name", "record")) for side in sides],
                        coverage, sorted(excluded), props, sorted(histories.items()),
                        story_lead._matchup_stakes(league, game, L) if props else []))

    def save_histories(self):
        stamp = story_lead._iso(self.now)
        with self.con:
            self.con.executemany("""INSERT INTO home_story_histories VALUES(?,?,?,?,?,?)
                ON CONFLICT(league, player_id, market) DO UPDATE SET evidence=excluded.evidence,
                    games=excluded.games, calculated_at=excluded.calculated_at""",
                ((*key, evidence, json.dumps(games), stamp)
                 for key, (evidence, games, changed) in self.pending_histories.items() if changed))
            self.con.execute("DELETE FROM home_story_histories WHERE calculated_at < ?",
                             (story_lead._iso(self.now - dt.timedelta(days=7)),))
