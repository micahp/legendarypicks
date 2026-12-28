"""espn_client.scoreboard -- normalized scoreboards for every league shape.

`games()` and `scoreboard_raw()` share one fetch (the raw document also carries
`leagues[0].calendar`, which the ingest reads to know when a league plays).
Tennis returns tournaments as events with matches nested in groupings;
UFC returns events with fights directly; soccer (wc/lcup/mls) carries group
context, draws, extra time and penalties; everything else is team-vs-team.

Internal calls to shared public names (`_check`, `_get`, `scoreboard_raw`)
resolve through the `espn_client` package object at call time so that
monkeypatching `espn_client._get` (as the test suite does) keeps working the
way it did when this was a single module.
"""
import datetime as _dt
import re as _re

import espn_client

# ---------------------------------------------------------------------------
# Major tournament filter -- Grand Slams, Masters/1000s, 500s, 250s and year-end Finals. Singles only.
# Substrings matched case-insensitively against ESPN's event shortName.
# ---------------------------------------------------------------------------
# Canonical keys -- each tuple is (canonical_name, espn_name_substrings)
_ATP_MAJORS = [
    # Grand Slams
    ("Australian Open",        ["Australian Open"]),
    ("French Open",            ["Roland Garros", "French Open"]),
    ("Wimbledon",              ["Wimbledon"]),
    ("US Open",                ["US Open"]),
    # Masters 1000
    ("Indian Wells",           ["BNP Paribas Open"]),
    ("Miami Open",             ["Miami Open"]),
    ("Monte-Carlo Masters",    ["Monte-Carlo Masters"]),
    ("Madrid Open",            ["Mutua Madrid Open"]),
    ("Italian Open",           ["Italian Open", "Internazionali BNL d'Italia"]),
    ("Canadian Open",          ["National Bank Open", "Omnium Banque Nationale",
                                "Rogers Cup", "Canadian Open"]),
    ("Cincinnati Open",        ["Cincinnati Open", "Western & Southern Open"]),
    ("Shanghai Masters",       ["Rolex Shanghai Masters", "Shanghai Masters"]),
    ("Paris Masters",          ["Rolex Paris Masters", "Paris Masters"]),
    # ATP 500s Kalshi lists and the competition trades. ATP China Open (Beijing) is a 500, so the
    # 1000-only list dropped it while WTA's China Open (a 1000) passed: added 2026-10-04.
    ("China Open",             ["China Open"]),
    # ATP 500 singles, 2026 (16 events). The tier comes from the ATP calendar as reported by
    # toomanyrackets.com/atp-500-tournaments; each alias is the ESPN shortName observed on the
    # scoreboard for that week on 2026-02-10 to 2026-10-27. Added 2026-10-18 with the multi-draw store.
    ("Dallas Open",            ["Nexo Dallas Open"]),
    ("Rotterdam Open",         ["ABN Amro Open"]),
    ("Qatar ExxonMobil Open",  ["Qatar ExxonMobil Open"]),
    ("Rio Open",               ["Rio Open"]),
    ("Acapulco Open",          ["Abierto Mexicano Telcel"]),
    ("Dubai",                  ["Dubai Duty Free Tennis Championships"]),
    ("Barcelona Open",         ["Barcelona Open"]),
    ("Munich Open",            ["BMW Open"]),
    ("Hamburg Open",           ["Hamburg Open"]),
    ("Halle Open",             ["Terra Wortmann Open"]),
    ("Queen's Club",           ["HSBC Championships"]),
    ("Washington",             ["Mubadala DC Open"]),
    ("Tokyo Open",             ["Kinoshita Group Japan Open"]),
    ("Vienna Open",            ["Erste Bank Open"]),
    ("Basel",                  ["Swiss Indoors Basel"]),
    # ATP 250 singles, 2026 (29 events). Tiers from the ATP's 2026 calendar (atptour.com, "what is the 2026
    # atp tour calendar"). Each alias is the ESPN shortName on the 2026 ATP season list. An event on the same
    # ESPN id as a 500 or a WTA event shares its canonical name. Added 2026-10-21; docs/TENNIS-COVERAGE.md section 2c.
    ("Brisbane International",  ["Brisbane International presented by ANZ"]),
    ("Hong Kong Tennis Open",   ["Bank of China Hong Kong Tennis Open"]),
    ("Adelaide International",  ["Adelaide International"]),
    ("ASB Classic",             ["ASB Classic"]),
    ("Open Occitanie",          ["Open Occitanie"]),
    ("Argentina Open",          ["IEB+ Argentina Open"]),
    ("Delray Beach Open",       ["Delray Beach Open"]),
    ("Chile Open",              ["BCI Seguros Chile Open"]),
    ("Tiriac Open",             ["Tiriac Open presented by UniCredit Bank"]),
    ("US Men's Clay Court Championship", ["Fayez Sarofim & Co. U.S. Men's Clay Court Championship"]),
    ("Grand Prix Hassan II",    ["Grand Prix Hassan II"]),
    ("Geneva Open",             ["Gonet Geneva Open"]),
    ("Boss Open",               ["Boss Open"]),
    ("Libéma Open",             ["Libéma Open"]),
    ("Mallorca Championships",  ["Vanda Pharmaceuticals Mallorca Championships"]),
    ("Eastbourne Open",         ["Lexus Eastbourne Open"]),
    ("Nordea Open",             ["Nordea Open"]),
    ("Gstaad Open",             ["EFG Swiss Open Gstaad"]),
    ("Umag Open",               ["Plava Laguna Croatia Open Umag"]),
    ("Generali Open",           ["Generali Open"]),
    ("Estoril Open",            ["Millennium Estoril Open"]),
    ("Mifel Tennis Open",       ["Mifel Tennis Open by Telcel Oppo"]),
    ("Winston-Salem Open",      ["Winston-Salem Open"]),
    ("Chengdu Open",            ["Chengdu Open"]),
    ("Hangzhou Open",           ["AITO Hangzhou Open"]),
    ("Almaty Open",             ["Almaty Open"]),
    ("Brussels Open",           ["BNP Paribas Fortis European Open"]),
    ("Lyon Open",               ["Grand Prix Auvergne-Rhône-Alpes"]),
    ("Stockholm Open",          ["Bybit Stockholm Open"]),
    # Finals
    ("ATP Finals",             ["ATP Finals", "Nitto ATP Finals", "ATP World Tour Finals"]),
]

