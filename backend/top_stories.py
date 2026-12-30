"""Top Stories: the one to three biggest developments across every league.

Selected on every read from `news_items` and the stored scoreboard. No athlete, team, league,
headline or day is named here, no model is called and nothing is written.

How a story is found:
  1. NAMES. A name is a two to four word phrase that a sentence-case headline capitalizes in
     mid-sentence, so "Best Bets" in a Title Case headline is not one.
  2. GROUPS. Headlines sharing a name are one story. Names that travel together (two players in
     one trade) are merged, so one event cannot take two places.
  3. SCORE. Independent outlets x how unusual that coverage is x how big the event is x how
     fresh it is. An outlet counts once per story, and a syndicated headline counts once.
  4. THRESHOLD. Below MIN_SCORE nothing shows. A quiet day has one story, or none.

The `layer` label is not used: the classifier files most reports of a completed trade under
`speculation` (18 of the 24 rows on one completed trade, 2026-12-29).
"""
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from news_editorial import SOCIAL, _date, _publisher, has_image_column, https_image
from news_quality import item_disqualified

LIMIT = 3
PER_LEAGUE = 1
WINDOW_HOURS = 30          # coverage counted for a story
BASELINE_DAYS = 10         # what normal coverage of the same name looks like
MIN_OUTLETS = 4
MIN_SCORE = 9.5
MAX_USUAL = .02            # a name in this share of normal coverage is a whole sport, not a story
KNOWN_ROWS = 5             # an outlet we collect regularly counts in full, a one-off counts less
GAME_HOURS = 48            # a decisive game this close raises its story

_WORD = re.compile(r"[^\W_]+(?:['.&-][^\W_]+)*\.?")
_SMALL = set("a an the of for in on at to and or vs with by from as is are be was were it its "
             "after before over into how why what who when where which will can could should has "
             "have had his her their our your this that these those not no new top best more most "
             "first last next says say report reports sources source breaking watch live today "
             "tonight latest update updates news day week month season year game games "
             "monday tuesday wednesday thursday friday saturday sunday january february march "
             "april may june july august september october november december".split())

# What kind of thing happened, by verb and noun, never by who. The share of a story's outlets
# using the words is what counts, so one odd headline cannot make an event.
_EVENTS = (
    (1.0, "Trade", re.compile(r"\b(blockbuster|traded?|trades|acquired?|acquires)\b", re.I)),
    (1.0, "Death", re.compile(r"\b(dies|died|dead|death|mourns?|killed)\b", re.I)),
    (.9, "Title", re.compile(r"\b(wins? (?:the )?[\w ]*(?:title|championship|cup|series|bowl)|champions? crowned)\b", re.I)),
    (.9, "Labor", re.compile(r"\b(lockout|strike|expansion|relocat\w+|realignment)\b", re.I)),
    (.8, "Discipline", re.compile(r"\b(suspend\w*|suspension|banned|arrest\w*|charged|scandal|investigat\w+)\b", re.I)),
    (.8, "Record", re.compile(r"\b(record-breaking|breaks? [\w' ]*record|sets? [\w' ]*record|milestone|historic)\b", re.I)),
    (.8, "Injury", re.compile(r"\b(torn|tears?|surgery|season-ending|out for (?:the )?season|out indefinitely|fractur\w+)\b", re.I)),
    (.8, "Upset", re.compile(r"\b(upsets?|stuns?|stunned|shocks?|shocker)\b", re.I)),
    (.6, "Coaching", re.compile(r"\b(fired|fires|hired|hires|resigns?|resigned|steps? down|retires?|retirement|head coach)\b", re.I)),
    (.5, "Clinch", re.compile(r"\b(clinch|clinche[sd])\b", re.I)),
    (.6, "Signing", re.compile(r"\b(signs?|signed|agrees? to|extension|free agent)\b", re.I)),
)
_TALK = re.compile(r"\b(mock|guide|rank(?:ed|ing|ings|s)?|grades?|proposals?|destinations?|predict\w*|picks?|"
                   r"odds|bets?|betting|how to watch|tv channel|reacts?|reactions?|fans?|rumou?rs?|"
                   r"power|fantasy|could|should|would|best|dream|package|highlights?|podcast|faq|projected|"
                   r"lineups?|after|how|why|what|questions?|respond\w*|schedule|says?|here's|\d+ \w+)\b|[?]", re.I)
