"""Free photos for NFL recap stories: the gates, the six tiers and the one selection function.

Contract: docs/specifications/NFL-RECAP-PHOTO-FALLBACKS.md. Nothing here touches the network or
writes. The free worker (recap_photo_worker.py) finds and checks candidates and stores them in
recap_photo_candidates; News, Home and the NFL game page read those rows and call select().
The same subject and slot always produce the same choice, whichever route asks.

Tiers, first eligible wins per slot (player headlines):
  1 the named player in action in this game          (event verified by date, team and opponent)
  2 the same player in NFL game action for this team (file photo, labeled with its date or season)
  3 the same player in game action for another NFL team or in college (period named, team only when the file says the player was on it)
  4 the same player in practice, warmups or a real portrait (setting named, never called game action)
  5 a verified scene of the team or its stadium
  6 LP's own score graphic (no photo; always available from the verified final)
Team headlines start at game action from this game, then team context, then the graphic.

Switch: LP_RECAP_PHOTOS=off|shadow|on. off: nothing new runs. shadow (default): the worker runs and
stores candidates, readers serve nothing new. on: readers serve the selection.
"""
from __future__ import annotations

import card_image_capture as audit
import datetime as dt
import json
import logging
import os
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

POLICY = "recap-photos-v1"
SLOTS = ("hero", "mobile", "story")
LOG = logging.getLogger("recap_photos")

SCHEMA = """
CREATE TABLE IF NOT EXISTS recap_photo_candidates(
  league TEXT NOT NULL, subject_key TEXT NOT NULL, source_id TEXT NOT NULL, provider TEXT NOT NULL,
  policy_version TEXT NOT NULL, status TEXT NOT NULL, reason TEXT, sha1 TEXT, file TEXT,
  evidence_json TEXT NOT NULL, evidence_at TEXT NOT NULL,
  PRIMARY KEY(league, subject_key, source_id));
CREATE TABLE IF NOT EXISTS recap_photo_searches(
  league TEXT NOT NULL, subject_key TEXT NOT NULL, query_key TEXT NOT NULL,
  state TEXT NOT NULL, cursor_json TEXT, pages INTEGER NOT NULL DEFAULT 0, results INTEGER NOT NULL DEFAULT 0,
  error TEXT, updated_at TEXT NOT NULL,
  PRIMARY KEY(league, subject_key, query_key));
CREATE TABLE IF NOT EXISTS recap_photo_work(
  league TEXT NOT NULL, game_id TEXT NOT NULL, subject_key TEXT NOT NULL, evidence_rev TEXT NOT NULL,
  policy_version TEXT NOT NULL, status TEXT NOT NULL, detail_json TEXT, done_at TEXT NOT NULL,
  PRIMARY KEY(league, game_id, subject_key, evidence_rev, policy_version));
"""


def init(con) -> None:
    con.executescript(SCHEMA)
    con.commit()


def mode() -> str:
    value = (os.environ.get("LP_RECAP_PHOTOS") or "shadow").strip().lower()
    return value if value in ("off", "shadow", "on") else "shadow"


def serving() -> bool:
    return mode() == "on"


def player_key(lp_id) -> str:
    return f"player:{lp_id}"


def team_key(team: str) -> str:
    return f"team:{team}"


# ------------------------------------------------------------------------------- rights

_CC = re.compile(r"^https?://creativecommons\.org/(?P<path>licenses/(?P<kind>by|by-sa)/(?P<ver>\d\.\d)"
                 r"(?:/(?P<jur>[a-z]{2}))?|publicdomain/(?P<pd>zero|mark)/(?P<pdver>1\.0))/?(?:deed\.[a-z-]+)?$", re.I)
_SHORT = re.compile(r"^cc[ -](?P<kind>by|by-sa)[ -](?P<ver>\d\.\d)(?:[ -](?P<jur>[a-z]{2}))?$", re.I)
# Rights that are disputed, uncertain or conditional are never treated as free.
_DOUBT = re.compile(r"disput|uncertain|unclear|question|doubt|unknown|unverified|possibly|may be|might be|"
                    r"not sure|contested|needs? (review|permission)|deletion|delete|speedy", re.I)
_PD_NAMES = {"public domain", "cc0", "cc0 1.0", "pdm", "pdm 1.0", "public domain mark", "public domain mark 1.0"}
_BLOCKED = re.compile(r"\b(nc|nd)\b|non-?commercial|no ?deriv|noderiv|all rights reserved|fair use|"
                      r"permission needed|copyrighted free use \(needs|test only", re.I)


