"""Fetching: ESPN news API + RSS feeds, with text/date cleaning helpers."""
import datetime
import email.utils
import html
import os
import re
import urllib.request
import urllib.parse
from html.parser import HTMLParser
import xml.etree.ElementTree as ET

from paced_http import Fetcher
from news_editorial import https_image

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"

# Outside the repo so uvicorn --reload (which watches backend/) never restarts
# the dev server when the collector writes cache files.
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".hermes", "news-cache")

ESPN_NEWS = {
    "nfl": "https://site.web.api.espn.com/apis/site/v2/sports/football/nfl/news?limit=25",
    "mlb": "https://site.web.api.espn.com/apis/site/v2/sports/baseball/mlb/news?limit=25",
    "mls": "https://site.web.api.espn.com/apis/site/v2/sports/soccer/usa.1/news?limit=25",
    "ncaaf": "https://site.web.api.espn.com/apis/site/v2/sports/football/college-football/news?limit=25",
    "nba": "https://site.web.api.espn.com/apis/site/v2/sports/basketball/nba/news?limit=25",
    "nhl": "https://site.web.api.espn.com/apis/site/v2/sports/hockey/nhl/news?limit=25",
    "ufc": "https://site.web.api.espn.com/apis/site/v2/sports/mma/ufc/news?limit=25",
    # Added 2026-08-30. Tennis News tab (leagues/tennis?tab=news) reads the
    # combined atp+wta feed via /api/news/atp + /api/news/wta with no rows to
    # combine — verified live, both endpoints return 200/real articles.
    "atp": "https://site.web.api.espn.com/apis/site/v2/sports/tennis/atp/news?limit=25",
    "wta": "https://site.web.api.espn.com/apis/site/v2/sports/tennis/wta/news?limit=25",
    # Added 2026-08-10. The cross-border conversation had no article anchors
    # because usa.1 is the MLS wire and nothing else: Liga MX and the tournament
    # itself were invisible to us.
    "leaguescup": "https://site.web.api.espn.com/apis/site/v2/sports/soccer/concacaf.leagues.cup/news?limit=25",
    "ligamx": "https://site.web.api.espn.com/apis/site/v2/sports/soccer/mex.1/news?limit=25",
    # ESPN's SPORT-WIDE soccer rollup. NOT in the default league list — measured
    # 2026-08-10 and it is a net negative today: of 50 items, 84% are
    # competitions we do not cover (Premier League, La Liga, WAFCON, A-League,
    # NWSL), and the 16% that DO classify are mostly wrong — "Rangers CEO" went
    # to mlb (Texas Rangers), "Chicago Stars vs Bay FC" to nhl (Dallas Stars),
    # a WAFCON report to nfl. Soccer club names collide with North American
    # ones across every sport, and the classifier has no sport context to
    # separate them. Opt in with --leagues soccerall to test; wiring it into
    # the nightly run needs that guard first.
    "soccerall": "https://site.web.api.espn.com/apis/site/v2/sports/soccer/all/news?limit=50",
}

# ESPN's feed key -> the league we file it under. Leagues Cup is MLS *and*
# Liga MX; per PLAN §10 it files under mls for now. Liga MX items get no hint —
# the classifier decides from the text rather than us mislabelling them.
_ESPN_LEAGUE_HINT = {"leaguescup": "mls", "ligamx": None, "soccerall": None}

RSS_FEEDS = [
    ("deadspin", "https://deadspin.com/rss/"),  # /rss 308→/rss/ (Py3.8 urllib won't follow 308)
    ("awfulannouncing", "https://www.awfulannouncing.com/feed"),
    ("fansided", "https://fansided.com/feed/"),
    ("sbnation", "https://www.sbnation.com/rss/index.xml"),
    ("dotesports", "https://dotesports.com/feed"),
]

# Ingest path: NO retry ladder (espn-request-budget doctrine §6) — a 403 means
# "this host is spent"; fail fast, record the FETCH ERROR row, move on. A
# sleeping ladder is how a batch job burns 10 minutes discovering a wall.
# UA matters: measured 2026-08-07 — site.api.espn.com/news 403s the Chrome UA
# but answers the curl UA (200, full article lists). DEFAULT_HDRS (Chrome)
# is what the shared Fetcher uses; override headers here so the news endpoint
# is actually reachable. One request per league, count-budgeted like the rest.
_ESPN_FETCHER = Fetcher(min_interval=0.5, retry_waits=(), cache_dir=CACHE_DIR,
                        cache_ttl=3600, host_budget=20,
                        headers={"User-Agent": "curl/8.5.0"})