_STAGE = ((1.0, re.compile(r"\b(quarterfinals?|semifinals?|national championship|championship game|finals?|super bowl|world series)\b", re.I)),
          (.6, re.compile(r"\b(playoffs?|wild card|divisional round|knockout)\b", re.I)))


def _clean(headline):
    text = (headline or "").translate({0x2019: "'", 0x2018: "'", 0x201c: '"', 0x201d: '"', 0x2010: "-", 0x2011: "-"})
    return re.sub(r"\s+[-|]\s+(?:The Athletic|[\w. ]+\.com)$", "", text).strip()


def _runs(text):
    """The headline as runs of words; punctuation and a possessive end a run."""
    runs, run, end = [], [], 0
    for m in _WORD.finditer(text):
        if run and text[end:m.start()].strip():
            runs.append(run)
            run = []
        word, end = m.group(0), m.end()
        owner = re.search(r"'s?$", word) or text[end:end + 1] == "'"
        run.append(re.sub(r"'s$", "", word).rstrip("."))
        if owner:
            runs.append(run)
            run = []
    return runs + [run] if run else runs


def _phrases(text):
    """{lowercase phrase: whether this headline proves it is a name}."""
    runs = _runs(text)
    words = [w for r in runs for w in r]
    rest = [w for w in words[1:] if w.lower() not in _SMALL and w[:1].isalpha()]
    sentence_case = bool(rest) and sum(w[0].isupper() for w in rest) <= .67 * len(rest)
    out = {}
    for run in runs:
        for i in range(len(run)):
            for n in (2, 3, 4):
                part = run[i:i + n]
                if len(part) < n or part[0].lower() in _SMALL or part[-1].lower() in _SMALL:
                    continue
                if not all(w[0].isalpha() for w in part):
                    continue
                named = sentence_case and all(w[0].isupper() for w in part if w.lower() not in _SMALL)
                key = " ".join(part).lower()
                out[key] = out.get(key, False) or named
    return out


def _load(con, now):
    image = "image_url" if has_image_column(con) else "NULL AS image_url"
    since = (now - timedelta(days=BASELINE_DAYS)).strftime("%Y-%m-%dT%H:%M")
    rows = []
    for raw in con.execute(
            f"""SELECT id,league,source,headline,body,url,published,first_seen,{image} FROM news_items
                WHERE published>=? AND first_seen<=?""", (since, now.strftime("%Y-%m-%d %H:%M:%S"))):
        row = dict(raw)
        stamp = _date(row["published"])
        if (not stamp or stamp > now or row["source"].lower() in SOCIAL
                or not re.match(r"https?://", row["url"] or "") or item_disqualified(row, now)):
            continue
        row["at"], row["text"] = stamp, _clean(row["headline"])
        row["phrases"] = _phrases(row["text"])
        row["outlet"] = _publisher(row)
        rows.append(row)
    return rows


def _outlets(rows):
    """Independent outlets: a syndicated headline is one report, whoever carries it."""
    seen, out = set(), set()
    for row in sorted(rows, key=lambda r: r["at"]):
        key = re.sub(r"[^a-z0-9]+", " ", row["text"].lower()).strip()
        if key not in seen:
            seen.add(key)
            out.add(row["outlet"].casefold())
    return out


def _weight(rows, known):
    """Outlet count with source authority: regular outlets 1, unknown ones .6."""
    return sum(1 if known[o] >= KNOWN_ROWS else .6 for o in _outlets(rows))