def _plain(html: Optional[str]) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def license_gate(meta: Dict[str, Any]) -> Dict[str, Any]:
    """Rights from the file's own machine-readable metadata (Commons extmetadata keys). Accepts
    public domain, CC0, CC BY and CC BY-SA when the license name and the canonical license link
    agree on kind and version. Rejects NC, ND, unclear, contradictory or credit-less grants."""
    short = _plain(meta.get("LicenseShortName"))
    url = (meta.get("LicenseUrl") or "").strip()
    terms = _plain(meta.get("UsageTerms"))
    creator = _plain(meta.get("Artist"))[:200]
    out = {"ok": False, "reason": None, "kind": None, "name": short or None, "version": None,
           "url": url or None, "share_alike": False, "creator": creator or None,
           "attribution": None}
    joined = " ".join((short, url, terms))
    if not short and not url:
        out["reason"] = "no machine-readable license"
        return out
    doubt = " ".join([joined, _plain(meta.get("Restrictions")), _plain(meta.get("Permission")),
                      _plain(meta.get("Copyrighted"))])
    if _DOUBT.search(doubt):
        out["reason"] = f"rights disputed or uncertain ({short or url})"
        return out
    if _BLOCKED.search(joined) or "-nc" in url.lower() or "-nd" in url.lower():
        out["reason"] = f"license forbids commercial use or changes ({short or url})"
        return out
    low = short.lower()
    m_url = _CC.match(url) if url else None
    m_short = _SHORT.match(short)
    pd_short = low in _PD_NAMES
    if not pd_short and (low.startswith("pd") or low.startswith("public domain")):
        out["reason"] = f"public-domain claim that is not a plain public-domain grant ({short})"
        return out
    copyrighted = str(meta.get("Copyrighted") or "").strip().lower()
    if pd_short:
        if url and not (m_url and m_url.group("pd")):
            out["reason"] = f"public-domain name but a non-public-domain link ({url})"
            return out
        if copyrighted == "true":
            out["reason"] = "public-domain name but the file is marked copyrighted"
            return out
        kind = "cc0" if (low.startswith("cc0") or (m_url and m_url.group("pd") == "zero")) else "pd"
        out.update(ok=True, reason="eligible", kind=kind, version=(m_url.group("pdver") if m_url else None))
    elif m_short:
        if not m_url or m_url.group("pd"):
            out["reason"] = f"license name {short} has no matching canonical link ({url or 'none'})"
            return out
        if m_url.group("kind").lower() != m_short.group("kind").lower() or m_url.group("ver") != m_short.group("ver"):
            out["reason"] = f"license name {short} contradicts its link {url}"
            return out
        if copyrighted == "false":
            out["reason"] = "Creative Commons license but the file is marked not copyrighted"
            return out
        if not creator:
            out["reason"] = "license needs credit but no creator is recorded"
            return out
        kind = m_short.group("kind").lower()
        out.update(ok=True, reason="eligible", kind=kind, version=m_short.group("ver"), share_alike=kind == "by-sa")
    else:
        out["reason"] = f"not public domain, CC0, CC BY or CC BY-SA ({short or url})"
        return out
    out["attribution"] = ", ".join(x for x in (creator or None, short or out["kind"].upper(), "via Wikimedia Commons") if x)
    return out


# ------------------------------------------------------------------- identity and scene

NFL_TEAMS: Dict[str, str] = {}
LEAGUE_TEAMS: Dict[str, Dict[str, str]] = {"nfl": NFL_TEAMS}


def league_teams(league: str = "nfl") -> Dict[str, str]:
    """Team code -> full name for one league, from the published ESPN team code table."""
    have = LEAGUE_TEAMS.setdefault(league, {})
    if not have:
        path = Path(__file__).resolve().parent.parent / "docs" / "espn-team-codes-2026-07-27.json"
        try:
            have.update(json.loads(path.read_text())[league])
        except (OSError, ValueError, KeyError):
            LOG.error("%s team names unavailable at %s", league.upper(), path)
    return have


def nfl_teams() -> Dict[str, str]:
    return league_teams("nfl")