_RSS_FETCHER = Fetcher(min_interval=1.0, retry_waits=(), cache_dir=CACHE_DIR,
                       cache_ttl=3600, host_budget=4)

def espn_image(article):
    for image in article.get("images") or []:
        if isinstance(image, dict):
            url = https_image(image.get("url") or image.get("href"))
            if url:
                return url
    for field, image_field in (("athletes", "headshot"), ("teams", "logo")):
        entities = article.get(field)
        if isinstance(entities, list) and len(entities) == 1 and isinstance(entities[0], dict):
            entity = entities[0]
            metadata = entity.get(image_field)
            if entity.get("id") and isinstance(metadata, dict):
                url = https_image(metadata.get("href") or metadata.get("url"))
                if url:
                    return url
    return None

class _OpenGraphParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.image = None

    def handle_starttag(self, tag, attrs):
        if tag != "meta" or self.image:
            return
        attrs = dict(attrs)
        if (attrs.get("property") or "").lower() in ("og:image", "og:image:secure_url"):
            self.image = https_image(attrs.get("content"))


def parse_og_image(html_text):
    parser = _OpenGraphParser()
    parser.feed(html_text)
    return parser.image


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Never follow a publisher redirect to an unapproved origin.
        return None


def enrich_open_graph(items):
    """Opt-in only: configured hosts must permit HTML and image use.

    Fixed bounded attempts, no requests from API/browser, no redirects, and
    no guessing image URLs. The existing RSS/API metadata always wins.
    """
    allowed = {host.strip().lower() for host in
               os.environ.get("LP_NEWS_OG_ALLOWED_HOSTS", "").split(",") if host.strip()}
    if not allowed:
        return
    opener = urllib.request.build_opener(_NoRedirect())
    attempts = 0
    seen = set()
    for item in items:
        if attempts >= 8:
            break
        link = item.get("url", "")
        if item.get("image_url") or link in seen:
            continue
        try:
            parsed = urllib.parse.urlsplit(link)
            if (parsed.scheme != "https" or parsed.hostname not in allowed
                    or parsed.username or parsed.password or parsed.port not in (None, 443)):
                continue
            seen.add(link)
            attempts += 1
            request = urllib.request.Request(link, headers={"User-Agent": "LegendaryPicks News metadata"})
            with opener.open(request, timeout=6) as response:
                if response.headers.get_content_type() != "text/html":
                    continue
                image = parse_og_image(response.read(131072).decode("utf-8", "replace"))
                if image:
                    item["image_url"] = image
        except (OSError, ValueError) as exc:
            print("OG metadata unavailable:", item.get("source"), str(exc)[:120])


def rss_image(item):
    media = "{http://search.yahoo.com/mrss/}"
    for tag in (media + "content", media + "thumbnail", "enclosure",
                "{http://www.w3.org/2005/Atom}link"):
        for el in item.iter(tag):
            if tag == "enclosure" or tag.endswith("}link"):
                if not (el.get("type") or "").startswith("image/"):
                    continue
            if el.get("medium") not in (None, "image"):
                continue
            url = https_image(el.get("url") or el.get("href"))
            if url:
                return url
    return None

_TAG_RE = re.compile(r"<[a-zA-Z/!][^>]{0,200}>")

def _clean(text: str) -> str:
    """Publisher text as a reader should see it.

    Feeds hand us escaped entities, and SB Nation's Atom escapes them TWICE —
    the reader saw the literal `Purdue&#8217;s new AD` on the news page
    (Micah, 2026-08-09). Unescape until stable (bounded), drop any markup the
    unescape revealed, collapse whitespace.
    """
    s = (text or "").strip()
    for _ in range(3):
        if "&" not in s:
            break
        u = html.unescape(s)
        if u == s:
            break
        s = u
    if "<" in s:
        s = _TAG_RE.sub(" ", s)
    return " ".join(s.split())

