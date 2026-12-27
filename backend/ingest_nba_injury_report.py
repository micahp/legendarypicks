#!/usr/bin/env python3
"""Store the NBA's official injury report (the league's own PDF, published every 15 minutes).

Source: www.nba.com/players/injury-report lists every report of the day as a PDF on
ak-static.cms.nba.com. Each run reads that list, takes the newest report, and stores it
whole: every listed player with the league's own status word (Out, Doubtful, Questionable,
Probable, Available) and reason, plus every team the report covers, including teams marked
NOT YET SUBMITTED. Two requests a run. A report already stored is not fetched again.

Parsing uses word positions (`pdftotext -bbox`), not text columns: the text layout shifts
from page to page, the PDF coordinates do not. Columns come from the header row on page 1.

Meaning, kept as the publisher states it:
- a team's status for its players is the newest report in which that team SUBMITTED;
- a player that report does not list carries no designation (not "healthy", not "out");
- a status applies to the game named on that row, not to a week.

Players resolve to LP ids through the published roster: same team, same folded name.
Anything ambiguous stays unresolved and is counted. Nothing is guessed.
A report that parses to no rows, or a row with an unknown status or team, fails the run.
Dry run by default; --apply writes.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.request
from zone_info import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paced_http  # noqa: E402
from audit_league_stats import _identity_name_key  # noqa: E402
from team_codes import normalize  # noqa: E402

DB = os.environ.get("LP_DB_PATH") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "picks.db")
INDEX_URL = "https://www.nba.com/players/injury-report"
REPORT_HOST = "https://ak-static.cms.nba.com/referee/injury/"
STATUSES = ("Out", "Doubtful", "Questionable", "Probable", "Available")
NOT_SUBMITTED = "NOT YET SUBMITTED"
ET = ZoneInfo("America/New_York")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
_NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
_PAGE = re.compile(r"<page ")
_TITLE = re.compile(r"Injury Report: (\d\d/\d\d/\d\d) (\d\d:\d\d [AP]M)")
_MATCHUP = re.compile(r"^([A-Z]{2,3})@([A-Z]{2,3})$")

SCHEMA = """
CREATE TABLE IF NOT EXISTS nba_injury_reports (
    report_url TEXT PRIMARY KEY,
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    entry_count INTEGER NOT NULL,
    team_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS nba_injury_report_teams (
    report_url TEXT NOT NULL REFERENCES nba_injury_reports(report_url),
    game_date TEXT NOT NULL,
    matchup TEXT NOT NULL,
    team TEXT NOT NULL,
    submitted INTEGER NOT NULL CHECK (submitted IN (0, 1)),
    PRIMARY KEY (report_url, game_date, team)
);
CREATE TABLE IF NOT EXISTS nba_injury_report_entries (
    report_url TEXT NOT NULL REFERENCES nba_injury_reports(report_url),
    game_date TEXT NOT NULL,
    matchup TEXT NOT NULL,
    team TEXT NOT NULL,
    player_name TEXT NOT NULL,
    player_id INTEGER,
    status TEXT NOT NULL,
    reason TEXT,
    PRIMARY KEY (report_url, game_date, team, player_name)
);
CREATE INDEX IF NOT EXISTS idx_nba_injury_teams_team ON nba_injury_report_teams(team, submitted);
"""


class ReportError(RuntimeError):
    pass


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            paced_http.record_spend(url, getattr(response, "status", 200))
            return body
    except urllib.error.HTTPError as exc:
        paced_http.record_spend(url, exc.code, note="raised")
        raise


def latest_report_url(index_html: str) -> str:
    match = _NEXT_DATA.search(index_html)
    if not match:
        raise ReportError("injury report page has no __NEXT_DATA__")
    reports = json.loads(match.group(1))["props"]["pageProps"]["injuryReports"]["reports"]
    urls = [r["url"] for r in reports if str(r.get("url", "")).startswith(REPORT_HOST)]
    if not urls:
        raise ReportError("injury report page lists no reports")
    return urls[-1]  # the page lists the day's reports oldest first


def _words(pdf_bytes: bytes):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "report.pdf")
        with open(path, "wb") as fh:
            fh.write(pdf_bytes)
        out = subprocess.run(["pdftotext", "-bbox", path, "-"], capture_output=True,
                             text=True, check=True, timeout=60).stdout
    pages = _PAGE.split(out)[1:]
    for page_no, page in enumerate(pages):
        for m in _WORD.finditer(page):
            yield page_no, float(m.group(1)), float(m.group(2)), html.unescape(m.group(5))


def _rows(words):
    """Group words into rows by page and line, sorted top to bottom."""
    rows: dict[tuple[int, float], list] = {}
    for page, x, y, text in words:
        rows.setdefault((page, round(y, 1)), []).append((x, text))
    return [(page, y, sorted(ws)) for (page, y), ws in sorted(rows.items())]


def parse_report(pdf_bytes: bytes) -> dict:
    rows = _rows(_words(pdf_bytes))
    published = None
    columns = None
    for _, _, ws in rows:
        line = " ".join(t for _, t in ws)
        if published is None and (m := _TITLE.search(line)):
            published = dt.datetime.strptime(f"{m.group(1)} {m.group(2)}", "%m/%d/%y %I:%M %p")
        if columns is None and line.startswith("Game Date") and "Reason" in line:
            heads = {}
            for i, (x, t) in enumerate(ws):
                nxt = ws[i + 1][1] if i + 1 < len(ws) else ""
                key = {"Game": {"Date": "date", "Time": "time"}.get(nxt), "Matchup": "matchup",
                       "Team": "team", "Player": "player", "Current": "status",
                       "Reason": "reason"}.get(t)
                if key and key not in heads:
                    heads[key] = x
            if set(heads) != {"date", "time", "matchup", "team", "player", "status", "reason"}:
                raise ReportError(f"unexpected header: {line}")
            columns = sorted(heads.items(), key=lambda kv: kv[1])
    if published is None or columns is None:
        raise ReportError("report title or header row not found")

    def cells(ws):
        out = {k: [] for k, _ in columns}
        for x, t in ws:
            key = columns[0][0]
            for name, start in columns:
                if x >= start - 4:
                    key = name
            out[key].append(t)
        return {k: " ".join(v) for k, v in out.items()}

    lines = []
    for page, y, ws in rows:
        text = " ".join(t for _, t in ws)
        if _TITLE.search(text) or text.startswith("Game Date") or re.match(r"^Page \d+ of \d+$", text):
            continue
        lines.append((page, y, cells(ws)))

    # A reason that wraps sits on lines just above and below its player's line.
    entry_idx = [i for i, (_, _, c) in enumerate(lines) if c["player"] and c["status"]]
    reason_parts = {i: [] for i in entry_idx}
    for i, (page, y, c) in enumerate(lines):
        only_reason = c["reason"] and not any(c[k] for k in ("date", "time", "matchup", "team", "player", "status"))
        if not only_reason:
            continue
        near = [j for j in entry_idx if lines[j][0] == page]
        if near:
            j = min(near, key=lambda j: abs(lines[j][1] - y))
            reason_parts[j].append((y, c["reason"]))
            continue
        # A reason can wrap onto the next page, where no player line is: it ends the last one.
        before = [j for j in entry_idx if j < i]
        if not before:
            raise ReportError(f"reason text before any player: {c['reason']}")
        reason_parts[before[-1]].append((10_000 + page * 1_000 + y, c["reason"]))

    date = matchup = team_name = None
    entries, teams = [], {}
    for i, (_, y, c) in enumerate(lines):
        if c["date"]:
            date = dt.datetime.strptime(c["date"], "%m/%d/%Y").date().isoformat()
        if c["matchup"]:
            if not _MATCHUP.match(c["matchup"]):
                raise ReportError(f"bad matchup: {c['matchup']}")
            matchup = c["matchup"]
        if c["team"]:
            team_name = c["team"]
        is_entry = i in reason_parts
        not_submitted = NOT_SUBMITTED in c["reason"] or NOT_SUBMITTED in c["status"]
        if not (is_entry or not_submitted):
            if c["team"] or c["matchup"] or c["date"]:
                continue
            if c["reason"]:
                continue  # wrapped reason, attached above
            raise ReportError(f"unparsed line: {c}")
        if not (date and matchup and team_name):
            raise ReportError(f"row before its game or team: {c}")
        key = (date, team_name)
        if not_submitted:
            teams[key] = {"game_date": date, "matchup": matchup, "team_name": team_name, "submitted": 0}
            continue
        teams.setdefault(key, {"game_date": date, "matchup": matchup, "team_name": team_name, "submitted": 1})
        if c["status"] not in STATUSES:
            raise ReportError(f"unknown status {c['status']!r} for {c['player']}")
        parts = sorted(reason_parts[i] + ([(y, c["reason"])] if c["reason"] else []))
        entries.append({"game_date": date, "matchup": matchup, "team_name": team_name,
                        "player_name": c["player"], "status": c["status"],
                        "reason": " ".join(p for _, p in parts).replace(" / ", " / ").strip() or None})
    if not teams:
        raise ReportError("report lists no teams")
    return {"published_at": published.replace(tzinfo=ET).astimezone(dt.timezone.utc),
            "entries": entries, "teams": list(teams.values())}


def team_code(team_name: str, matchup: str) -> str:
    """The row's team is one of the two in its matchup; match on the nickname."""
    away, home = _MATCHUP.match(matchup).groups()
    nickname = team_name.split()[-1].lower()
    candidates = [code for code in (away, home) if _NICKNAMES.get(normalize("nba", code)) == nickname]
    if len(candidates) != 1:
        raise ReportError(f"team {team_name!r} is not one of {matchup}")
    return normalize("nba", candidates[0])


# LP code -> the last word of the team's name, as the report prints it.
_NICKNAMES = {
    "ATL": "hawks", "BKN": "nets", "BOS": "celtics", "CHA": "hornets", "CHI": "bulls",
    "CLE": "cavaliers", "DAL": "mavericks", "DEN": "nuggets", "DET": "pistons", "GS": "warriors",
    "HOU": "rockets", "IND": "pacers", "LAC": "clippers", "LAL": "lakers", "MEM": "grizzlies",
    "MIA": "heat", "MIL": "bucks", "MIN": "timberwolves", "NO": "pelicans", "NY": "knicks",
    "OKC": "thunder", "ORL": "magic", "PHI": "76ers", "PHX": "suns", "POR": "blazers",
    "SA": "spurs", "SAC": "kings", "TOR": "raptors", "UTAH": "jazz", "WSH": "wizards",
}


def display_name(report_name: str) -> str:
    """'Porter Jr., Michael' -> 'Michael Porter Jr.'"""
    last, sep, first = report_name.partition(", ")
    return f"{first} {last}".strip() if sep else report_name


def resolve(connection, entries_by_team: dict[str, list[dict]]) -> dict:
    snap = connection.execute(
        "SELECT id FROM roster_snapshots WHERE league='nba' AND status='published' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if snap is None:
        raise ReportError("no published NBA roster to resolve players against")
    roster: dict[tuple[str, str], list[int]] = {}
    by_last: dict[tuple[str, str], list[tuple[str, int]]] = {}
    for pid, team, name in connection.execute(
            """SELECT m.player_id, m.team, COALESCE(p.name, m.display_name)
                 FROM roster_memberships m LEFT JOIN players p ON p.id = m.player_id
                WHERE m.snapshot_id = ?""", (snap[0],)):
        key = _identity_name_key(name)
        roster.setdefault((team, key), []).append(pid)
        first, _, last = key.partition(" ")
        by_last.setdefault((team, last), []).append((first, pid))
    counts = {"resolved": 0, "resolved_short_first_name": 0, "unresolved": 0}
    unresolved = []
    for team, rows in entries_by_team.items():
        for row in rows:
            key = _identity_name_key(display_name(row["player_name"]))
            ids = roster.get((team, key), [])
            if not ids:
                # Family-name-first names: the report's 'Yang, Hansen' is the roster's 'Yang Hansen'.
                last, sep, first = row["player_name"].partition(", ")
                ids = roster.get((team, _identity_name_key(f"{last} {first}")), []) if sep else []
            row["player_id"] = ids[0] if len(ids) == 1 else None
            if row["player_id"] is None and not ids:
                # 'Christopher Cenac' on the report is 'Chris Cenac' on the roster: same team,
                # same last name, one first name starts the other, and only one such player.
                first, _, last = key.partition(" ")
                fits = [pid for f, pid in by_last.get((team, last), [])
                        if first and f and (f.startswith(first) or first.startswith(f))]
                if len(fits) == 1:
                    row["player_id"] = fits[0]
                    counts["resolved_short_first_name"] += 1
                    continue
            if row["player_id"] is None:
                counts["unresolved"] += 1
                unresolved.append(f"{team} {row['player_name']}")
            else:
                counts["resolved"] += 1
    return {**counts, "unresolved_names": unresolved}


def store(connection, url: str, sha: str, report: dict) -> None:
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    with connection:
        connection.execute(
            "INSERT INTO nba_injury_reports VALUES (?,?,?,?,?,?)",
            (url, report["published_at"].isoformat(), now, sha, len(report["entries"]), len(report["teams"])))
        connection.executemany(
            "INSERT INTO nba_injury_report_teams VALUES (?,?,?,?,?)",
            [(url, t["game_date"], t["matchup"], t["team"], t["submitted"]) for t in report["teams"]])
        connection.executemany(
            "INSERT INTO nba_injury_report_entries VALUES (?,?,?,?,?,?,?,?)",
            [(url, e["game_date"], e["matchup"], e["team"], e["player_name"], e["player_id"],
              e["status"], e["reason"]) for e in report["entries"]])


def day_report_url(day: dt.date) -> str:
    """The last report of an ET day. Reports run every 15 minutes, so 11:45 PM is the day's last."""
    return f"{REPORT_HOST}Injury-Report_{day.isoformat()}_11_45PM.pdf"


def run(db_path: str, apply: bool, pdf_path: str | None = None, url: str | None = None) -> dict:
    connection = sqlite3.connect(db_path, timeout=30)
    if apply:
        connection.executescript(SCHEMA)
    if pdf_path:
        body = open(pdf_path, "rb").read()
        url = url or "file://" + os.path.abspath(pdf_path)
    else:
        url = url or latest_report_url(_get(INDEX_URL).decode("utf-8", "replace"))
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='nba_injury_reports'").fetchone()
        if exists and connection.execute("SELECT 1 FROM nba_injury_reports WHERE report_url=?", (url,)).fetchone():
            return {"status": "unchanged", "report_url": url}
        body = _get(url)
    report = parse_report(body)
    by_team: dict[str, list[dict]] = {}
    for t in report["teams"]:
        t["team"] = team_code(t["team_name"], t["matchup"])
    for e in report["entries"]:
        e["team"] = team_code(e["team_name"], e["matchup"])
        by_team.setdefault(e["team"], []).append(e)
    resolution = resolve(connection, by_team)
    summary = {
        "status": "published" if apply else "ready",
        "report_url": url,
        "published_at": report["published_at"].isoformat(),
        "teams": len(report["teams"]),
        "teams_not_submitted": sum(1 for t in report["teams"] if not t["submitted"]),
        "entries": len(report["entries"]),
        "by_status": {s: sum(1 for e in report["entries"] if e["status"] == s) for s in STATUSES},
        **resolution,
    }
    if apply:
        store(connection, url, hashlib.sha256(body).hexdigest(), report)
    connection.close()
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--db", default=DB)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--pdf", help="parse a saved report instead of fetching")
    parser.add_argument("--days-back", type=int, default=0,
                        help="also load the last report of each of the N previous ET days, so teams "
                             "not playing today or tomorrow still have their newest status")
    args = parser.parse_args()
    if args.days_back:
        today = dt.datetime.now(ET).date()
        for n in range(args.days_back, 0, -1):
            print(json.dumps(run(args.db, args.apply, url=day_report_url(today - dt.timedelta(days=n)))))
    summary = run(args.db, args.apply, args.pdf)
    print(json.dumps(summary, indent=2))
    if not args.apply and summary["status"] == "ready":
        print("DRY RUN -- nothing written. Re-run with --apply.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