def fold(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", text.lower())).strip()


SUFFIX = re.compile(r"\s+(jr\.?|sr\.?|ii|iii|iv|v)$", re.I)


def name_variants(name: str) -> List[str]:
    """The ways a file can spell the athlete: as given, without accents, without a suffix."""
    base = (name or "").strip()
    plain = "".join(c for c in unicodedata.normalize("NFKD", base) if not unicodedata.combining(c))
    out = [base, plain, SUFFIX.sub("", base), SUFFIX.sub("", plain)]
    return [v for v in dict.fromkeys(x.strip() for x in out) if v]


def _names_in(text: str, name: str) -> bool:
    hay = f" {fold(text)} "
    return any(f" {fold(v)} " in hay for v in name_variants(name))


PRACTICE = re.compile(r"practice|training camp|minicamp|\bota\b|organized team activit|walkthrough", re.I)
WARMUP = re.compile(r"warm ?-?ups?\b|pregame|pre-game", re.I)
PORTRAIT = re.compile(r"portrait|headshot|head shot|media day|press conference|interview|white house|"
                      r"award|gala|ceremony|visit|draft day|red carpet|autograph|signing|meets? ", re.I)
# Off the field for certain, whatever trophy or game the caption also mentions.
EVENT = re.compile(r"white house|press conference|red carpet|media day", re.I)
PHOTO_CREDIT = re.compile(r"\([^()]*\bphoto(graph)?\b[^()]*\)|\bphoto(graph)? by .*", re.I)
GAME = re.compile(r"\bvs\.?\b|\bversus\b|\bgame\b|touchdown|\brush(es|ing)?\b|\bcarr(y|ies)\b|"
                  r"\btackle|\breception|\bcatch(es)?\b|scrimmage|kickoff|kick return|quarterback sack|"
                  r"\bseason games\b|\bin action\b|\bbowl\b|playoff", re.I)
STADIUM = re.compile(r"stadium|field\b|arena|dome\b", re.I)
COLLEGE = re.compile(r"\b(university|college|state|tech)\b.*\bfootball\b|\bncaa\b|\bfbs\b|\bbowl game\b|"
                     r"(huskies|broncos|bulldogs|wildcats|tigers|buckeyes|wolverines|crimson tide|longhorns|"
                     r"sooners|trojans|bruins|ducks|gators|seminoles|hurricanes|aggies|cougars|badgers|"
                     r"hawkeyes|spartans|nittany lions|volunteers|razorbacks|rebels|commodores|gamecocks|"
                     r"cardinals|cavaliers|hokies|tar heels|blue devils|demon deacons|yellow jackets|"
                     r"fighting irish|golden gophers|cornhuskers|jayhawks|cyclones|mountaineers|horned frogs|"
                     r"red raiders|bears|mustangs|owls|knights|bulls|rams|falcons|aztecs|utes|buffaloes|"
                     r"sun devils|beavers|huskers|terrapins|scarlet knights|hoosiers|boilermakers|illini)"
                     r" football", re.I)


PERSON_CATEGORY = re.compile(r"[A-Z][a-zA-Z.'-]+(?: [A-Z][a-zA-Z.'-]+){1,3}(?: (?:Jr\.|Sr\.|II|III|IV))?(?: \(American football\))?")
NOT_PERSON = re.compile(r"stadium|field|bowl|football|season|game|league|team|uniform|county|city|park|center|"
                        r"centre|arena|dome|university|college|school|camp|\bstate\b|institute|academy|photograph|files?|images?|uploaded|"
                        r"national|american|united|states|nfl|super|pro|hall|fame|day|week|month|"
                        r"\d", re.I)


def _date(text: str) -> Optional[str]:
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text or "")
    if m:
        return f"{m[1]}-{m[2]}-{m[3]}"
    m = re.search(r"(\d{4}):(\d{2}):(\d{2})", text or "")
    return f"{m[1]}-{m[2]}-{m[3]}" if m else None


def nfl_season(date: Optional[str]) -> Optional[int]:
    """NFL seasons run September to February: a January 2027 game belongs to 2026."""
    if not date:
        return None
    y, mth = int(date[:4]), int(date[5:7])
    return y - 1 if mth <= 2 else y