_WTA_MAJORS = [
    # Grand Slams (same as ATP)
    ("Australian Open",        ["Australian Open"]),
    ("French Open",            ["Roland Garros", "French Open"]),
    ("Wimbledon",              ["Wimbledon"]),
    ("US Open",                ["US Open"]),
    # WTA 1000
    ("Qatar Open",             ["Qatar TotalEnergies Open", "Qatar Open", "Qatar Total Open"]),
    ("Dubai",                  ["Dubai Duty Free Tennis Championships", "Dubai Tennis Championships"]),
    ("Indian Wells",           ["BNP Paribas Open"]),
    ("Miami Open",             ["Miami Open"]),
    ("Madrid Open",            ["Mutua Madrid Open"]),
    ("Italian Open",           ["Italian Open", "Internazionali BNL d'Italia"]),
    ("Canadian Open",          ["National Bank Open", "Omnium Banque Nationale", "Canadian Open"]),
    ("Cincinnati Open",        ["Cincinnati Open"]),
    ("China Open",             ["China Open"]),
    ("Wuhan Open",             ["Wuhan Open"]),
    # WTA 500 singles, 2026 (17 events). The tier comes from tennis-db.com/wta/tournaments.md and the WTA's
    # 2026 calendar announcement. Each alias is the ESPN shortName observed on the scoreboard for that week
    # (2026-01-05 to 2026-10-27). Washington shares ESPN's event id with the ATP 500, so its alias matches both.
    ("Brisbane International",  ["Brisbane International"]),
    ("Adelaide International",  ["Adelaide International"]),
    ("Abu Dhabi Open",          ["Abu Dhabi Open"]),
    ("Mérida Open",             ["Mérida Open"]),
    ("Charleston Open",         ["Charleston Open"]),
    ("Linz Open",               ["Upper Austria Ladies Linz"]),
    ("Stuttgart Open",          ["Porsche Tennis Grand Prix"]),
    ("Strasbourg Open",         ["Internationaux de Strasbourg"]),
    ("Queen's Club",            ["The HSBC Championships"]),
    ("Berlin Open",             ["Berlin Tennis Open"]),
    ("Bad Homburg Open",        ["Bad Homburg Open"]),
    ("Washington",              ["Mubadala DC Open"]),
    ("Monterrey Open",          ["Abierto GNP Seguros"]),
    ("Guadalajara Open",        ["Guadalajara Open"]),
    ("Singapore Tennis Open",   ["Singapore Tennis Open"]),
    ("Ningbo Open",             ["Ningbo Open"]),
    ("Pan Pacific Open",        ["Toray Pan Pacific Open"]),
    # WTA 250 singles, 2026 (22 events). Tiers from the Wikipedia 2026 WTA Tour calendar and tennis-db's WTA list,
    # which agree on all 22. Jiangxi Open is on tennis-db only, and ESPN does not publish a November Jiangxi
    # event in 2026, so it is not tracked. Each alias is the ESPN shortName on the 2026 WTA season list.
    # Added 2026-10-21; docs/TENNIS-COVERAGE.md section 2c.
    ("ASB Classic",             ["ASB Classic"]),
    ("Hobart International",    ["Hobart International"]),
    ("Ostrava Open",            ["Ostrava Open"]),
    ("Transylvania Open",       ["Transylvania Open powered by Kaufland"]),
    ("ATX Open",                ["ATX Open"]),
    ("Bogotá Open",             ["Copa Colsanitas Colsubsidio"]),
    ("Rouen Open",              ["Open Capfinances Rouen Métropole"]),
    ("Morocco Open",            ["Grand Prix Son Altesse Royale"]),
    ("Libéma Open",             ["Libéma Open"]),
    ("Nottingham Open",         ["Lexus Nottingham Open"]),
    ("Eastbourne Open",         ["Lexus Eastbourne Open"]),
    ("Iași Open",               ["Unicredit Iasi Open"]),
    ("Athens Open",             ["Vanda Pharmaceuticals Athens Open"]),
    ("Hamburg Ladies Open",     ["MSC Hamburg Ladies Open"]),
    ("Prague Open",             ["Livesport Prague Open"]),
    ("Memphis Classic",         ["Memphis Classic"]),
    ("São Paulo Open",          ["SP Open"]),
    ("Korea Open",              ["Korea Open"]),
    ("Japan Women's Open",      ["Kinoshita Group Japan Open"]),
    ("Guangzhou Open",          ["Guangzhou Open"]),
    ("Hong Kong Open",          ["Prudential Hong Kong Tennis Open"]),
    ("Chennai Open",            ["Chennai Open"]),
    # Finals
    ("WTA Finals",             ["WTA Finals", "WTA Championships"]),
]


