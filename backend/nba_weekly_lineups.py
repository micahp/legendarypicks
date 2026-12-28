"""Pure NBA weekly contest rules. No persistence, HTTP, provider or scheduler I/O.

Callers must resolve publisher identities to canonical IDs and supply a complete,
versioned slate and eligibility snapshot. Scores are exact integer tenths of FP.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from collections.abc import Mapping, Iterable
from zone_info import ZoneInfo

SCORING_VERSION = "nba-fp-2025-08-23-v1"
# The owner's 2025-08-23 scoring decision; canonical ESPN NBA log keys.
WEIGHTS = {"PTS": 10, "REB": 12, "AST": 15, "STL": 30, "BLK": 30, "TO": -10}
POSITIONS = frozenset({"G", "F", "C", "PG", "SG", "SF", "PF"})
GAME_STATES = frozenset({"scheduled", "live", "final", "delayed", "postponed", "suspended", "void", "unknown"})

# NBA.com team rosters publish G-F/F-G and F-C/C-F combo positions, which the
# roster ingest stores as GF and FC. They are eligible at both adjacent slots.
# ESPN's broader G/F/C values and its PG/SG/SF/PF leaf values remain supported.
_POSITION_ELIGIBILITY = {
    "G": frozenset({"G"}), "PG": frozenset({"G"}), "SG": frozenset({"G"}),
    "GF": frozenset({"G", "F"}), "G-F": frozenset({"G", "F"}),
    "F-G": frozenset({"G", "F"}),
    "F": frozenset({"F"}), "SF": frozenset({"F"}), "PF": frozenset({"F"}),
    "FC": frozenset({"F", "C"}), "F-C": frozenset({"F", "C"}),
    "C-F": frozenset({"F", "C"}),
    "C": frozenset({"C"}),
}


def position_eligibility(position: str) -> frozenset[str]:
    """Map a published NBA roster position to grouped lineup slot eligibility.

    Uses the player position, not `position_group`: the published root group for
    GF is "Guard-Forward", while the lineup contract needs separate G and F
    eligibility. Unknown and unavailable positions fail closed.
    """
    key = str(position or "").strip().upper()
    try:
        return _POSITION_ELIGIBILITY[key]
    except KeyError as exc:
        raise ValueError(f"unsupported NBA player position: {position!r}") from exc


def instant(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("offset-aware timestamp required")
    return value.astimezone(timezone.utc)


def weekly_window(day: date, zone: str = "America/New_York") -> tuple[datetime, datetime]:
    """Monday-inclusive to next-Monday-exclusive, using local calendar boundaries."""
    if not isinstance(day, date) or isinstance(day, datetime):
        raise ValueError("local calendar date required")
    monday = day - timedelta(days=day.weekday())
    tz = ZoneInfo(zone)
    return (instant(datetime.combine(monday, time.min, tz)),
            instant(datetime.combine(monday + timedelta(days=7), time.min, tz)))


def _id(value: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError("nonempty canonical string ID required")
    return value


def _player_id(value: int) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("positive canonical player ID required")
    return value


def fantasy_tenths(stats: Mapping[str, int]) -> int:
    """Missing or malformed stats are not zeros; reject rather than invent points."""
    if not isinstance(stats, Mapping):
        raise ValueError("stats mapping required")
    for key in WEIGHTS:
        if type(stats.get(key)) is not int or stats[key] < 0:
            raise ValueError(f"missing or invalid NBA scoring stat: {key}")
    return sum(stats[key] * weight for key, weight in WEIGHTS.items())


@dataclass(frozen=True)
class Slot:
    id: str
    position: str

    def __post_init__(self):
        _id(self.id)
        if self.position not in POSITIONS:
            raise ValueError("unknown slot position")


# Explicit candidate policy, not a production contest configuration.
GROUPED_STARTERS = (Slot("G1", "G"), Slot("G2", "G"), Slot("F1", "F"), Slot("F2", "F"), Slot("C", "C"))


@dataclass(frozen=True)
class SlateGame:
    id: str
    start_at: datetime

    def __post_init__(self):
        _id(self.id)
        instant(self.start_at)


@dataclass(frozen=True)
class Candidate:
    player_id: int
    eligible_positions: frozenset[str]
    game_ids: tuple[str, ...]
    salary: int | None = None

    def __post_init__(self):
        _player_id(self.player_id)
        if (not isinstance(self.eligible_positions, frozenset) or not self.eligible_positions
                or not self.eligible_positions <= POSITIONS):
            raise ValueError("explicit published/reviewed position eligibility required")
        if not isinstance(self.game_ids, tuple) or not self.game_ids or len(set(self.game_ids)) != len(self.game_ids):
            raise ValueError("nonempty unique candidate game IDs required")
        for gid in self.game_ids:
            _id(gid)
        if self.salary is not None and (type(self.salary) is not int or self.salary < 0):
            raise ValueError("salary must be a nonnegative integer or unavailable")


@dataclass(frozen=True)
class Contest:
    id: str
    starts_at: datetime
    ends_at: datetime
    opens_at: datetime
    locks_at: datetime
    games: tuple[SlateGame, ...]
    candidates: tuple[Candidate, ...]
    slots: tuple[Slot, ...]
    salary_cap: int | None = None

    def __post_init__(self):
        _id(self.id)
        start, end, opens, locks = map(instant, (self.starts_at, self.ends_at, self.opens_at, self.locks_at))
        if not start < end or not opens < locks or locks >= end:
            raise ValueError("invalid contest time boundaries")
        if not all(isinstance(x, tuple) for x in (self.games, self.candidates, self.slots)):
            raise ValueError("immutable contest snapshot tuples required")
        game_ids = {g.id for g in self.games}
        if not game_ids or len(game_ids) != len(self.games):
            raise ValueError("nonempty unique published slate required")
        if any(not start <= instant(g.start_at) < end or locks > instant(g.start_at) for g in self.games):
            raise ValueError("game outside contest window or before lock")
        if not self.slots or len({s.id for s in self.slots}) != len(self.slots):
            raise ValueError("nonempty unique slot IDs required")
        if not self.candidates or len({c.player_id for c in self.candidates}) != len(self.candidates):
            raise ValueError("nonempty unique player pool required")
        if any(not set(c.game_ids) <= game_ids for c in self.candidates):
            raise ValueError("candidate game outside contest slate")
        if self.salary_cap is not None and (type(self.salary_cap) is not int or self.salary_cap < 0):
            raise ValueError("salary cap must be a nonnegative integer or disabled")

    def entries_open(self, now: datetime) -> bool:
        return instant(self.opens_at) <= instant(now) < instant(self.locks_at)

    def validate_lineup(self, picks: Mapping[str, int]) -> tuple[tuple[str, int], ...]:
        if not isinstance(picks, Mapping) or set(picks) != {s.id for s in self.slots}:
            raise ValueError("one player required in every configured slot")
        ids = [_player_id(picks[s.id]) for s in self.slots]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate player in lineup")
        pool = {c.player_id: c for c in self.candidates}
        if any(pid not in pool for pid in ids):
            raise ValueError("player not in locked eligible pool")
        for slot, pid in zip(self.slots, ids):
            if slot.position not in pool[pid].eligible_positions:
                raise ValueError(f"player is not eligible for slot {slot.id}")
        if self.salary_cap is not None:
            salaries = [pool[pid].salary for pid in ids]
            if any(s is None for s in salaries):
                raise ValueError("cannot validate cap: salary unavailable")
            if sum(salaries) > self.salary_cap:
                raise ValueError("salary cap exceeded")
        return tuple((s.id, pid) for s, pid in zip(self.slots, ids))

    def validate_submission(self, picks: Mapping[str, int], now: datetime):
        if not self.entries_open(now):
            raise ValueError("entries not open")
        return self.validate_lineup(picks)


@dataclass(frozen=True)
class PlayerLine:
    player_id: int
    stats: Mapping[str, int] | None
    did_not_play: bool = False

    def __post_init__(self):
        _player_id(self.player_id)
        if type(self.did_not_play) is not bool:
            raise ValueError("explicit DNP boolean required")
        if self.did_not_play and self.stats is not None and fantasy_tenths(self.stats) != 0:
            raise ValueError("DNP row contradicts scored stats")
        if self.did_not_play and self.stats is not None and any(self.stats[k] != 0 for k in WEIGHTS):
            raise ValueError("DNP row contains nonzero stats")


@dataclass(frozen=True)
class GameObservation:
    game_id: str
    state: str
    observed_at: datetime
    source: str
    players: tuple[PlayerLine, ...] = ()

    def __post_init__(self):
        _id(self.game_id)
        _id(self.source)
        instant(self.observed_at)
        if self.state not in GAME_STATES:
            raise ValueError("unrecognized normalized game state")
        if not isinstance(self.players, tuple) or len({p.player_id for p in self.players}) != len(self.players):
            raise ValueError("duplicate or mutable player rows")
        if self.players and self.state not in {"live", "final", "suspended"}:
            raise ValueError("nonplaying state cannot carry scoring rows")
        if self.state != "final" and any(p.did_not_play for p in self.players):
            raise ValueError("DNP requires final participation evidence")


@dataclass(frozen=True)
class Contribution:
    player_id: int
    game_id: str
    state: str
    points_tenths: int | None
    source: str | None
    observed_at: datetime | None


@dataclass(frozen=True)
class LineupScore:
    contributions: tuple[Contribution, ...]
    observed_tenths: int | None
    coverage_complete: bool
    final: bool


def _observations(contest: Contest, observations: Iterable[GameObservation], now: datetime):
    now = instant(now)
    games = {g.id: instant(g.start_at) for g in contest.games}
    latest = {}
    seen = {}
    latest_final = {}
    for obs in observations:
        if obs.game_id not in games:
            raise ValueError("observation outside contest slate")
        observed = instant(obs.observed_at)
        if observed > now:
            raise ValueError("future observation is not eligible")
        if obs.state in {"live", "final", "suspended"} and observed < games[obs.game_id]:
            raise ValueError("playing observation precedes scheduled start")
        key = (obs.game_id, observed)
        if key in seen and seen[key] != obs:
            raise ValueError("conflicting observations at the same instant")
        seen[key] = obs
        if obs.state == "final":
            latest_final[obs.game_id] = max(observed, latest_final.get(obs.game_id, observed))
        existing = latest.get(obs.game_id)
        if existing is None or instant(existing.observed_at) < observed:
            latest[obs.game_id] = obs
    for gid in latest_final:
        if latest[gid].state != "final":
            raise ValueError("final game regressed; require reviewed correction")
    return latest


def _score(contest, picks, latest, now, max_live_age, cache):
    roster = contest.validate_lineup(picks)
    pool = {c.player_id: c for c in contest.candidates}
    games = {g.id: g for g in contest.games}
    rows = []
    for _, pid in roster:
        for gid in pool[pid].game_ids:
            key = (pid, gid)
            if key in cache:
                rows.append(cache[key])
                continue
            obs = latest.get(gid)
            state, points = "unknown", None
            if obs is not None:
                state = obs.state
                if state == "scheduled" and now >= instant(games[gid].start_at):
                    state = "unknown"
                if state == "live" and now - instant(obs.observed_at) > max_live_age:
                    state = "stale"
                if state in {"live", "final", "suspended", "stale"}:
                    line = next((p for p in obs.players if p.player_id == pid), None)
                    if line is not None and line.did_not_play:
                        state, points = "dnp", 0
                    elif line is not None and line.stats is not None:
                        points = fantasy_tenths(line.stats)
                    elif state in {"live", "final"}:
                        state = "missing_stats"
            row = Contribution(pid, gid, state, points, obs.source if obs else None, obs.observed_at if obs else None)
            cache[key] = row
            rows.append(row)
    # Upcoming/delayed games need no stats yet. Missing evidence and stale/paused
    # observations are explicitly incomplete; never silently award zero.
    complete = all(r.state in {"scheduled", "delayed", "void"} or
                   (r.state in {"live", "final", "dnp"} and r.points_tenths is not None) for r in rows)
    final = all(r.state in {"final", "dnp", "void"} and
                (r.points_tenths is not None or r.state == "void") for r in rows)
    scored = [r.points_tenths for r in rows if r.points_tenths is not None]
    return LineupScore(tuple(rows), sum(scored) if scored else (0 if final else None), complete, final)


def score_lineup(contest: Contest, picks: Mapping[str, int], observations: Iterable[GameObservation],
                  *, now: datetime, max_live_age: timedelta) -> LineupScore:
    now = instant(now)
    if not isinstance(max_live_age, timedelta) or max_live_age <= timedelta(0):
        raise ValueError("positive live freshness budget required")
    return _score(contest, picks, _observations(contest, observations, now), now, max_live_age, {})


@dataclass(frozen=True)
class Standing:
    entry_id: str
    score: LineupScore
    rank: int | None


def leaderboard(contest: Contest, entries: Mapping[str, Mapping[str, int]],
                observations: Iterable[GameObservation], *, now: datetime,
                max_live_age: timedelta) -> tuple[Standing, ...]:
    """Competition ranks (1,1,3); withhold ranks before lock or on incomplete coverage."""
    now = instant(now)
    if not isinstance(max_live_age, timedelta) or max_live_age <= timedelta(0):
        raise ValueError("positive live freshness budget required")
    latest = _observations(contest, observations, now)
    cache = {}  # one contribution per canonical player/game across all entries
    scored = [(_id(eid), _score(contest, picks, latest, now, max_live_age, cache)) for eid, picks in entries.items()]
    publish = (now >= instant(contest.locks_at) and bool(scored)
               and all(s.coverage_complete for _, s in scored)
               and any(s.observed_tenths is not None for _, s in scored))
    if not publish:
        return tuple(Standing(eid, s, None) for eid, s in sorted(scored))
    # A roster with no started games has zero *earned so far*, not zero player
    # performance. Its individual pending points remain null.
    ordered = sorted(scored, key=lambda item: (-(item[1].observed_tenths or 0), item[0]))
    rank, previous = 0, None
    result = []
    for i, (eid, score) in enumerate(ordered, 1):
        earned = score.observed_tenths or 0
        if earned != previous:
            rank, previous = i, earned
        result.append(Standing(eid, score, rank))
    return tuple(result)


@dataclass(frozen=True)
class HistoricalGame:
    """One verified concluded player game; explicit DNP rows are zero, never absent rows."""
    game_id: str
    available_at: datetime
    line: PlayerLine

    def __post_init__(self):
        _id(self.game_id)
        instant(self.available_at)


@dataclass(frozen=True)
class HistoricalBaseline:
    player_id: int
    games_with_evidence: int
    appearances: int
    mean_points_when_played: float | None
    mean_points_per_observed_game: float | None


def historical_baseline(player_id: int, games: Iterable[HistoricalGame], *, cutoff: datetime) -> HistoricalBaseline:
    """Observed historical rates, not a calibrated weekly projection.

    Caller supplies a reconciled sample of verified final player/team games.
    Missing expected games must be handled by the data adapter, not set to zero.
    """
    _player_id(player_id)
    cutoff = instant(cutoff)
    played, observed, ids = [], [], set()
    for game in games:
        if game.line.player_id != player_id:
            raise ValueError("history contains a different player")
        if game.game_id in ids:
            raise ValueError("duplicate historical game")
        ids.add(game.game_id)
        if instant(game.available_at) > cutoff:
            raise ValueError("post-cutoff historical evidence")
        if game.line.did_not_play:
            observed.append(0)
        else:
            points = fantasy_tenths(game.line.stats)
            played.append(points)
            observed.append(points)
    return HistoricalBaseline(player_id, len(observed), len(played),
                              sum(played) / (10 * len(played)) if played else None,
                              sum(observed) / (10 * len(observed)) if observed else None)