def season_of(league: str, date: Optional[str]) -> Optional[int]:
    """The season key for a date, as ESPN names it (its start year, DATA-COVERAGE-CONTRACT.md):
    football seasons run September to February, NBA and NHL seasons October to June, MLB is the
    calendar year."""
    if not date:
        return None
    if league in ("nfl", "ncaaf"):
        return nfl_season(date)
    y, mth = int(date[:4]), int(date[5:7])
    if league in ("nba", "nhl", "ncaab"):
        return y if mth >= 8 else y - 1
    return y


# What makes a caption game action, per sport. Practice and warmup words are checked first.
GAME_BY_LEAGUE = {
    "nhl": re.compile(r"\bvs\.?\b|\bversus\b|\bgame\b|\bgoals?\b|face-?offs?\b|power play|\bshots?\b|\bshoot(s|ing)?\b|"
                      r"\bskates with\b|\bscor(es|ed|ing)\b|"
                      r"\bpuck\b|\bsaves?\b|stanley cup|winter classic|stadium series|heritage classic|playoffs?\b|"
                      r"\bin action\b|\bhockey game\b|\bat the\b.*\b(arena|centre|center|garden)\b", re.I),
    "nba": re.compile(r"\bvs\.?\b|\bversus\b|\bgame\b|\bdunk|\blayup|jump ?shot|three-point|free throw|\brebound|"
                      r"\bdribbl|\bshoot(s|ing)?\b|playoffs?\b|\bnba finals\b|\bin action\b", re.I),
    "mlb": re.compile(r"\bvs\.?\b|\bversus\b|\bgame\b|\bbatting\b|\bat bat\b|\bpitch(es|ing|ed)?\b|\bswing|home run|"
                      r"\binning|fielding|\bon deck\b|world series|playoffs?\b|\bin action\b|spring training game", re.I),
}
COLLEGE_SPORT = {"nba": "basketball", "nhl": "hockey", "mlb": "baseball"}
NEVER = re.compile(r"(?!x)x")


def game_re(league: str):
    return GAME_BY_LEAGUE.get(league, GAME)


def college_re(league: str):
    """College play for a pro league's athlete. A college league's own teams are its teams, so
    nothing there counts as "college" in the file-photo sense."""
    if league in ("nfl",):
        return COLLEGE
    if league in COLLEGE_SPORT:
        sport = COLLEGE_SPORT[league]
        return re.compile(rf"\b(university|college|state)\b.*\b{sport}\b|\bncaa\b|\b{sport}\b.*\b(university|college)\b", re.I)
    return NEVER


def teams_named(text: str, league: str = "nfl") -> List[str]:
    """Team codes of this league named in the text (full names only; "Ravens" alone is not enough)."""
    hay = f" {fold(text)} "
    return [code for code, name in league_teams(league).items() if f" {fold(name)} " in hay]


ROLE = (r"(?:forward|center|centre|(?:left |right )?wing(?:er)?|defen[cs]e ?m[ae]n|goalie|goaltender|captain|"
        r"(?:point |shooting |small |power )?(?:guard|forward)|quarterback|running back|fullback|wide receiver|"
        r"tight end|(?:inside |outside )?linebacker|cornerback|safety|(?:defensive |offensive )?(?:end|tackle|lineman)|"
        r"kicker|punter|pitcher|catcher|(?:first|second|third) baseman|shortstop|(?:left |right )?(?:out)?fielder|"
        r"midfielder|defender|striker|player|rookie)")


def own_team(text: str, name: Optional[str], league: str = "nfl") -> Optional[str]:
    """The one team this text says the athlete was on, or None. A game photo names both sides, and
    often only the other one ("Karel Vejmelka vs Maple Leafs"), so a team named near the name is not
    enough: it takes "<name>, forward with the <team>" or "<team> forward <name>"."""
    hay, found = f" {fold(text)} ", set()
    for who in {fold(v) for v in name_variants(name or "")}:
        for code, full in league_teams(league).items():
            team = re.escape(fold(full))
            if (re.search(rf" {re.escape(who)} (?:(?:an? |the |ice hockey |basketball |football |baseball |soccer )*{ROLE} )?"
                          rf"(?:as a member |playing )?(?:of|with|for) the {team} ", hay)
                    or re.search(rf"(?<! former)(?<! ex) {team} (?:{ROLE} ){{1,2}}{re.escape(who)} ", hay)):
                found.add(code)
    return found.pop() if len(found) == 1 else None