def major_for_event(league: str, event_short_name):
    """Canonical name of the tracked major this ESPN event is, or None.

    The single source of truth for what we cover. `_is_major` and the projection
    surface map both go through here, so the coverage list and the surface list
    cannot drift apart.
    """
    if league not in ("atp", "wta"):
        return None
    maj = _ATP_MAJORS if league == "atp" else _WTA_MAJORS
    name_lower = (event_short_name or "").lower()
    for canonical, aliases in maj:
        for alias in aliases:
            if alias.lower() in name_lower:
                return canonical
    return None


def _is_major(league: str, event_short_name: str) -> bool:
    """True if this ESPN event is one of the tracked tournaments in the lists above."""
    return major_for_event(league, event_short_name) is not None


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _iso(text):
    """ESPN timestamp -> aware datetime, or None. Never raises.

    ESPN writes `2026-11-09T04:59Z` -- a trailing `Z` and no seconds. Python 3.8
    (the dev venv; the image is 3.11) rejects the `Z`, so it is rewritten the
    same way the rest of this module already does it.
    """
    if not text:
        return None
    try:
        return _dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def neighbor_dates(date_text):
    """Return an ESPN scoreboard date followed by its previous and next day.

    Book/game dates are often UTC while ESPN indexes US events by the local card
    or slate date.  UFC cards routinely cross midnight UTC, so both linking and
    later competition lookup must use this exact same window.
    """
    try:
        base = _dt.date.fromisoformat(str(date_text))
    except (TypeError, ValueError):
        return [date_text]
    return [base.isoformat(),
            (base - _dt.timedelta(days=1)).isoformat(),
            (base + _dt.timedelta(days=1)).isoformat()]


def _football_situation(competition, side_of):
    """The live football state ESPN already sends on the scoreboard, or None.

    The scoreboard response we fetch for scores carries `competitions[0].situation`
    for an in-progress football game; until 2026-10-03 every field of it was dropped
    here. Copied as published, with two conversions stated plainly:

      * `yardLine` is yards from the HOME team's goal line (measured on six live
        NCAAF games 2026-10-03: KU ball at MTSU 1 -> 99, ISU ball at ISU 14 -> 14),
        so `field_pos_from_away_goal` is 100 - yardLine: the ball's spot on a field
        drawn with the away end zone on the left.
      * `possession` and the last play's `team` are competitor ids; they become
        "home" / "away".

    `win_probability` is ESPN's own model, carried with `source: "espn"` so no surface
    can present it as ours. A field ESPN leaves out stays None.

    Between plays that have no line of scrimmage (the try after a touchdown, a
    kickoff) ESPN sends down -1, distance 0 and yardLine 0 with no text: measured on
    Alabama at Mississippi St. right after a rushing touchdown. Read literally that
    is a ball in the end zone. A down below 1 is no down, and with no down there is
    no spot; the scoring play is still in `last_play`.
    """
    situation = competition.get("situation") or {}
    if "down" not in situation and "downDistanceText" not in situation:
        return None
    down = _int(situation.get("down"))
    if down is not None and down < 1:
        down = None
    yard_line = _int(situation.get("yardLine")) if down is not None else None
    last = situation.get("lastPlay") or {}
    drive = last.get("drive") or {}
    probability = last.get("probability") or {}
    text = situation.get("downDistanceText")
    return {
        "down": down,
        "distance": _int(situation.get("distance")) if down is not None else None,
        "text": text,
        "short_text": situation.get("shortDownDistanceText"),
        "ball_on": situation.get("possessionText"),
        "yard_line_from_home_goal": yard_line,
        "field_pos_from_away_goal": None if yard_line is None else 100 - yard_line,
        "possession": side_of.get(str(situation.get("possession"))),
        "goal_to_go": bool(text) and "& Goal" in text,
        "red_zone": bool(situation.get("isRedZone")),
        "home_timeouts": _int(situation.get("homeTimeouts")),
        "away_timeouts": _int(situation.get("awayTimeouts")),
        "last_play": {
            "text": last.get("text"),
            "type": (last.get("type") or {}).get("text"),
            "team": side_of.get(str((last.get("team") or {}).get("id"))),
            "score_value": _int(last.get("scoreValue")),
        } if last.get("text") else None,
        "drive": {
            "description": drive.get("description"),
            "start": (drive.get("start") or {}).get("text"),
        } if drive.get("description") else None,
        "win_probability": {
            "home": probability.get("homeWinPercentage"),
            "away": probability.get("awayWinPercentage"),
            "tie": probability.get("tiePercentage"),
            "source": "espn",
        } if probability.get("homeWinPercentage") is not None else None,
    }


def _competition_subtitle(competition):
    """Use the publisher's event note, not the generic competition type."""
    for note in competition.get("notes") or []:
        if isinstance(note, dict) and note.get("type") == "event":
            headline = note.get("headline")
            if isinstance(headline, str) and headline.strip():
                return headline.strip()
    return None