def _iso(published: str) -> str:
    """Normalize any publisher date to UTC ISO 8601 so ORDER BY published works.

    `published` is sorted as TEXT in SQL, so every row must share one shape.
    RFC 822 ("Thu, 06 Aug 2026 23:00:40 +0000"), ISO with an offset
    ("2026-08-06T17:39:23-04:00") and ISO Zulu all become "...THH:MM:SSZ".
    An unparseable value is returned as-is rather than dropped.
    """
    p = (published or "").strip()
    if not p:
        return ""
    dt = None
    if "," in p or p[:3].isalpha():
        try:
            dt = email.utils.parsedate_to_datetime(p)
        except Exception:
            dt = None
    if dt is None:
        try:
            dt = datetime.datetime.fromisoformat(p.replace("Z", "+00:00"))
        except Exception:
            return p
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _http_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "replace")

# ESPN's www host 403s this datacenter IP for every user agent (measured
# 2026-08-10: identical 919-byte refusal for curl, Safari, Googlebot and
# facebookexternalhit — it is an edge block, not UA sniffing). The article
# itself is served as JSON, with the FULL story body, by the now.core API host,
# which answers us fine. ESPN blocks per host, not per IP.
_STORY_API = "https://now.core.api.espn.com/v1/sports/news/%s"

_STORY_ID_RE = re.compile(r"/id/(\d+)")

def fetch_espn_story(url_or_id):
    """Full text of one ESPN story, by article URL or id.

    The news feeds carry a headline and a one-line description; the argument
    lives in the body. This is how a feature we find by hand becomes a real
    citable receipt in the corpus instead of a link we cannot read.
    """
    m = _STORY_ID_RE.search(str(url_or_id))
    story_id = m.group(1) if m else str(url_or_id).strip()
    d = _ESPN_FETCHER.json(_STORY_API % story_id)
    heads = d.get("headlines") or []
    if not heads:
        return None
    h = heads[0]
    body = _clean(_TAG_RE.sub(" ", h.get("story") or ""))
    links = h.get("links") or {}
    web = (links.get("web") or {}).get("href") or ""
    return {
        "source": "espn-feature",
        "headline": _clean(h.get("headline", "")),
        "body": body or _clean(h.get("description", "")),
        "url": web or "https://www.espn.com/story/_/id/%s" % story_id,
        "published": _iso(h.get("published", "")),
        "image_url": espn_image(h),
    }

def collect_espn(leagues):
    items = []
    for league in leagues:
        url = ESPN_NEWS[league]
        try:
            d = _ESPN_FETCHER.json(url)
            for a in d.get("articles", []):
                items.append({
                    "source": "espn-" + league,
                    "headline": _clean(a.get("headline", "")),
                    "body": _clean(a.get("description", "")),
                    "url": (a.get("links", {}).get("web", {}).get("href")
                            or a.get("link", {}).get("href") or ""),
                    "published": _iso(a.get("published", "")),
                    "image_url": espn_image(a),
                })
        except Exception as e:
            items.append({"source": "espn-" + league, "headline": "FETCH ERROR: %s" % e,
                          "body": "", "url": "", "published": ""})
    return items

def collect_rss():
    items = []
    for name, url in RSS_FEEDS:
        try:
            root = ET.fromstring(_RSS_FETCHER.text(url))
            # RSS 2.0 <item> or Atom <entry> (SB Nation is Atom).
            for it in list(root.iter("item")) + list(root.iter("{http://www.w3.org/2005/Atom}entry")):
                def txt(tag):
                    el = it.find(tag)
                    if el is None:
                        el = it.find("{http://www.w3.org/2005/Atom}" + tag)
                    return (el.text or "").strip() if el is not None else ""
                title, link, desc = txt("title"), txt("link"), txt("summary") or txt("description")
                if not title:
                    continue
                if not link:
                    link_el = it.find("{http://www.w3.org/2005/Atom}link")
                    if link_el is not None:
                        link = link_el.get("href", "")
                items.append({"source": name, "headline": _clean(title),
                              "body": _clean(desc), "url": link,
                              "published": _iso(txt("pubDate") or txt("published") or txt("updated")),
                              "image_url": rss_image(it)})
        except Exception as e:
            items.append({"source": name, "headline": "FETCH ERROR: %s" % e,
                          "body": "", "url": "", "published": ""})
    return items