DAY_WORDS = re.compile(r"\b(monday|tuesday|wednesday|thursday|friday|saturday|sunday|january|february|march|april|"
                       r"may|june|july|august|september|october|november|december|night|week|wild|card|"
                       r"divisional|conference|championship|street|avenue|road|north|south|east|west)\b", re.I)
NAME_SEQ = re.compile(r"\b[A-Z][a-z'’.-]+(?:\s+(?:[A-Z][a-z'’.-]+|[A-Z]\.|Jr\.|Sr\.|II|III|IV)){1,3}")
WIDE = re.compile(r"stadium|\bfield\b|crowd|\bfans\b|huddle|line of scrimmage|formation|sideline|kickoff|tunnel|"
                  r"flyover|anthem|\bplayers\b|\bteam\b|aerial|panorama|wide view|overview|exterior|interior", re.I)


def _team_words(league: str = "nfl") -> set:
    return {w for name in league_teams(league).values() for w in fold(name).split()}


def people_named(text: str, besides: Optional[str] = None, league: str = "nfl") -> List[str]:
    """Person-like names in a caption (two to four capitalized words) that are not the athlete,
    a team, a place, a day or a football term. Strict on purpose: a false hit only keeps a
    photo unpublished."""
    words, mine = _team_words(league), [fold(v) for v in name_variants(besides)] if besides else []
    out = []
    for m in NAME_SEQ.finditer(text or ""):
        seq = m.group(0)
        rest = f" {fold(seq)} "
        for v in mine:
            rest = rest.replace(f" {v} ", " ")
        rest = rest.strip()
        parts = rest.split()
        if len(parts) < 2 or teams_named(seq, league) or NOT_PERSON.search(seq) or DAY_WORDS.search(seq) or COLLEGE.search(seq + " football"):
            continue
        if any(p in words for p in parts):
            continue
        out.append(seq)
    return out


def classify(file: Dict[str, Any], athlete: Optional[Dict[str, Any]], humans: Optional[set] = None,
             league: str = "nfl") -> Dict[str, Any]:
    """Who and what a candidate shows, from its own metadata and structured data.

    file: title, description, categories, date (DateTimeOriginal), depicts (Wikidata ids).
    athlete: name, qid, categories (his personal Commons categories) or None for a team scene.
    A filename, a jersey number or a mention among several players is never enough on its own:
    identity needs the structured "depicts" statement, or his personal category plus a caption
    that names him and nobody else in "and"/"with" form."""
    title, desc = file.get("title") or "", file.get("description") or ""
    cats = [c.replace("Category:", "") for c in file.get("categories") or []]
    text = " ".join([title, desc] + cats)
    out: Dict[str, Any] = {"date": _date(file.get("date") or "") or None, "scene": "unknown",
                           "teams": teams_named(" ".join([title, desc] + cats), league),
                           "college": bool(college_re(league).search(text)),
                           "verified": False, "method": None, "identity_reason": None}
    if PRACTICE.search(text):
        out["scene"] = "practice"
    elif WARMUP.search(text):
        out["scene"] = "warmup"
    elif EVENT.search(text):
        out["scene"] = "portrait"
    elif game_re(league).search(text):
        out["scene"] = "game"
    elif PORTRAIT.search(text):
        out["scene"] = "portrait"
    elif STADIUM.search(text):
        out["scene"] = "stadium"
    out["season"] = season_of(league, out["date"])
    depicts = [d for d in file.get("depicts") or [] if d]
    if athlete is None:
        # A team scene must be wide and show no one in particular: no personal category, no
        # person named in the caption, and no person in its structured "depicts" data.
        people = [c for c in cats if PERSON_CATEGORY.fullmatch(c) and not NOT_PERSON.search(c) and not teams_named(c, league)]
        people += people_named(desc, league=league) + people_named(title.replace("File:", "").rsplit(".", 1)[0], league=league)
        if depicts and humans is None:
            people.append("(could not check who it depicts)")
        people += [d for d in depicts if humans and d in humans]
        out["people"] = people
        out["wide"] = bool(WIDE.search(text))
        return out
    personal = {fold(c.replace("Category:", "")) for c in athlete.get("categories") or []}
    in_personal = any(fold(c) in personal for c in cats)
    # The caption (description or structured caption) must name him; a filename does not count.
    named = _names_in(desc, athlete["name"])
    # Commons files a photo of several players under each one's personal category, so another
    # person-like category, or another person named in the caption, means it shows more than him.
    crowd = [c for c in cats if fold(c) not in personal and PERSON_CATEGORY.fullmatch(c)
             and not NOT_PERSON.search(c) and not teams_named(c, league)] + people_named(desc, athlete["name"], league)
    known = athlete.get("humans")
    if athlete.get("qid") and athlete["qid"] in depicts:
        rest = [d for d in depicts if d != athlete["qid"]]
        if rest and known is None:
            out["identity_reason"] = "could not check who else it depicts"
        elif [d for d in rest if d in known] and not (in_personal and named and not crowd):
            out["identity_reason"] = "depicts other people and his own category and caption do not single him out"
        elif EVENT.search(text) and (guests := people_named(PHOTO_CREDIT.sub("", desc), athlete["name"], league)):
            out["identity_reason"] = f"event photo also shows {guests[0]}"
        else:
            out.update(verified=True, method="depicts")
    elif in_personal and named and not crowd:
        out.update(verified=True, method="category+caption")
    elif in_personal and named:
        out["identity_reason"] = f"also shows {crowd[0]}"
    elif in_personal:
        out["identity_reason"] = "in his category, but no caption names him"
    elif named:
        out["identity_reason"] = "named in the caption only, no structured or category evidence"
    else:
        out["identity_reason"] = "no evidence this file shows him"
    return out