def _normalize_team_events(events, *, include_week=False):
    """Normalize team-vs-team scoreboard events into the shared game shape."""
    out = []
    for event in events or []:
        competition = (event.get("competitions") or [{}])[0]
        status = competition.get("status", {})
        status_type = status.get("type", {})
        teams = {}
        side_of = {}
        for competitor in competition.get("competitors", []):
            team = competitor.get("team", {})
            if competitor.get("id") is not None:
                side_of[str(competitor.get("id"))] = competitor.get("homeAway")
            records = {r.get("type"): r.get("summary") for r in competitor.get("records") or []
                       if isinstance(r, dict)}
            rank = (competitor.get("curatedRank") or {}).get("current")
            teams[competitor.get("homeAway")] = {
                "abbrev": team.get("abbreviation"),
                "name": team.get("displayName"),
                "nickname": team.get("name"),
                "score": _num(competitor.get("score")),
                "winner": competitor.get("winner"),
                # Published on the same scoreboard response (2026-10-03: NEB overall 4-0, home
                # 3-0, conf 1-0). curatedRank 99 is ESPN's "unranked", stored as None.
                "record": records.get("total"),
                "home_record": records.get("homerecord"),
                "away_record": records.get("awayrecord"),
                "conf_record": records.get("vsconf"),
                "rank": rank if isinstance(rank, int) and 1 <= rank <= 25 else None,
            }
        event_season = event.get("season") or {}
        # Only a game in progress has a live situation; a finished game's last
        # snapshot of it is not the state of anything.
        situation = (_football_situation(competition, side_of)
                     if status_type.get("state") == "in" else None)
        out.append({
            "game_id": event.get("id"),
            "date": event.get("date"),
            "state": status_type.get("state"),
            # `state == "post"` is not "this game was played": a POSTPONED game is
            # also state="post", with a score of 0 rather than null. ESPN publishes
            # the question directly; ingests must filter on this, not on state.
            "completed": bool(status_type.get("completed")),
            "status": status_type.get("description"),
            "period": status.get("period"),
            "clock": status.get("displayClock"),
            "status_detail": status_type.get("shortDetail"),
            # The phase, as the publisher files it -- see backend/game_types.py.
            # `competition_type` is carried separately because it is the only thing
            # that distinguishes an NBA All-Star exhibition from a regular-season
            # game: both are published season.type=2.
            "season_type": _int(event_season.get("type")),
            **({"season_year": _int(event_season.get("year")),
                "season_week": _int(event["week"].get("number") if isinstance(event["week"], dict)
                                    else event["week"])} if include_week and event.get("week") else {}),
            "season_slug": event_season.get("slug"),
            "competition_type": (competition.get("type") or {}).get("abbreviation"),
            "subtitle": _competition_subtitle(competition),
            "home": teams.get("home"),
            "away": teams.get("away"),
            **({"situation": situation} if situation else {}),
        })
    return out


# Tennis changes on a completed game or set, not on a 20-second tick.
#
# Measured 2026-08-24 over 24h of `ingest_scoreboards` traffic: tennis was 3,974 requests,
# 52.3% of all scoreboard load, at 8/min through the play hours, and only half of those
# were served from cache. Every other league on that board is a clock sport where 20s is
# the right freshness; a tennis scoreboard polled twenty times inside one game returns the
# same body twenty times.
#
# 90s is still well inside a service game. It is not a guess about the sport so much as a
# floor: the live timer fires every 60s, so this makes a second consecutive tick reuse the
# first one's body instead of re-asking.
LIVE_TTL = 20
TENNIS_LIVE_TTL = 90


def _live_ttl(league, ttl):
    """Tennis gets a longer freshness window than the clock sports."""
    if ttl != LIVE_TTL:
        return ttl          # an explicit caller wins; this only moves the DEFAULT
    return TENNIS_LIVE_TTL if league in ("atp", "wta") else ttl


def scoreboard_raw(league, date=None, ttl=20):
    """The scoreboard document as published, before normalization.

    `games()` throws away everything outside `events`, but the same response
    also carries `leagues[0].calendar` -- when this league plays. Reading that
    is how the ingest knows not to ask about the NHL in August
    (`league_activity.py`), and it must not cost a second request, so the
    normalized and raw readers share one fetch instead of each having their own.
    """
    _, path = espn_client._check(league)
    q = ("?dates=" + date.replace("-", "")) if date else ""
    return espn_client._get(espn_client._SITE.format(path=path) + "/scoreboard" + q,
                            ttl=_live_ttl(league, ttl))


def games(league, date=None):
    """Normalized scoreboard. date='YYYY-MM-DD' (or None=today). state: pre | in | post."""
    _, path = espn_client._check(league)
    return _games_from_payload(league, date, espn_client.scoreboard_raw(league, date))


def _tennis_bracket_url(event, grouping=None):
    group_id = str(((grouping or {}).get("grouping") or {}).get("id") or "")
    for link in event.get("links", []) or []:
        if "bracket" in (link.get("rel") or []):
            href = link.get("href")
            # ESPN's shared tournament event may advertise only the men's
            # `type/1` bracket even on the WTA scoreboard. Expose the link only
            # when it names this published grouping; never synthesize type/2.
            if href and group_id and "/type/" in href:
                if href.rstrip("/").rsplit("/", 1)[-1] != group_id:
                    continue
            return href
    return None


