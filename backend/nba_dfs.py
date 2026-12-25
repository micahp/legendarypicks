"""NBA daily fantasy (DraftKings-style classic) rules. Pure: no database, HTTP or clock.

THE GAME. One slate per Eastern calendar day: every NBA game that day. A lineup is eight players in
the slots PG, SG, SF, PF, C, G (PG or SG), F (SF or PF) and UTIL (anyone), under a $50,000 salary
cap, with players from at least two different games. These are the DraftKings NBA classic rules as
the independent guides describe them (docs/specifications/NBA-DAILY-FANTASY.md lists the sources).

LOCKS AND LATE SWAP. Each player locks at his own game's scheduled tip. A new lineup can be entered
until the slate's first tip. After that an existing lineup can still swap any player whose game has
not started, for a player whose game has not started, as long as the cap and the slot rules still
hold. A locked player cannot move or leave.

SCORING (DraftKings NBA classic): point +1, made three +0.5, rebound +1.25, assist +1.5, steal +2,
block +2, turnover -0.5, double-double +1.5, triple-double +3 (a triple-double also counts as a
double-double). Double and triple use points, rebounds, assists, steals and blocks. All arithmetic is
exact integer hundredths of a fantasy point.

EVIDENCE. A player's points come only from a stored observation of his game. A game that has tipped
with no read, a stale live read or a line without stats is never scored as zero: it is marked and
ranks are withheld until it is in. A final read that proves the player did not play is zero.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from collections.abc import Iterable, Mapping
from zone_info import ZoneInfo

from nba_weekly_lineups import GameObservation, instant

SCORING_VERSION = "dk-nba-classic-v1"
ZONE = "America/New_York"
SALARY_CAP = 50_000
MIN_GAMES = 2
LEAVES = ("PG", "SG", "SF", "PF", "C")
SLOTS = ("PG", "SG", "SF", "PF", "C", "G", "F", "UTIL")
SLOT_ACCEPTS = {
    "PG": frozenset({"PG"}), "SG": frozenset({"SG"}), "SF": frozenset({"SF"}),
    "PF": frozenset({"PF"}), "C": frozenset({"C"}),
    "G": frozenset({"PG", "SG"}), "F": frozenset({"SF", "PF"}), "UTIL": frozenset(LEAVES),
}
# Hundredths of a fantasy point per stat.
WEIGHTS = {"PTS": 100, "3PM": 50, "REB": 125, "AST": 150, "STL": 200, "BLK": 200, "TO": -50}
DOUBLE_DOUBLE = 150
TRIPLE_DOUBLE = 300
DOUBLE_STATS = ("PTS", "REB", "AST", "STL", "BLK")
STAT_KEYS = tuple(WEIGHTS)


class RuleError(ValueError):
    """A lineup the rules refuse. `code` names the rule so the API can answer precisely."""

    def __init__(self, message: str, code: str = "invalid"):
        super().__init__(message)
        self.code = code


# --- positions ------------------------------------------------------------------------------------

_ROSTER_FALLBACK = {"G": ("PG", "SG"), "F": ("SF", "PF"), "C": ("C",), "GF": ("SG", "SF"),
                    "G-F": ("SG", "SF"), "F-G": ("SG", "SF"), "FC": ("PF", "C"), "F-C": ("PF", "C"),
                    "C-F": ("PF", "C")}
_ESPN_BROAD = {"G": ("PG", "SG"), "F": ("SF", "PF")}
_COMBO_PAIRS = {"GF": {"SG": "SF", "SF": "SG"}, "G-F": {"SG": "SF", "SF": "SG"}, "F-G": {"SG": "SF", "SF": "SG"},
                "FC": {"PF": "C", "C": "PF"}, "F-C": {"PF": "C", "C": "PF"}, "C-F": {"PF": "C", "C": "PF"}}


def eligible_positions(espn_position: str | None, roster_position: str | None) -> tuple[str, ...]:
    """Daily-fantasy positions for one player.

    ESPN's position (PG, SG, SF, PF, C, or the broad G and F) decides. When nba.com's published roster
    lists the player at a guard-forward or forward-center combo, the adjacent position across that
    combo is added (SG with G-F also plays SF; C with F-C also plays PF). With no ESPN position the
    nba.com position alone decides: G is PG/SG, F is SF/PF, G-F is SG/SF, F-C is PF/C. Anything else is
    refused rather than guessed.
    """
    espn = str(espn_position or "").strip().upper()
    roster = str(roster_position or "").strip().upper()
    if espn in LEAVES:
        out = {espn}
        extra = _COMBO_PAIRS.get(roster, {}).get(espn)
        if extra:
            out.add(extra)
    elif espn in _ESPN_BROAD:
        out = set(_ESPN_BROAD[espn])
    elif roster in _ROSTER_FALLBACK:
        out = set(_ROSTER_FALLBACK[roster])
    else:
        raise RuleError(f"no usable position for player (ESPN {espn_position!r}, roster {roster_position!r})",
                        "position")
    return tuple(p for p in LEAVES if p in out)


def position_label(positions: Iterable[str]) -> str:
    return "/".join(p for p in LEAVES if p in set(positions))


# --- scoring --------------------------------------------------------------------------------------

def fantasy_hundredths(stats: Mapping[str, int]) -> int:
    """DraftKings points in hundredths. Missing or malformed stats are refused, never zeroed."""
    if not isinstance(stats, Mapping):
        raise ValueError("stats mapping required")
    for key in STAT_KEYS:
        if type(stats.get(key)) is not int or stats[key] < 0:
            raise ValueError(f"missing or invalid stat: {key}")
    total = sum(stats[k] * w for k, w in WEIGHTS.items())
    tens = sum(1 for k in DOUBLE_STATS if stats[k] >= 10)
    if tens >= 2:
        total += DOUBLE_DOUBLE
    if tens >= 3:
        total += TRIPLE_DOUBLE
    return total


def bonus_label(stats: Mapping[str, int]) -> str | None:
    tens = sum(1 for k in DOUBLE_STATS if stats.get(k, 0) >= 10)
    return "TD" if tens >= 3 else ("DD" if tens >= 2 else None)


# --- slate ----------------------------------------------------------------------------------------

def slate_window(day: date, zone: str = ZONE) -> tuple[datetime, datetime]:
    """Midnight to midnight on one Eastern calendar day."""
    if not isinstance(day, date) or isinstance(day, datetime):
        raise ValueError("calendar date required")
    tz = ZoneInfo(zone)
    return (instant(datetime.combine(day, time.min, tz)),
            instant(datetime.combine(day + timedelta(days=1), time.min, tz)))


def slate_id(day: date) -> str:
    return f"nba-dfs-{day.isoformat()}"


@dataclass(frozen=True)
class Game:
    id: str
    start_at: datetime


@dataclass(frozen=True)
class Player:
    player_id: int
    positions: tuple[str, ...]
    game_id: str
    salary: int
    team: str = ""

    def __post_init__(self):
        if type(self.player_id) is not int or self.player_id <= 0:
            raise ValueError("positive player id required")
        if not self.positions or not set(self.positions) <= set(LEAVES):
            raise ValueError("player positions must be PG, SG, SF, PF or C")
        if type(self.salary) is not int or self.salary <= 0:
            raise ValueError("positive salary required")


@dataclass(frozen=True)
class Slate:
    id: str
    games: tuple[Game, ...]
    players: tuple[Player, ...]
    salary_cap: int = SALARY_CAP
    _pool: dict = field(default=None, compare=False, repr=False)
    _starts: dict = field(default=None, compare=False, repr=False)

    def __post_init__(self):
        if not self.games:
            raise ValueError("a slate needs at least one game")
        starts = {g.id: instant(g.start_at) for g in self.games}
        if len(starts) != len(self.games):
            raise ValueError("duplicate game in slate")
        pool = {}
        for p in self.players:
            if p.game_id not in starts:
                raise ValueError("player's game is not on this slate")
            if p.player_id in pool:
                raise ValueError("player listed twice")
            pool[p.player_id] = p
        object.__setattr__(self, "_pool", pool)
        object.__setattr__(self, "_starts", starts)

    @property
    def first_lock(self) -> datetime:
        return min(self._starts.values())

    @property
    def last_lock(self) -> datetime:
        return max(self._starts.values())

    def player(self, player_id: int) -> Player:
        try:
            return self._pool[player_id]
        except KeyError:
            raise RuleError("That player is not in this slate's pool", "not_in_pool") from None

    def game_start(self, player_id: int) -> datetime:
        return self._starts[self.player(player_id).game_id]

    def locked(self, player_id: int, now: datetime) -> bool:
        return instant(now) >= self.game_start(player_id)

    def validate_lineup(self, picks: Mapping[str, int]) -> dict[str, int]:
        if not isinstance(picks, Mapping) or set(picks) != set(SLOTS):
            missing = [s for s in SLOTS if not isinstance(picks, Mapping) or s not in picks]
            raise RuleError("Fill every slot: " + ", ".join(missing) if missing else "Unknown slot in lineup",
                            "incomplete")
        ids = [picks[s] for s in SLOTS]
        if any(type(pid) is not int for pid in ids):
            raise RuleError("Each slot needs a player id", "invalid")
        if len(set(ids)) != len(ids):
            raise RuleError("A player can only be in one slot", "duplicate")
        for slot in SLOTS:
            player = self.player(picks[slot])
            if not SLOT_ACCEPTS[slot] & set(player.positions):
                raise RuleError(f"{position_label(player.positions)} cannot play {slot}", "slot")
        total = sum(self.player(pid).salary for pid in ids)
        if total > self.salary_cap:
            raise RuleError(f"Salary ${total:,} is over the ${self.salary_cap:,} cap", "cap")
        if len({self.player(pid).game_id for pid in ids}) < MIN_GAMES:
            raise RuleError("Use players from at least two different games", "games")
        return {s: picks[s] for s in SLOTS}

    def validate_save(self, picks: Mapping[str, int], previous: Mapping[str, int] | None, now: datetime,
                      blocked: Mapping[int, str] | None = None) -> dict[str, int]:
        """Check a new lineup or a late swap at `now`. `blocked` maps a player id to why it cannot be
        added (an official Out designation). A blocked player already in that slot may stay."""
        now = instant(now)
        blocked = blocked or {}
        if previous is None and now >= self.first_lock:
            raise RuleError("Entries closed at the first tip-off; late swap is only for lineups entered "
                            "before it", "entries_closed")
        if now >= self.last_lock:
            raise RuleError("Every game on this slate has started; lineups are locked", "locked")
        if not isinstance(picks, Mapping):
            raise RuleError("Lineup required", "invalid")
        previous = dict(previous or {})
        for slot in SLOTS:
            new, old = picks.get(slot), previous.get(slot)
            if old is not None and self.locked(old, now) and new != old:
                raise RuleError(f"{slot} is locked: that player's game has started", "slot_locked")
            if new is None or new == old:
                continue
            if type(new) is int and new in self._pool and self.locked(new, now):
                raise RuleError(f"That player's game has started; he can't be added at {slot}", "player_locked")
            if new in blocked:
                raise RuleError(f"That player is {blocked[new]} for this game and can't be added", "out")
        return self.validate_lineup(picks)


# --- live scoring ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Contribution:
    slot: str
    player_id: int
    game_id: str
    state: str
    points: int | None  # hundredths
    stats: Mapping[str, int] | None
    observed_at: datetime | None
    source: str | None


@dataclass(frozen=True)
class EntryScore:
    contributions: tuple[Contribution, ...]
    points: int | None  # hundredths earned so far
    complete: bool       # every started player's evidence is in and fresh
    final: bool


def latest_observations(slate: Slate, observations: Iterable[GameObservation], now: datetime) -> dict:
    now = instant(now)
    latest = {}
    for obs in observations:
        if obs.game_id not in slate._starts:
            raise ValueError("observation outside the slate")
        observed = instant(obs.observed_at)
        if observed > now:
            continue
        current = latest.get(obs.game_id)
        if current is None or instant(current.observed_at) < observed:
            latest[obs.game_id] = obs
    return latest


def _contribution(slate, slot, pid, latest, now, max_live_age, cache):
    if pid in cache:
        c = cache[pid]
        return Contribution(slot, *c)
    player = slate.player(pid)
    gid = player.game_id
    obs = latest.get(gid)
    state, points, stats = "unknown", None, None
    if obs is not None:
        state = obs.state
        if state == "scheduled" and now >= slate._starts[gid]:
            state = "unknown"
        if state == "live" and now - instant(obs.observed_at) > max_live_age:
            state = "stale"
        if state in {"live", "final", "suspended", "stale"}:
            line = next((p for p in obs.players if p.player_id == pid), None)
            if line is not None and line.did_not_play:
                state, points, stats = "dnp", 0, None
            elif line is not None and line.stats is not None:
                try:
                    points, stats = fantasy_hundredths(line.stats), dict(line.stats)
                except ValueError:
                    state = "missing_stats"
            elif state in {"live", "final"}:
                state = "missing_stats"
    elif now < slate._starts[gid]:
        state = "scheduled"
    rest = (pid, gid, state, points, stats, obs.observed_at if obs else None, obs.source if obs else None)
    cache[pid] = rest
    return Contribution(slot, *rest)


def score_entry(slate: Slate, picks: Mapping[str, int], latest: Mapping[str, GameObservation], *,
                now: datetime, max_live_age: timedelta, cache: dict | None = None) -> EntryScore:
    now = instant(now)
    cache = {} if cache is None else cache
    rows = tuple(_contribution(slate, s, picks[s], latest, now, max_live_age, cache) for s in SLOTS)
    complete = all(r.state in {"scheduled", "delayed", "void", "postponed"} or
                   (r.state in {"live", "final", "dnp"} and r.points is not None) for r in rows)
    final = all(r.state in {"final", "dnp", "void", "postponed"} for r in rows)
    known = [r.points for r in rows if r.points is not None]
    return EntryScore(rows, sum(known) if known else (0 if complete else None), complete, final)


@dataclass(frozen=True)
class Standing:
    entry_id: str
    score: EntryScore
    rank: int | None


def leaderboard(slate: Slate, entries: Mapping[str, Mapping[str, int]], observations: Iterable[GameObservation],
                *, now: datetime, max_live_age: timedelta) -> tuple[Standing, ...]:
    """Live competition ranks (1, 1, 3) from the first tip. Withheld before it, and while any entered
    player's started game has no fresh evidence (a missing read is never a zero)."""
    now = instant(now)
    latest = latest_observations(slate, observations, now)
    cache: dict = {}
    scored = [(eid, score_entry(slate, picks, latest, now=now, max_live_age=max_live_age, cache=cache))
              for eid, picks in entries.items()]
    if now < slate.first_lock or not scored or not all(s.complete for _, s in scored):
        return tuple(Standing(eid, s, None) for eid, s in scored)
    ordered = sorted(scored, key=lambda item: (-(item[1].points or 0), item[0]))
    out, rank, previous = [], 0, None
    for i, (eid, score) in enumerate(ordered, 1):
        if score.points != previous:
            rank, previous = i, score.points
        out.append(Standing(eid, score, rank))
    return tuple(out)


# --- salaries -------------------------------------------------------------------------------------

MIN_SALARY = 3_000
MAX_SALARY = 11_000
SALARY_STEP = 100
POINTS_PER_THOUSAND = 5.0  # $1,000 of salary per 5 fantasy points per game


def salary_for(fppg: float | None) -> int:
    """Salary from recent DraftKings points per game: $200 a point, in $100 steps, $3,000 to $11,000.
    A player with no recent game gets the minimum."""
    if fppg is None or fppg <= 0:
        return MIN_SALARY
    raw = fppg * 1000 / POINTS_PER_THOUSAND
    stepped = int(round(raw / SALARY_STEP)) * SALARY_STEP
    return max(MIN_SALARY, min(MAX_SALARY, stepped))