# ----------------------------------------------------------------------------- tiering

def tier_of(ev: Dict[str, Any], story: Dict[str, Any]) -> Tuple[Optional[int], str]:
    """The tier this candidate can fill for this story, or (None, reason)."""
    who = ev.get("classification") or {}
    scene, teams, date = who.get("scene"), who.get("teams") or [], who.get("date")
    team, opp, day = story["team"], story.get("opponent"), story.get("event_date")
    if ev.get("generated"):
        return None, "generated or generatively extended pixels"
    if ev.get("subject_kind") == "team":
        if team not in teams:
            return None, "team scene does not name this team"
        if who.get("people") is None:
            return None, "team scene was not checked for people"
        if who["people"]:
            return None, f"shows a particular person ({who['people'][0]}), not a team scene"
        if not who.get("wide") and scene != "stadium":
            return None, "not a wide, contextual team scene"
        if scene == "game" and date == day and (not opp or opp in teams):
            return (1 if story.get("subject_id") is None else 5), "team in action in this game"
        if scene in ("game", "stadium", "unknown", "warmup", "practice"):
            return 5, f"team {scene} scene"
        return None, f"scene {scene} is not a team scene"
    if story.get("subject_id") is None:
        return None, "team headline: player photos only through the deciding participant"
    if str(ev.get("lp_id")) != str(story["subject_id"]):
        return None, "different player"
    if not who.get("verified"):
        return None, who.get("identity_reason") or "identity not verified"
    if len(teams) > 2:
        return None, "names more than two NFL teams"
    college = who.get("college") and not teams
    if scene == "game":
        if college:
            return 3, "college game action"
        if not teams:
            return None, "game action but no team identified"
        if team in teams:
            if date and date == day and (not opp or opp in teams):
                return 1, "in action in this game"
            if day and date == day:
                return None, "same day but the opponent does not match this game"
            return 2, "NFL game action for this team"
        return 3, "game action that does not name this team"
    if scene in ("practice", "warmup", "portrait"):
        return 4, f"{scene} photo"
    return None, f"scene {scene}: cannot claim game action or a clear portrait"


def _caption(ev: Dict[str, Any], tier: int, story: Dict[str, Any]) -> Optional[str]:
    who = ev.get("classification") or {}
    date, season, teams = who.get("date"), who.get("season"), who.get("teams") or []
    when = (dt.date.fromisoformat(date).strftime("%b %-d, %Y") if date else (f"{season} season" if season else "date unknown"))
    names = league_teams(story.get("league") or "nfl")
    if tier == 1:
        return None
    if tier == 2:
        return f"File photo · {when}"
    if tier == 3:
        if who.get("college") and not teams:
            return f"File photo · college · {when}"
        own = own_team(f"{ev.get('title') or ''}\n{ev.get('description') or ''}", ev.get("name"), story.get("league") or "nfl")
        return f"File photo · with the {names[own]} · {when}" if own else f"File photo · {when}"
    if tier == 4:
        return f"{who.get('scene', 'Photo').capitalize()} photo · {when}"
    if tier == 5:
        return f"{names.get(story['team'], story['team'])} · {when}"
    return None