def _games(con, now):
    """Decisive games that are on now or close, as the league's scoreboard names them."""
    out = []
    try:
        rows = con.execute(
            """SELECT league,game_id,payload FROM scoreboard_snapshots
               WHERE state!='post' AND game_date BETWEEN ? AND ?""",
            ((now - timedelta(days=1)).strftime("%Y-%m-%d"),
             (now + timedelta(hours=GAME_HOURS)).strftime("%Y-%m-%d"))).fetchall()
    except Exception:  # a database without the scoreboard still ranks the news
        return out
    for league, game_id, payload in rows:
        game = json.loads(payload)
        start = _date(game.get("date"))
        title = game.get("subtitle") or ""
        stage = next((w for w, p in _STAGE if p.search(title)), 0)
        if stage and start and now - timedelta(hours=5) <= start <= now + timedelta(hours=GAME_HOURS):
            out.append({"league": league, "game_id": game_id, "title": title, "start": start, "stage": stage,
                        "phrases": set(_phrases(title)),
                        "away": (game.get("away") or {}).get("name"), "home": (game.get("home") or {}).get("name")})
    return sorted(out, key=lambda g: g["start"])


def _score(group, usual, games, now, known):
    n = len(_outlets(group["rows"]))
    reach = _weight(group["rows"], known)
    league = group["league"]
    # Coverage against this name's own normal day, so a sport's name never wins by being common.
    surprise = min(1.0, math.log2(1 + n / (usual + 1)) / 2)
    kind, event = None, 0.0
    for weight, label, pattern in _EVENTS:
        share = len(_outlets([r for r in group["rows"] if pattern.search(r["text"])])) / n
        if weight * min(1, share * 2) > event:
            kind, event = label, weight * min(1, share * 2)
    game = next((g for g in games if g["league"] == league and group["names"] & g["phrases"]), None)
    if game and game["stage"] > event:
        kind, event = "Postseason", game["stage"]
    newest = max(r["at"] for r in group["rows"])
    # The middle report dates the story, so one late follow-up does not make it new again.
    ages = sorted((now - r["at"]).total_seconds() / 3600 for r in group["rows"])
    fresh = .5 ** (ages[len(ages) // 2] / 24)
    if game:
        # A round is covered for days before it starts. The coming game keeps it current.
        fresh, surprise = max(fresh, .9), max(surprise, .6)
    return {"score": round(4 * math.log2(1 + reach) * surprise * (.35 + event) * fresh, 2), "outlets": n,
            "usual": round(usual, 2), "surprise": round(surprise, 2), "event": round(event, 2),
            "kind": kind, "fresh": round(fresh, 2), "game": game, "newest": newest}


def rank(con, now=None):
    """Every story group with its score and the parts of it, best first."""
    now = now or datetime.now(timezone.utc)
    rows = _load(con, now)
    edge = now - timedelta(hours=WINDOW_HOURS)
    current = [r for r in rows if r["at"] >= edge]
    past = [r for r in rows if r["at"] < edge]
    known = Counter(r["outlet"].casefold() for r in rows)
    names = {p for r in rows for p, named in r["phrases"].items() if named}
    members, before = defaultdict(list), defaultdict(list)
    for r in current:
        for p in r["phrases"]:
            if p in names:
                members[p].append(r)
    members = {p: m for p, m in members.items() if len(_outlets(m)) >= MIN_OUTLETS}
    for r in past:
        for p in r["phrases"]:
            if p in members:
                before[p].append(r)
    # Collection volume changes from day to day (it rose fourfold on 2026-12-26), so the usual
    # count is scaled to the size of the current window.
    scale = len(current) / max(len(past), 1)
    usual = {p: len(before[p]) * scale for p in members}
    members = {p: m for p, m in members.items() if usual[p] <= max(6, MAX_USUAL * len(current))}
    games = _games(con, now)

    def group(phrase, taken):
        rows_ = [r for r in members[phrase] if r["id"] not in taken]
        leagues = Counter(r["league"] for r in rows_ if r["league"] != "unclassified")
        return {"rows": rows_, "names": {phrase}, "league": leagues.most_common(1)[0][0] if leagues else None}

    ranked, taken, left = [], set(), set(members)
    while left:
        best = None
        for p in sorted(left):
            g = group(p, taken)
            if g["league"] is None or len(_outlets(g["rows"])) < MIN_OUTLETS:
                left.discard(p)
                continue
            s = _score(g, usual[p], games, now, known)
            if best is None or (s["score"], len(p)) > (best[1]["score"], len(best[0])):
                best = (p, s, g)
        if best is None:
            break
        phrase, score, g = best
        ids = {r["id"] for r in g["rows"]}
        # Names that travel with this one belong to the same story, and so do their rows.
        for p in sorted(left - {phrase}):
            theirs = {r["id"] for r in members[p]}
            if len(ids & theirs) >= max(2, .4 * min(len(theirs), len(ids))):
                g["names"].add(p)
                g["rows"] += [r for r in members[p] if r["id"] not in taken | {x["id"] for x in g["rows"]}
                              and r["league"] in (g["league"], "unclassified")]
        left -= g["names"]
        taken |= {r["id"] for r in g["rows"]}
        ranked.append({**g, **_score(g, usual[phrase], games, now, known), "subject": phrase, "known": known, "proper": names})
    return sorted(ranked, key=lambda s: -s["score"])


def _story(s):
    pattern = next((p for _, label, p in _EVENTS if label == s["kind"]), None)
    game = s["game"]
    teams = []
    if s["kind"] == "Postseason":
        pattern = _STAGE[0][1]
        # Prefer the headline about the next game: its teams, or its own name beyond the round's.
        teams = [t.rsplit(" ", 1)[0].lower() for t in (game["away"], game["home"]) if t]
    # What the scoreboard calls the next game that most of the group does not say ("Fiesta Bowl").
    said = Counter(p for r in s["rows"] for p in r["phrases"])
    own = {p for p in (game["phrases"] if game else ()) if p in s["proper"] and said[p] <= .2 * len(s["rows"])}
    central = Counter(n for r in s["rows"] for n in r["phrases"] if n in s["names"])

    def lead(r):
        """The headline that reports the event: names its subjects, says what happened, no talk."""
        special = bool(set(r["phrases"]) & own)
        return (2 * bool(special or (pattern and pattern.search(r["text"]))) + special - 2.5 * bool(_TALK.search(r["text"]))
                + sum(central[n] for n in r["phrases"] if n in central) / max(central.values())
                + .5 * sum(t in r["text"].lower() for t in teams)
                + .25 * bool((r["body"] or "").strip()) + min(.5, s["known"][r["outlet"].casefold()] / 200),
                -r["at"].timestamp())
    top = max(s["rows"], key=lead)
    # Another outlet's photo must be about the same subject: its subject for an event,
    # or a team in the next game for a round. Otherwise the page draws the matchup or no picture.
    def fits(r):
        if teams:
            return any(t in r["text"].lower() for t in teams)
        return s["subject"] in r["phrases"]
    photo = next((r for r in [top] + sorted(s["rows"], key=lead, reverse=True)
                  if https_image(r["image_url"]) and (r is top or fits(r))), None)
    sources = {}
    for r in sorted(s["rows"], key=lead, reverse=True):
        sources.setdefault(r["outlet"].casefold(), {"source": r["outlet"], "url": r["url"], "headline": r["text"]})
    summary = (top["body"] or "").strip()
    if len(summary) > 220:
        summary = summary[:217].rsplit(" ", 1)[0] + "…"
    iso = lambda d: d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"id": top["id"], "league": s["league"], "kind": s["kind"], "headline": top["text"], "summary": summary,
            "url": top["url"], "source": top["outlet"], "published": iso(top["at"]), "updated": iso(s["newest"]),
            "image_url": https_image(photo["image_url"]) if photo else None,
            "image_source": photo["outlet"] if photo else None,
            "source_count": s["outlets"], "sources": list(sources.values())[1:4],
            "game": game and {"league": game["league"], "game_id": game["game_id"], "title": game["title"],
                              "away": game["away"], "home": game["home"], "start_time": iso(game["start"])},
            # Around the Leagues can include articles beyond the three linked outlets.
            "related_headlines": sorted({r["headline"] for r in s["rows"]}),
            "score": s["score"]}


def select(ranked):
    out, used = [], Counter()
    for s in ranked:
        if s["score"] < MIN_SCORE or len(out) == LIMIT:
            break
        if used[s["league"]] < PER_LEAGUE:
            used[s["league"]] += 1
            out.append(s)
    return out


def top_stories(con, now=None):
    return [_story(s) for s in select(rank(con, now))]