def _tennis_game(event, grouping, comp):
    """One ESPN tennis competition, preserving its published draw position."""
    status = comp.get("status", {})
    status_type = status.get("type", {})
    players = {}
    for competitor in comp.get("competitors", []) or []:
        athlete = competitor.get("athlete", {}) or {}
        if competitor.get("type") == "team":
            roster = competitor.get("roster", {})
            name = roster.get("displayName") or roster.get("shortDisplayName") or "TBD"
            abbrev = (roster.get("shortDisplayName") or name)[:8]
        else:
            name = athlete.get("displayName") or athlete.get("fullName") or "TBD"
            abbrev = athlete.get("shortName") or name[:3].upper()
        curated_rank = competitor.get("curatedRank") or {}
        try:
            seed = int(curated_rank.get("current"))
            if seed < 1:
                seed = None
        except (TypeError, ValueError):
            seed = None
        players[competitor.get("homeAway")] = {
            # ESPN's tennis competitor id is the athlete id. Keep it beside the
            # tournament seed so downstream joins never need the display name.
            "athlete_id": str(competitor.get("id") or athlete.get("id") or ""),
            "abbrev": abbrev,
            "name": name,
            "score": None,
            # `curatedRank.current` is the seed assigned in this tournament's
            # draw, not the ATP/WTA world ranking. Unseeded players stay null.
            "seed": seed,
        }
        if "winner" in competitor:
            players[competitor.get("homeAway")]["winner"] = competitor["winner"]
    for competitor in comp.get("competitors", []) or []:
        linescores = competitor.get("linescores", []) or []
        per_set = [int(value.get("value")) for value in linescores
                   if value.get("value") is not None]
        wins = sum(1 for value in linescores if value.get("winner") is True)
        side = competitor.get("homeAway")
        if side in players:
            players[side]["sets"] = per_set
            if per_set:
                players[side]["score"] = wins

    home_sets = players.get("home", {}).get("sets", [])
    away_sets = players.get("away", {}).get("sets", [])
    set_count = max(len(home_sets), len(away_sets))
    set_scores = []
    for index in range(set_count):
        home = str(home_sets[index]) if index < len(home_sets) else "-"
        away = str(away_sets[index]) if index < len(away_sets) else "-"
        set_scores.append(f"{home}-{away}")
    score_text = " | ".join(set_scores) if set_scores else None
    round_data = comp.get("round") or {}
    grouping_data = grouping.get("grouping") or {}
    return {
        "game_id": comp.get("id"),
        "date": comp.get("date") or event.get("date"),
        "state": status_type.get("state"),
        "completed": status_type.get("completed") is True,
        "status": status_type.get("description") or score_text or "",
        "period": status.get("period"),
        "clock": status.get("displayClock"),
        "status_detail": status_type.get("shortDetail"),
        "home": players.get("home"),
        "away": players.get("away"),
        "event": event.get("shortName") or event.get("name", ""),
        "tournament_id": str(comp.get("tournamentId") or event.get("id") or ""),
        "draw_type": grouping_data.get("displayName") or grouping_data.get("name"),
        "round_id": str(round_data.get("id") or ""),
        "round": round_data.get("displayName") or round_data.get("name"),
        "bracket_url": _tennis_bracket_url(event, grouping),
    }


def _tennis_groupings(league, payload):
    prefix = "mens" if league == "atp" else "womens"
    for event in payload.get("events", []) or []:
        event_name = event.get("shortName") or event.get("name", "")
        if not _is_major(league, event_name):
            continue
        for grouping in event.get("groupings", []) or []:
            slug = (grouping.get("grouping") or {}).get("slug", "")
            if (not slug.startswith(prefix) or "doubles" in slug or "mixed" in slug):
                continue
            yield event, grouping


def tennis_draws_from_payload(league, payload):
    """Return complete major singles draws from an already-fetched scoreboard.

    Unlike ``games()``, this intentionally keeps every published competition in
    the tournament, including future TBD slots. Missing ids/rounds and duplicate
    match ids invalidate the snapshot rather than silently publishing a partial
    bracket over the last known-good one.
    """
    if league not in ("atp", "wta"):
        raise ValueError("tennis draws require league=atp or league=wta")
    draws = []
    seen = set()
    for event, grouping in _tennis_groupings(league, payload):
        matches = [_tennis_game(event, grouping, comp)
                   for comp in grouping.get("competitions", []) or []]
        if not matches:
            continue
        for match in matches:
            game_id = str(match.get("game_id") or "")
            if not game_id or not match.get("round"):
                raise ValueError(f"incomplete {league} draw match id={game_id or '<missing>'}")
            if game_id in seen:
                raise ValueError(f"duplicate {league} draw match id={game_id}")
            seen.add(game_id)
        matches.sort(key=lambda match: (match.get("date") or "", match["game_id"]))
        group_data = grouping.get("grouping") or {}
        draws.append({
            "league": league,
            "tournament_id": matches[0]["tournament_id"],
            "event_name": event.get("shortName") or event.get("name", ""),
            "draw_type": group_data.get("displayName") or group_data.get("name"),
            "bracket_url": _tennis_bracket_url(event, grouping),
            "match_count": len(matches),
            "matches": matches,
        })
    return draws


def _match_final(match):
    """Final only when the publisher says so. A suspended match is posted but not completed."""
    return match.get("state") == "post" and match.get("completed") is not False


def _draw_last_date(draw):
    return max((m.get("date") or "" for m in draw["matches"]), default="")


def order_tennis_draws(draws):
    """Every draw in display order. Nothing is dropped.

    ESPN publishes several major singles draws at once: 500s overlap Masters and each other, so one
    tour can have two or three brackets live in the same week. The old rule kept one draw, the one
    finishing soonest, and that rule cannot be a storage gate any more. It is now the display order:
    draws with a match not yet final come first, soonest-finishing first, then finished draws, most
    recently finished first. Ties break on tournament id so the order is stable across refreshes.
    """
    draws = list(draws or [])
    open_draws = [d for d in draws if any(not _match_final(m) for m in d["matches"])]
    open_ids = {id(d) for d in open_draws}
    closed_draws = [d for d in draws if id(d) not in open_ids]
    open_draws.sort(key=lambda d: (_draw_last_date(d), str(d["tournament_id"])))
    closed_draws.sort(key=lambda d: (_draw_last_date(d), str(d["tournament_id"])), reverse=True)
    return open_draws + closed_draws