def _relevance(ev: Dict[str, Any], story: Dict[str, Any]) -> Tuple[int, int]:
    who = ev.get("classification") or {}
    teams = who.get("teams") or []
    opp = story.get("opponent")
    return (0 if opp and opp in teams else 1, 0 if story["team"] in teams else 1)


def _order(item):
    tier, ev, story, slot = item
    crop = (ev.get("crops") or {}).get(slot) or {}
    who = ev.get("classification") or {}
    return (tier, _relevance(ev, story), -float(crop.get("subject_share") or 0), -float(crop.get("sharpness") or 0),
            "\xff" if not who.get("date") else "".join(chr(255 - ord(c)) for c in who["date"]), ev.get("source_id") or "")


def _file_ok(ev: Dict[str, Any], media: Optional[Path]) -> bool:
    name = ev.get("file") or ""
    if not re.fullmatch(r"recap-[a-z0-9][a-z0-9._-]{0,120}\.(?:jpg|jpeg|png|webp)", name):
        return False
    return media is None or (Path(media) / name).is_file()


def select(league: str, game_id: str, event_date: Optional[str], team: str, opponent: Optional[str],
           subject_id: Optional[str], role: Optional[str], slot: str, candidates: Iterable[Dict[str, Any]],
           media: Optional[Path] = None, url_prefix: str = "/api/editorial/") -> Dict[str, Any]:
    """The first eligible tier for one slot. Rights and identity are gates, never weights: within a
    tier the order is story relevance, clear subject, crop quality, recency, then source id.
    Returns {"image": payload or None, "tier": 1-6, "winner": source id, "considered": [...]}."""
    story = {"league": league, "game_id": str(game_id), "event_date": event_date, "team": team,
             "opponent": opponent, "subject_id": None if subject_id in (None, "") else str(subject_id), "role": role}
    eligible, considered = [], []
    for ev in candidates:
        tier, why = tier_of(ev, story)
        crop = (ev.get("crops") or {}).get(slot) or {}
        reason = None
        if not (ev.get("license") or {}).get("ok"):
            reason = "rights: " + str((ev.get("license") or {}).get("reason"))
        elif tier is None:
            reason = why
        elif not crop.get("ok"):
            reason = f"{slot} crop: {crop.get('reason') or 'not checked'}"
        elif not _file_ok(ev, media):
            reason = "file missing or withdrawn"
        considered.append({"source_id": ev.get("source_id"), "tier": tier, "reason": reason or why, "eligible": not reason})
        if not reason:
            eligible.append((tier, ev, story, slot))
    def record(winner=None):
        audit.note(league=league, game_id=game_id, player=subject_id, team=team, slot=slot,
                   selected=winner and winner.get("source_id"), image_player=winner and winner.get("lp_id"),
                   provider=winner and winner.get("provider"),
                   refused=[c for c in considered if not c["eligible"]])

    if not eligible:
        record()
        return {"image": None, "tier": 6, "winner": None, "considered": considered}
    tier, ev, _, _ = min(eligible, key=_order)
    record(ev)
    lic, who, crop = ev["license"], ev.get("classification") or {}, ev["crops"][slot]
    changed = bool(crop.get("cropped"))
    image = {
        "id": ev["source_id"], "url": url_prefix + ev["file"], "focal": crop.get("focal") or {"x": 50, "y": 35},
        "width": ev.get("width"), "height": ev.get("height"), "credit": lic.get("attribution"),
        "license": lic.get("url"), "license_name": lic.get("name"), "source": ev.get("page"),
        "kind": "photo", "disclosure": None, "test_only": False,
        "alt": ev.get("alt") or (ev.get("name") or story["team"]),
        "scene": who.get("scene"), "tier": tier, "archive_caption": _caption(ev, tier, story),
        "changes": "Cropped from the original" if changed else None,
        "share_alike": bool(lic.get("share_alike")),
    }
    return {"image": image, "tier": tier, "winner": ev["source_id"], "considered": considered}


# ----------------------------------------------------------------------- score graphic

