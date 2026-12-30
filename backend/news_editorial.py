"""Publisher-first editorial feed. No model calls or publisher I/O on reads."""
from datetime import datetime, timedelta, timezone
import card_image_capture as audit
import re
from urllib.parse import urlsplit

from news_classifier import FEED_LEAGUES
from news_quality import item_disqualified, item_score

FEATURED_LIMIT = 3
LATEST_LIMIT = 20
WINDOW_DAYS = 7
SOCIAL = {"x", "bluesky", "x-search", "google-news"}
# Significance beyond transactions: business, governance, records and events.
IMPACT = re.compile(r"\b(cuts ties|partnership|endorsement|scandal|expansion|investigat\w*|"
                    r"suspend\w*|bann?ed|resign\w*|record|milestone|champion\w*|"
                    r"retires?|lawsuit|labor deal|salary.cap|fired|dies|death)\b", re.I)
STOP = set("a an the to of for in on is as at and with from after by says report reports".split())


def https_image(value):
    if not isinstance(value, str):
        return None
    try:
        url = urlsplit(value)
        if url.scheme == "https" and url.hostname and not url.username and not url.password:
            return value
    except ValueError:
        pass
    return None


def has_image_column(con):
    return "image_url" in {row[1] for row in con.execute("PRAGMA table_info(news_items)")}


def ensure_image_column(con):
    """Additive migration, run by the API at startup and by nothing else.

    The host jobs run this checkout against the production database too, and the schema there
    must not change before production runs this code."""
    if not has_image_column(con):
        con.execute("ALTER TABLE news_items ADD COLUMN image_url TEXT")


def _date(value):
    try:
        dt = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


# Stored source keys are machine keys ("espn-nba", "sbnation") or Google News
# publisher names lowercased at ingestion ("cbs sports"). Readers see the
# outlet's own name. Keys are compared with spaces, hyphens and dots removed.
PUBLISHER_NAMES = {
    "espn": "ESPN", "deadspin": "Deadspin", "awfulannouncing": "Awful Announcing",
    "fansided": "FanSided", "sbnation": "SB Nation", "dotesports": "Dot Esports",
    "cbssports": "CBS Sports", "theathletic": "The Athletic", "yahoosports": "Yahoo Sports",
    "nbcsports": "NBC Sports", "foxsports": "FOX Sports", "usatoday": "USA Today",
    "usatodaysports": "USA Today Sports", "bleacherreport": "Bleacher Report",
    "si": "Sports Illustrated", "sicom": "Sports Illustrated", "sportsillustrated": "Sports Illustrated",
    "thespun": "The Spun", "theringer": "The Ringer", "apnews": "AP News",
    "associatedpress": "Associated Press", "reuters": "Reuters",
    "nflcom": "NFL.com", "nbacom": "NBA.com", "nhlcom": "NHL.com",
    "mlbcom": "MLB.com", "profootballtalk": "ProFootballTalk",
    "rotowire": "RotoWire", "pff": "PFF", "nytimes": "The New York Times",
    "thenewyorktimes": "The New York Times", "washingtonpost": "The Washington Post",
    "sportingnews": "Sporting News", "wsj": "The Wall Street Journal", "247sports": "247Sports",
}
_SMALL = {"a", "an", "and", "at", "for", "in", "of", "on", "the", "to"}


def _publisher(row):
    source = (row["source"] or "").strip()
    lowered = source.lower()
    if lowered.startswith("espn-") or lowered == "espn":
        return "ESPN"
    key = re.sub(r"[\s.\-_]+", "", lowered)
    if key in PUBLISHER_NAMES:
        return PUBLISHER_NAMES[key]
    if source != lowered:
        return source  # already has the outlet's own casing
    words = re.split(r"[\s\-_]+", source)
    return " ".join(w if i and w in _SMALL else w[:1].upper() + w[1:]
                    for i, w in enumerate(words) if w)


def _tokens(headline):
    return set(re.findall(r"[a-z0-9]+", headline.lower())) - STOP


# A wire rewrite and an analysis piece rarely share a sentence. Match
# event families only with a shared subject and a second identifying anchor.
_EVENT_PATTERNS = [
    ("separation", re.compile(r"\b(terminat\w+|end(?:s|ed|ing)?|split|breakup|cuts? ties|part ways|drops?|dropped|loses?|lost|severs?|firing)\b", re.I)),
    ("agreement", re.compile(r"\b(signs?|signed|extends?|renew\w*|agrees?|inks?)\b", re.I)),
    ("expansion", re.compile(r"\bexpansion\b", re.I)),
]
_CONTEXT = re.compile(r"\b(lifetime|shoe|sneaker|terminat\w*|split|dropped|cuts? ties|breakup|sponsor\w*|endorsement|partnership|deal|contract)\b", re.I)
_GENERIC = set(("the new how why what after sources sports league star report team "
                "nba nfl nhl mlb mls ufc ncaaf espn faq first breaking lawyer attorney "
                "lifetime contract deal partnership terminates ends split signs shock "
                "drops loses expansion owner owners vote trade player coach news").split())