def current_tennis_draw(draws):
    """The first draw in display order, for a consumer that shows one bracket.

    Storage does not use this: every complete draw is stored. See order_tennis_draws.
    """
    return order_tennis_draws(draws)[:1]


def tennis_rankings_from_payload(league, payload):
    """Normalize ESPN's one published ATP/WTA ranking week.

    Athlete identity is read from the reference URL.  The ranking document
    does not publish names inline, and joining it by display name would undo
    the tennis identity spine this project already maintains.
    """
    if league not in ("atp", "wta"):
        raise ValueError("tennis rankings require league=atp or league=wta")
    rows = []
    for rank in payload.get("ranks", []) or []:
        ref = str((rank.get("athlete") or {}).get("$ref") or "")
        match = _re.search(r"/athletes/([^/?]+)", ref)
        athlete_id = match.group(1) if match else ""
        current = _int(rank.get("current"))
        previous = _int(rank.get("previous"))
        points = _int(rank.get("points"))
        if not athlete_id or current is None:
            raise ValueError(f"incomplete {league} ranking row")
        rows.append({
            "espn_athlete_id": athlete_id,
            "rank": current,
            "previous_rank": previous,
            "points": points,
        })
    if len(rows) != 150:
        raise ValueError(f"expected ESPN's capped {league} top 150, got {len(rows)}")
    if sorted(row["rank"] for row in rows) != list(range(1, 151)):
        raise ValueError(f"{league} ranking positions are incomplete or duplicated")
    return rows


def tennis_ranking_identities_from_payload(league, payload):
    """Validate the bulk site ranking population used to refresh the spine."""
    if league not in ("atp", "wta"):
        raise ValueError("tennis ranking identities require league=atp or league=wta")
    collections = [
        row for row in (payload.get("rankings", []) or [])
        if str(row.get("name") or "").upper() == league.upper()
    ]
    if len(collections) != 1:
        raise ValueError(f"expected one {league} site ranking collection, got {len(collections)}")
    identities = []
    for row in collections[0].get("ranks", []) or []:
        athlete = row.get("athlete") or {}
        athlete_id = str(athlete.get("id") or "")
        name = athlete.get("displayName")
        active = athlete.get("active")
        if not athlete_id or not isinstance(name, str) or not name.strip() or not isinstance(active, bool):
            raise ValueError(f"incomplete {league} ranking identity")
        identities.append({"espn_id": athlete_id, "name": name.strip(), "active": active})
    if len(identities) != 150 or len({row["espn_id"] for row in identities}) != 150:
        raise ValueError(f"expected 150 unique {league} ranking identities, got {len(identities)}")
    return identities


def tennis_ranking_identities(league):
    """Fetch all names/ids in one bulk site response; never fan out by athlete."""
    if league not in ("atp", "wta"):
        raise ValueError("tennis ranking identities require league=atp or league=wta")
    url = (
        espn_client._SITE.format(path=f"tennis/{league}")
        + "/rankings?region=us&lang=en&contentorigin=espn"
    )
    return tennis_ranking_identities_from_payload(league, espn_client._get(url, ttl=3600))


def tennis_rankings(league):
    """Fetch the current ESPN ranking document in two bounded requests."""
    if league not in ("atp", "wta"):
        raise ValueError("tennis rankings require league=atp or league=wta")
    index_url = (
        "https://sports.core.api.espn.com/v2/sports/tennis/leagues/"
        f"{league}/rankings?lang=en&region=us&limit=1000"
    )
    index = espn_client._get(index_url, ttl=3600)
    items = index.get("items", []) or []
    if len(items) != 1:
        raise ValueError(f"expected one current {league} ranking week, got {len(items)}")
    ref = str(items[0].get("$ref") or "").replace("http://", "https://", 1)
    if not ref.startswith("https://sports.core.api.espn.com/"):
        raise ValueError(f"unexpected {league} ranking reference")
    separator = "&" if "?" in ref else "?"
    payload = espn_client._get(f"{ref}{separator}limit=1000", ttl=3600)
    return tennis_rankings_from_payload(league, payload)