def score_graphic(league: str, game: Dict[str, Any], stat: Optional[str] = None,
                  colors: Optional[Dict[str, str]] = None) -> Optional[Dict[str, Any]]:
    """Data for LP's own matchup graphic, from the verified final only. No logos, no remote
    files. None when the final is not a verified, complete score."""
    sides = {}
    for side in ("away", "home"):
        t = game.get(side) or {}
        score = t.get("score")
        try:
            value = int(float(score))
        except (TypeError, ValueError):
            return None
        if not t.get("abbrev") or value < 0:
            return None
        sides[side] = {"abbrev": t["abbrev"], "name": t.get("name") or t["abbrev"], "score": value,
                       "color": (colors or {}).get(t["abbrev"])}
    if str(game.get("state")).lower() not in ("post", "final", "completed"):
        return None
    if sides["away"]["score"] == sides["home"]["score"]:
        winner = None
    else:
        winner = "away" if sides["away"]["score"] > sides["home"]["score"] else "home"
    return {"kind": "score", "league": league, "away": sides["away"], "home": sides["home"],
            "winner": winner, "stat": stat}


# --------------------------------------------------------------------------- readers

def load_candidates(con, league: str, keys: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """One query for every subject on the page. Returns {} when the table does not exist."""
    keys = sorted(set(k for k in keys if k))
    if not keys:
        return {}
    try:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='recap_photo_candidates'").fetchone():
            return {}
        q = ",".join("?" * len(keys))
        rows = con.execute(f"""SELECT subject_key, evidence_json FROM recap_photo_candidates
                              WHERE league=? AND policy_version=? AND status='eligible' AND subject_key IN ({q})""",
                           [league, POLICY, *keys]).fetchall()
    except sqlite3.Error:
        LOG.exception("recap photo candidates unreadable")
        return {}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for key, payload in rows:
        try:
            out.setdefault(key, []).append(json.loads(payload))
        except ValueError:
            LOG.warning("malformed recap photo candidate for %s", key)
    return out


def choose_for(story: Dict[str, Any], slots: Tuple[str, ...], pool: Dict[str, List[Dict[str, Any]]],
               media: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Selections for one story, per slot, from a batch loaded with load_candidates()."""
    cands = list(pool.get(team_key(story["team"]), []))
    if story.get("subject_id") is not None:
        cands = list(pool.get(player_key(story["subject_id"]), [])) + cands
    return {slot: select(story["league"], story["game_id"], story.get("event_date"), story["team"],
                         story.get("opponent"), story.get("subject_id"), story.get("role"), slot, cands, media)
            for slot in slots}


def media_folder() -> Optional[Path]:
    import editorial_images
    path = Path(editorial_images.MEDIA)
    return path if path.is_dir() else None


def event_date(start_time: Optional[str]) -> Optional[str]:
    """The game's calendar date in US Central, the date photographers and Commons use for NFL games."""
    if not start_time:
        return None
    try:
        t = dt.datetime.fromisoformat(str(start_time).replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=dt.timezone.utc)
    return (t - dt.timedelta(hours=6)).date().isoformat()


def affiliated(summary: Optional[Dict[str, Any]], espn_id: Optional[str], team: str, team_id: Optional[str] = None) -> bool:
    """Was this athlete on this team's side of this game's own box score? A traded player is
    checked against the final, never against his current team."""
    if not summary or not espn_id:
        return False
    for side in (summary.get("boxscore") or {}).get("players") or []:
        t = side.get("team") or {}
        if t.get("abbreviation") != team and not (team_id and str(t.get("id")) == str(team_id)):
            continue
        for group in side.get("statistics") or []:
            for a in group.get("athletes") or []:
                if str((a.get("athlete") or {}).get("id")) == str(espn_id):
                    return True
    return False


def espn_id_for(con, lp_id) -> Optional[str]:
    try:
        rows = con.execute("SELECT espn_id FROM players WHERE league='nfl' AND id=?", (int(lp_id),)).fetchall()
    except (sqlite3.Error, ValueError, TypeError):
        return None
    return str(rows[0][0]).split(".")[0] if len(rows) == 1 and rows[0][0] not in (None, "") else None


def lp_id_for(con, espn_id) -> Optional[str]:
    """One LP player for one ESPN id, or None when it is missing or not unique."""
    if not espn_id:
        return None
    try:
        rows = con.execute("SELECT id FROM players WHERE league='nfl' AND espn_id IN (?, ?)",
                           (str(espn_id), f"{espn_id}.0")).fetchall()
    except sqlite3.Error:
        return None
    return str(rows[0][0]) if len(rows) == 1 else None