_PROPER_PAIR = re.compile(r"(?=\b([A-Z][a-z]{2,} [A-Z][a-z]{2,})\b)")
_EXPANSION_EVENT = re.compile(r"\b(approv\w+|award\w+|celebrat\w+|announc\w+|lands?|wins?|reacts?|timeline)\b", re.I)
_IN_GAME_INJURY = re.compile(r"\b(exits?|leaves?|left|loses?|lose)\b", re.I)


def _proper_pairs(title):
    return {pair.lower() for pair in _PROPER_PAIR.findall(title)
            if not set(pair.lower().split()) & _GENERIC}


def _event(row):
    title = row["headline"]
    anchors = {word.lower() for word in re.findall(r"\b[A-Z][A-Za-z]{2,}\b", title)} - _GENERIC
    family = next((name for name, pattern in _EVENT_PATTERNS if pattern.search(title)), None)
    if family == "separation" and not _CONTEXT.search(title):
        family = None
    return family, anchors - STOP


def _same_story(a, b):
    if a["league"] != b["league"]:
        return False
    family, anchors = a["_event"] if "_event" in a else _event(a)
    other, other_anchors = b["_event"] if "_event" in b else _event(b)
    # Near-identical wording can reverse meaning or describe different outcomes.
    if bool(re.search(r"\b(no|not|denies|denied|never)\b", a["headline"], re.I)) != bool(
            re.search(r"\b(no|not|denies|denied|never)\b", b["headline"], re.I)):
        return False
    if family and other and family != other:
        return False
    age = abs(_date(a["published"]) - _date(b["published"]))
    a_title, b_title = a["headline"], b["headline"]
    pairs = _proper_pairs(a_title) & _proper_pairs(b_title)
    if (age <= timedelta(hours=12) and a["layer"] == b["layer"] == "injury"
            and a["source"] == b["source"] and pairs and "injury" in _tokens(a_title)
            and "injury" in _tokens(b_title)
            and _IN_GAME_INJURY.search(a_title) and _IN_GAME_INJURY.search(b_title)):
        return True
    if family and family == other:
        shared = anchors & other_anchors
        if age > timedelta(hours=48):
            return False
        if family == "expansion":
            if pairs and _EXPANSION_EVENT.search(a_title) and _EXPANSION_EVENT.search(b_title):
                return True
            if shared and ("faq" in a_title.lower() or "faq" in b_title.lower()):
                return True
        elif anchors - shared and other_anchors - shared:
            # A shared club name can cover two different signings.
            return False
        elif len(shared) >= 3 and _CONTEXT.search(a["headline"]) and _CONTEXT.search(b["headline"]):
            return True
    x, y = a.get("_tokens") or _tokens(a["headline"]), b.get("_tokens") or _tokens(b["headline"])
    common = len(x & y)
    # Conservative match: avoid grouping different developments merely because
    # they mention the same athlete. No inferred corroboration from names alone.
    return bool(x and y and (x == y or (common >= 5 and common / len(x | y) >= .65)))