def _games_from_payload(league, date, d):
    """Normalize a raw scoreboard payload into the shared game shape.

    This is the body of `games()` after its fetch. Split out so a date-range
    payload (see `games_by_day`) can be normalized once and bucketed by day
    instead of fetching per day. `date` is consulted only by tennis, which
    filters a week-long tournament to the requested day; every other league
    shape normalizes all events in the payload.
    """
    is_tennis = league in ("atp", "wta")
    is_ufc = league == "ufc"
    out = []

    if is_tennis:
        # Tennis returns tournaments as events, matches nested in groupings[].competitions[]
        # Tournaments span weeks -- filter to the requested date (or today)
        target_date = None
        if date:
            target_date = _dt.datetime.strptime(date, "%Y-%m-%d").date()
        else:
            target_date = _dt.date.today()
        for event, grp in _tennis_groupings(league, d):
            for comp in grp.get("competitions", []):
                # Filter by date -- tennis tournaments span weeks
                comp_date = comp.get("date", "")
                if comp_date:
                    try:
                        cd = _dt.datetime.fromisoformat(comp_date.replace("Z", "+00:00")).date()
                        if cd != target_date:
                            continue
                    except (ValueError, TypeError):
                        pass
                out.append(_tennis_game(event, grp, comp))
    elif is_ufc:
        # UFC -- events contain fights (competitions) directly, athlete-based competitors.
        # No homeAway field; competitors have order=1 and order=2.
        # Detect card segments by time grouping (Main Card / Prelims / Early Prelims).
        # Lazy import: ufc.py imports the package, so this must not run at module load.
        import espn_client.ufc as _ufc
        for event in d.get("events", []):
            # `name` over `shortName`: ESPN publishes the week on the long name
            # and drops it from the short one. Measured 2026-08-18:
            #   name      "Dana White's Contender Series: Season 10, Week 2"
            #   shortName "Dana White's Contender Series"
            # The board names a UFC event the way it names a tennis tournament,
            # and "Contender Series" with no week is three different cards a
            # month sharing one heading.
            event_name = event.get("name") or event.get("shortName") or ""
            event_date = event.get("date", "")
            comps = event.get("competitions", [])
            if not comps:
                continue
            # Group fights by distinct start hour to detect card segments
            distinct_times = []  # list of (sortable_datetime, hour_key)
            for comp in comps:
                t = (comp.get("startDate") or comp.get("date", "")).replace("Z", "+00:00")
                try:
                    dt_obj = _dt.datetime.fromisoformat(t)
                    hour_key = dt_obj.strftime("%H")
                    if not any(hk == hour_key for _, hk in distinct_times):
                        distinct_times.append((dt_obj, hour_key))
                except (ValueError, TypeError):
                    pass
            # Sort by actual datetime (handles overnight events where UTC hour wraps)
            distinct_times.sort(key=lambda x: x[0])
            # Extract ordered hour keys
            ordered_hours = [hk for _, hk in distinct_times]
            # Map time group → card-segment label
            segment_map = {}
            if len(ordered_hours) == 1:
                segment_map = {ordered_hours[0]: "Main Card"}
            elif len(ordered_hours) == 2:
                segment_map = {ordered_hours[0]: "Prelims", ordered_hours[1]: "Main Card"}
            else:
                segment_map = {ordered_hours[0]: "Early Prelims", ordered_hours[1]: "Prelims",
                               ordered_hours[-1]: "Main Card"}
                # Any extra middle times also map to Prelims
                for t in ordered_hours[2:-1]:
                    segment_map[t] = "Prelims"
            # Build fights
            for comp in comps:
                # Determine card segment
                t = (comp.get("startDate") or comp.get("date", "")).replace("Z", "+00:00")
                card_segment = ""
                try:
                    dt_obj = _dt.datetime.fromisoformat(t)
                    hour_key = dt_obj.strftime("%H")
                    card_segment = segment_map.get(hour_key, "")
                except (ValueError, TypeError):
                    pass
                status = comp.get("status", {})
                st = status.get("type", {})
                weight_class = (comp.get("type") or {}).get("abbreviation", "")
                fighters = {}
                for c in comp.get("competitors", []):
                    ath = c.get("athlete", {})
                    name = ath.get("displayName") or ath.get("fullName") or "TBD"
                    abbrev = ath.get("shortName") or name[:3].upper()
                    record = ""
                    for rec in c.get("records", []):
                        if rec.get("type") == "total":
                            record = rec.get("summary", "")
                            break
                    slot = "home" if c.get("order") == 1 else "away"
                    fighters[slot] = {
                        "id": str(c.get("id") or ath.get("id") or ""),
                        "abbrev": abbrev,
                        "name": name,
                        "score": None,
                        "record": record,
                        "winner": c.get("winner"),
                    }
                # The finish method, round and clock: ESPN publishes them in
                # details[] and the raw path used to throw them away — see
                # espn_client.ufc.ufc_outcome. A final with no score shows the
                # method, so a card can read "SUB · R3 1:24".
                outcome_method, outcome_round, outcome_clock = _ufc.ufc_outcome(comp)
                out.append({
                    "game_id": comp.get("id"),
                    "event_id": str(event.get("id") or ""),
                    "date": comp.get("date") or event_date,
                    "state": st.get("state"),
                    # A postponed competition can also have state="post".
                    # Keep ESPN's completion bit in the durable snapshot so
                    # settlement can distinguish a completed bout from one
                    # that never took place.
                    "completed": st.get("completed") is True,
                    "status": st.get("description") or weight_class or "",
                    "period": status.get("period"),
                    "clock": status.get("displayClock"),
                    "status_detail": st.get("shortDetail"),
                    "home": fighters.get("home"),
                    "away": fighters.get("away"),
                    "event": event_name,
                    "card_segment": card_segment,
                    "outcome_method": outcome_method,
                    "outcome_round": outcome_round,
                    "outcome_clock": outcome_clock,
                })
    elif league in ("wc", "lcup", "mls", "ligamx"):
        # Soccer events with group/round context, draws, ET, penalties.
        for e in d.get("events", []):
            comp = (e.get("competitions") or [{}])[0]
            status = comp.get("status", {})
            st = status.get("type", {})

            teams = {}
            winner_abbrev = None
            for c in comp.get("competitors", []):
                t = c.get("team", {})
                teams[c.get("homeAway")] = {
                    "abbrev": t.get("abbreviation"),
                    "name": t.get("displayName"),
                    "nickname": t.get("name"),
                    "score": _num(c.get("score")),
                    "winner": c.get("winner"),
                }
                if c.get("winner") is True:
                    winner_abbrev = t.get("abbreviation")

            state = st.get("state")
            is_post = state == "post"
            hs = teams.get("home", {}).get("score")
            away_s = teams.get("away", {}).get("score")
            is_draw = is_post and hs is not None and away_s is not None and hs == away_s

            status_name = st.get("name", "")
            stage = "regular"
            if "EXTRA" in status_name:
                stage = "et"
            if "SHOOTOUT" in status_name:
                stage = "pens"
            suspended = "SUSPEND" in status_name

            status_display = st.get("description") or ""
            if is_post:
                if suspended:
                    # Weather/other suspension: ESPN closes the event (state=post)
                    # but the match is NOT over -- never label it "FT".
                    status_display = "Suspended"
                elif is_draw and winner_abbrev:
                    status_display = "FT (Pens)"
                elif stage == "et":
                    status_display = "FT (AET)"
                else:
                    status_display = "FT"

            notes = comp.get("notes", [])
            subtitle = ""
            for n in notes:
                headline = n.get("headline", "") or ""
                if "Group" in headline:
                    subtitle = headline
                    break

            out.append({
                "game_id": e.get("id"),
                "date": e.get("date"),
                "state": state,
                "completed": st.get("completed") is True,
                "status": status_display,
                "period": status.get("period"),
                "clock": status.get("displayClock"),
                "status_detail": st.get("shortDetail"),
                "home": teams.get("home"),
                "away": teams.get("away"),
                "subtitle": subtitle,
                "is_draw": is_draw,
                "winner_abbrev": winner_abbrev,
                "stage": stage,
            })
    else:
        out.extend(_normalize_team_events(d.get("events", []), include_week=league == "nfl"))
    return out