def rank_editorial(rows, now=None):
    now = now or datetime.now(timezone.utc)
    eligible = []
    for row in rows:
        row = dict(row)
        stamp = _date(row["published"])
        if (not stamp or stamp > now or now - stamp > timedelta(days=WINDOW_DAYS)
                or row["source"].lower() in SOCIAL or row["layer"] == "speculation"
                or row["league"] == "unclassified" or item_disqualified(row, now)):
            continue
        try:
            link = urlsplit(row["url"])
            if link.scheme not in ("https", "http") or not link.hostname:
                continue
        except ValueError:
            continue
        row["published"] = stamp.astimezone(timezone.utc).isoformat()
        row["_event"] = _event(row)
        row["_tokens"] = _tokens(row["headline"])
        eligible.append(row)
    eligible.sort(key=lambda row: (row["published"], row["id"]), reverse=True)
    clusters = {}
    for row in eligible:
        league_clusters = clusters.setdefault(row["league"], [])
        group = next((g for g in league_clusters if _same_story(g[0], row)), None)
        if group is None:
            league_clusters.append([row])
        else:
            group.append(row)

    ranked = []
    for group in (g for groups in clusters.values() for g in groups):
        def quality(row):
            age = (now - _date(row["published"])).total_seconds() / 3600
            return (item_score(row, now) + 4 * 0.5 ** (age / 12)
                    + (2 if IMPACT.search(row["headline"]) else 0))
        # Prefer straight reporting for a developing event over a reaction
        # or FAQ. Retain the actual linked publisher's headline and deck.
        def selection(row):
            penalty = 2 if re.search(r"\b(faq|lawyer|attorney|reacts?|explaining|celebrat\w+|timeline)\b", row["headline"], re.I) else 0
            return quality(row) - penalty
        representative = max(group, key=selection)
        sources = {}
        for row in group:
            publisher = _publisher(row)
            sources.setdefault(publisher.casefold(), {"source": publisher, "url": row["url"]})
        age = (now - _date(group[0]["published"])).total_seconds() / 3600
        score = max(map(quality, group)) + min(3, len(sources) - 1) * 1.5
        image = https_image(representative.get("image_url"))
        image_source = _publisher(representative) if image else None
        if not image:
            for candidate in group:
                image = https_image(candidate.get("image_url"))
                if image:
                    image_source = _publisher(candidate)
                    break
        summary = (representative.get("body") or "").strip()
        if len(summary) > 220:
            summary = summary[:217].rsplit(" ", 1)[0] + "…"
        story = {
            "id": representative["id"], "league": representative["league"],
            "headline": representative["headline"], "url": representative["url"],
            "source": _publisher(representative), "published": group[0]["published"],
            "summary": summary, "image_url": image, "image_source": image_source,
            "source_count": len(sources),
            "sources": list(sources.values())[:5],
        }
        # An article need not have any existing conversation or special layer.
        # Ordinary unclassified-by-topic publisher articles remain eligible for
        # latest; recent substantive, high-impact articles can lead.
        feature = age <= 72 and (representative["layer"] != "other" or
                    representative.get("key_player") or IMPACT.search(representative["headline"])
                    or len(sources) > 1)
        ranked.append((score, bool(feature), story))
    ranked.sort(key=lambda value: (value[0], value[2]["published"], value[2]["id"]), reverse=True)
    featured = [story for _, feature, story in ranked if feature][:FEATURED_LIMIT]
    # If there is no qualified current lead, don't promote stale copy just to fill a slot.
    ids = {story["id"] for story in featured}
    latest = sorted((story for _, _, story in ranked if story["id"] not in ids),
                    key=lambda story: (story["published"], story["id"]), reverse=True)[:LATEST_LIMIT]
    return {"featured": featured, "latest": latest}


@audit.capture("publisher")
def editorial_feed(con, league=None, now=None, only=None):
    """`only`: rank only these leagues together (Home's Top Stories ranks the leagues the
    reader follows, so another league cannot take a featured place before ranking)."""
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=WINDOW_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    columns = {row[1] for row in con.execute("PRAGMA table_info(news_items)")}
    image = "image_url" if "image_url" in columns else "NULL AS image_url"
    # Bound candidates independently per league so busy leagues cannot starve a
    # quieter league before ranking. Include ordinary publisher news ('other').
    # Correct old feed labels before partitioning, including rows that were
    # previously stored under the wrong league. No writes on the read path.
    cases = " ".join("WHEN ? THEN ?" for _ in FEED_LEAGUES)
    params = [value for pair in FEED_LEAGUES.items() for value in pair]
    rows = con.execute(f"""
        WITH scoped AS (
          SELECT id, CASE source {cases} ELSE league END AS league,
                 layer,headline,body,url,source,published,key_player,{image}
          FROM news_items WHERE published >= ?
          AND layer != 'speculation' AND lower(source) NOT IN ('x','bluesky','x-search','google-news')
        )
        SELECT * FROM (
          SELECT scoped.*,
            ROW_NUMBER() OVER (PARTITION BY league ORDER BY published DESC,id DESC) AS rn
          FROM scoped WHERE league != 'unclassified'
        ) WHERE rn <= 150 ORDER BY published DESC,id DESC
        """, (*params, cutoff)).fetchall()
    groups = {}
    for row in rows:
        row = dict(row)
        group = groups.setdefault(row["league"], [])
        if len(group) < 150:
            group.append(row)
    leagues = sorted({"tennis" if lg in ("atp", "wta") else lg for lg in groups})
    if only:
        wanted = {lg for name in only for lg in (("atp", "wta") if name == "tennis" else (name,))}
        candidates = [r for lg, group in groups.items() if lg in wanted for r in group]
    elif league == "tennis":
        candidates = groups.get("atp", []) + groups.get("wta", [])
    elif league:
        candidates = groups.get(league, [])
    else:
        candidates = [r for lg, group in groups.items() if lg != "esports" for r in group]
    return {"leagues": leagues, **rank_editorial(candidates, now)}