def _ny_date(instant):
    """America/New_York calendar date of a UTC instant, DST-aware.

    Python 3.8 (the dev venv; the image is 3.11) has no `zoneinfo`, so the
    rule is computed: EDT from the second Sunday of March 07:00Z until the
    first Sunday of November 06:00Z, EST otherwise. This is the bucket key
    for US leagues, because ESPN files an event under the local day the
    venue plays it -- a 01:00Z fight is the evening of the previous day in
    the US, and the store's `game_date` matches the New York day, not the
    UTC day (measured 374/374 rows, 2026-08-18).
    """
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=_dt.timezone.utc)
    instant = instant.astimezone(_dt.timezone.utc)
    year = instant.year

    def _nth_sunday(month, n):
        first = _dt.date(year, month, 1)
        return first + _dt.timedelta(days=(6 - first.weekday()) % 7 + 7 * (n - 1))

    dst_start = _dt.datetime.combine(_nth_sunday(3, 2), _dt.time(7, 0), tzinfo=_dt.timezone.utc)
    dst_end = _dt.datetime.combine(_nth_sunday(11, 1), _dt.time(6, 0), tzinfo=_dt.timezone.utc)
    offset = _dt.timedelta(hours=-4) if dst_start <= instant < dst_end else _dt.timedelta(hours=-5)
    return (instant + offset).date()


def _slate_day(league, event_date_text):
    """The local day ESPN files an event under, from its UTC instant.

    US leagues are bucketed by the America/New_York date (see `_ny_date`);
    tennis is bucketed by the UTC date, because its normalization already
    filters competitions by UTC day. Returns 'YYYY-MM-DD' or None.
    """
    if not event_date_text:
        return None
    try:
        moment = _dt.datetime.fromisoformat(str(event_date_text).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=_dt.timezone.utc)
    if league in ("atp", "wta"):
        return moment.astimezone(_dt.timezone.utc).date().isoformat()
    return _ny_date(moment).isoformat()


def scoreboard_raw_range(league, start, end, ttl=20):
    """The scoreboard document for a date RANGE, in one request.

    ESPN's scoreboard endpoint also takes `?dates=YYYYMMDD-YYYYMMDD`.
    Measured 2026-08-18 (clean, after the 08-18 block): it answers 200 for
    team, combat and soccer leagues, but tennis (atp/wta) returns
    `events: []`, and the response is capped around 100 events (a 30-day
    request came back with exactly 100, cut mid-day). Callers chunk the
    window and split when the cap is hit; tennis stays per-day.
    """
    _, path = espn_client._check(league)
    q = f"?dates={str(start).replace('-', '')}-{str(end).replace('-', '')}"
    return espn_client._get(espn_client._SITE.format(path=path) + "/scoreboard" + q, ttl=ttl)


def games_by_day(league, start, end):
    """Normalized games for a date range, keyed by the local slate day.

    One request for the whole range (`scoreboard_raw_range`), then the
    normalized games are bucketed under the day ESPN files them (`_slate_day`).
    Returns `(by_day, raw_event_count)`: the bucketed games and how many raw
    events the payload held. The ~100-event ceiling applies to RAW events --
    for UFC one event is a card of many fights, so those are different units,
    and comparing against normalized games would split too eagerly. Callers
    check the raw count against the ceiling.

    Tennis is not supported here: the range form returns no events for
    atp/wta, so callers keep tennis per-day -- and `_games_from_payload`
    would otherwise filter tennis to "today".
    """
    if league in ("atp", "wta"):
        return {}, 0
    payload = scoreboard_raw_range(league, start, end)
    events = payload.get("events") or []
    if not events:
        return {}, 0
    by_day = {}
    for game in _games_from_payload(league, None, payload):
        day = _slate_day(league, game.get("date"))
        if day:
            by_day.setdefault(day, []).append(game)
    return by_day, len(events)
