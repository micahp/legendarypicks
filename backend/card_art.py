"""Pack card portraits, made by the athlete image pipeline that already exists
(editorial_pipeline.py): same image model, same OpenRouter client, same per-run and daily budget
guards and the same cost ledger (image_attempts). One portrait per player, team and season,
made ahead of games from a verified free reference photo, checked, and cached in the shared
athlete library as kind "card_art".

Contract: docs/specifications/ATHLETE-PHOTO-LIBRARY.md ("Pack card art"). Micah, 2026-12-28:
"every card given in a pack shows a high quality image that we actually paid for" and "we already
have a pipeline for it". Called-it cards keep free photos.

What it uses from the existing pipeline:
  model      editorial_pipeline.IMAGE_MODEL  (LP_EDITORIAL_IMAGE_MODEL, google/gemini-2.5-flash-image)
  checker    editorial_pipeline.VALIDATOR_MODEL (LP_EDITORIAL_VALIDATOR_MODEL, openai/gpt-4.1-mini)
  client     editorial_pipeline.Transport (OPENROUTER_API_KEY, never stored)
  budget     editorial_pipeline.Budget: LP_EDITORIAL_RUN_BUDGET_USD per run, LP_EDITORIAL_DAILY_BUDGET_USD
             per day, counted across homepage images and card art together, from image_attempts
  ledger     image_attempts, stages card_art_generate / card_art_validate (job_id NULL, player in detail)
  tries      LP_EDITORIAL_MAX_GENERATIONS per portrait

Its own switch, off by default: LP_CARD_ART=off|shadow|on. off: nothing runs and no card shows art.
shadow: portraits are made and stored, cards do not show them. on: pack cards show them.

Pack-only rules: a vertical 2:3 portrait; no logos, crests, wordmarks, league marks or team names
and no text but the jersey number (art never carries a logo); no other people; "AI artwork" on the
card and a credit for the reference photo. The reference must be a free library photo whose
identity was verified (structured "depicts", or his personal category plus a caption naming him
alone) under the same license rule the pipeline uses for references (public domain, CC0, CC BY or
CC BY-SA). The checker compares likeness with that reference.

Pages and cards only read: a pack card asks the library for kind "card_art"; a miss queues the
player here (priority 1) and the card shows the free photo meanwhile.

  python backend/card_art.py status
  python backend/card_art.py warm --days 2 --leagues nhl
  python backend/card_art.py work --max-jobs 10
  python backend/card_art.py report --league nhl --player-id 123
"""
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import editorial_images as lib

log = logging.getLogger("card_art")
POLICY = "card-art-v1"
LIKENESS_MIN = 0.8
CONFIDENCE_MIN = 0.7
RETRY_HOURS = 24
# Licenses a reference may carry: the pipeline's own reference rule (editorial_pipeline.eligibility).
REFERENCE_LICENSES = ("pd", "cc0", "by", "by-sa")
REFERENCE_IDENTITY = ("depicts", "category+caption")

SCHEMA = """
CREATE TABLE IF NOT EXISTS card_art_jobs(
  league TEXT NOT NULL, player_id TEXT NOT NULL, team TEXT NOT NULL, season TEXT NOT NULL,
  player TEXT, jersey TEXT, color TEXT, alt_color TEXT, priority INTEGER NOT NULL DEFAULT 5, reason TEXT,
  status TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0, next_attempt_at TEXT,
  cost_usd REAL NOT NULL DEFAULT 0, asset_id TEXT, last_error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  PRIMARY KEY(league, player_id, team, season));
"""


def init(con) -> None:
    con.executescript(SCHEMA)
    lib.init(con)
    con.commit()


def _now(now=None) -> dt.datetime:
    return now or dt.datetime.now(dt.timezone.utc)


def mode() -> str:
    m = (os.environ.get("LP_CARD_ART") or "off").strip().lower()
    return m if m in ("off", "shadow", "on") else "off"


def serving() -> bool:
    return mode() == "on"


def blocked_reason() -> Optional[str]:
    """Why no paid call may be made right now, or None."""
    import editorial_pipeline as ep
    if mode() == "off":
        return "LP_CARD_ART is off"
    if not os.environ.get("OPENROUTER_API_KEY"):
        return "OPENROUTER_API_KEY is not set"
    if ep.DAILY_BUDGET <= 0 or ep.RUN_BUDGET <= 0:
        return "the pipeline's run or daily budget is zero"
    return None


def spent_today(con, now=None) -> Dict[str, float]:
    day = _now(now).date().isoformat()
    row = con.execute("""SELECT COALESCE(SUM(cost_usd),0), COALESCE(SUM(CASE WHEN stage LIKE 'card_art%' THEN cost_usd END),0)
                         FROM image_attempts WHERE at >= ?""", (day,)).fetchone()
    return {"pipeline_usd": round(float(row[0]), 4), "card_art_usd": round(float(row[1]), 4)}


def _spend(con, job, stage, model, cost, generated, ok, detail=None) -> None:
    import editorial_pipeline as ep
    ep._attempt(con, None, stage, candidate=f"{job['league']}:{job['player_id']}", treatment="card portrait",
                model=model, cost=cost, generated=generated, ok=ok,
                detail={"league": job["league"], "player_id": str(job["player_id"]), "team": job["team"],
                        "season": job["season"], **(detail or {})})


# ------------------------------------------------------------------------------- queue

def season_for(league: str, now=None) -> str:
    import recap_photos as rp
    return str(rp.season_of(league, _now(now).date().isoformat()) or _now(now).year)


def enqueue(con, job: Dict[str, Any], now=None) -> None:
    """Queue one portrait. Cheap, never calls a model; queueing is allowed while spending is off,
    so the queue shows what approval would cost."""
    init(con)
    t = _now(now).isoformat()
    con.execute(
        """INSERT INTO card_art_jobs(league, player_id, team, season, player, jersey, color, alt_color, priority, reason,
                                     status, created_at, updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?, 'queued', ?, ?)
           ON CONFLICT(league, player_id, team, season) DO UPDATE SET
             priority = MIN(priority, excluded.priority), player = COALESCE(card_art_jobs.player, excluded.player),
             jersey = COALESCE(excluded.jersey, card_art_jobs.jersey), color = COALESCE(excluded.color, card_art_jobs.color),
             alt_color = COALESCE(excluded.alt_color, card_art_jobs.alt_color),
             reason = COALESCE(card_art_jobs.reason, excluded.reason), updated_at = excluded.updated_at""",
        (job["league"], str(job["player_id"]), job["team"], str(job.get("season") or season_for(job["league"], now)),
         job.get("player"), job.get("jersey"), job.get("color"), job.get("alt_color"), int(job.get("priority") or 5),
         job.get("reason"), t, t))
    con.commit()


def try_enqueue(con, job: Dict[str, Any]) -> None:
    try:
        enqueue(con, job)
    except sqlite3.Error as exc:
        log.error("could not queue a card art job: %s", exc)


# --------------------------------------------------------------------------- reference

def reference(con, league: str, player_id: str, media: Path) -> Optional[Dict[str, Any]]:
    """The best free library photo that may be used as a generation reference, or None."""
    rows = lib._rows(con, """SELECT * FROM athlete_images WHERE league=? AND player_id=? AND status='usable'
                             AND kind IN ('photo','crop') AND id LIKE 'free-%'""", (league, str(player_id)))
    ok = []
    for r in rows:
        v = lib._validation(r)
        if v.get("license_kind") not in REFERENCE_LICENSES or v.get("share_alike"):
            continue
        if v.get("identity") not in REFERENCE_IDENTITY:
            continue
        if not (r.get("file") and lib.safe_file(r["file"]) and (media / r["file"]).is_file()):
            continue
        ok.append((v.get("tier") or 9, r))
    if not ok:
        return None
    ok.sort(key=lambda x: (x[0], x[1]["id"]))
    return ok[0][1]


_TS_COLORS: Dict[str, Dict[str, str]] = {}


def team_color(league: str, team: str) -> Optional[str]:
    """The team's primary color from the website's own table (lib/teamColors.ts)."""
    if not _TS_COLORS:
        path = Path(__file__).resolve().parent.parent / "lib" / "teamColors.ts"
        try:
            text = path.read_text()
        except OSError:
            return None
        for block in re.finditer(r"const (\w+): Record<string, string> = \{(.*?)\}", text, re.S):
            _TS_COLORS[block.group(1).lower()] = dict(re.findall(r"(\w+): '(#[0-9A-Fa-f]{6})'", block.group(2)))
    return (_TS_COLORS.get(league) or {}).get(team)


PROMPT = (
    "Create premium trading card artwork of the athlete shown in the reference photo: a vertical 2:3 hero "
    "portrait, chest up to waist up, dynamic three-quarter angle, dramatic {sport} arena lighting with a soft rim "
    "light, crisp focus on the face, shallow depth of field, painterly-realistic finish like a high-end modern "
    "sports card. Keep his likeness exactly: face, hairline, skin tone, build. He wears a plain {sport} jersey in "
    "{colors}{number}. STRICT RULES: no logos, crests, wordmarks, league marks, sponsor patches or team names "
    "anywhere; no text, letters or numbers other than the jersey number; no other people; correct anatomy (five "
    "fingers per hand); {equipment}. Leave the lower fifth of the frame calm and darker for the card's name bar.")
SPORT = {"nhl": ("hockey", "a stick held naturally, a helmet only if the reference shows one"),
         "nba": ("basketball", "at most one basketball"), "nfl": ("football", "no helmet logo; at most one football"),
         "ncaaf": ("football", "no helmet logo; at most one football"), "mlb": ("baseball", "a cap with no logo")}

VALIDATE = (
    "You check AI trading card artwork. The first image is the artwork; the second is a real reference photo of "
    "{name}. Return ONLY JSON: likeness (0-1, same person as the reference), logos_or_wordmarks (bool: any logo, "
    "crest, wordmark, league mark, sponsor patch or team name visible), other_text (bool: any text other than a "
    "jersey number), number_seen (string or null), other_people (bool), anatomy_ok (bool), artifacts_ok (bool: "
    "no garbled shapes, extra limbs or melted equipment), confidence (0-1), reasons (list of short strings).")


def prompt_for(job: Dict[str, Any]) -> str:
    sport, equipment = SPORT.get(job["league"], ("game", "no extra equipment"))
    colors = " and ".join(c for c in (job.get("color"), job.get("alt_color")) if c) or "the team's two main colors"
    number = f" with the number {job['jersey']} on the chest" if job.get("jersey") else ""
    return PROMPT.format(sport=sport, colors=colors, number=number, equipment=equipment)


# ------------------------------------------------------------------------------ making

def make(con, job: Dict[str, Any], t, budget, media: Path) -> Dict[str, Any]:
    """One portrait for one job, through the existing pipeline's model, client and budget. Raises
    editorial_pipeline.BudgetExhausted when a cap is reached (the job stays queued)."""
    import editorial_pipeline as ep
    ref = reference(con, job["league"], job["player_id"], media)
    if not ref:
        return {"status": "waiting", "reason": "no free reference photo that passes the rights and identity checks yet"}
    ref_bytes = (media / ref["file"]).read_bytes()
    prompt = prompt_for(job)
    start, last = budget.spent, None
    for attempt in range(ep.MAX_GENERATIONS):
        try:
            data, cost = ep.make_image(t, budget, prompt, [ep.data_url(ref_bytes, 1600)], aspect_ratio="2:3")
        except ep.BudgetExhausted:
            raise
        except Exception as exc:
            last = f"generation failed: {type(exc).__name__}: {exc}"
            _spend(con, job, "card_art_generate", ep.IMAGE_MODEL, 0.0, 1, False, {"error": last, "try": attempt + 1})
            continue
        _spend(con, job, "card_art_generate", ep.IMAGE_MODEL, cost, 1, True, {"try": attempt + 1, "reference": ref["id"]})
        verdict, vcost = ep.ask_json(t, budget, ep.VALIDATOR_MODEL, "validate",
                                     VALIDATE.format(name=job.get("player") or "the athlete"),
                                     [ep.data_url(data), ep.data_url(ref_bytes)])
        checks = {"likeness": float(verdict.get("likeness") or 0) >= LIKENESS_MIN,
                  "no_logos": verdict.get("logos_or_wordmarks") is False,
                  "no_text": verdict.get("other_text") is False,
                  "alone": verdict.get("other_people") is False,
                  "anatomy": verdict.get("anatomy_ok") is True, "artifacts": verdict.get("artifacts_ok") is True,
                  "number": (not job.get("jersey")) or str(verdict.get("number_seen") or "") in ("", str(job["jersey"])),
                  "confidence": float(verdict.get("confidence") or 0) >= CONFIDENCE_MIN}
        ok = all(checks.values())
        _spend(con, job, "card_art_validate", ep.VALIDATOR_MODEL, vcost, 0, ok, {"verdict": verdict, "checks": checks})
        asset = store(con, job, data, ref, prompt, ep.IMAGE_MODEL, cost + vcost, verdict, checks, ok, media)
        if ok:
            return {"status": "done", "asset_id": asset, "cost": budget.spent - start}
        last = "; ".join([k for k, v in checks.items() if not v] + list(verdict.get("reasons") or []))[:300]
        prompt = prompt_for(job) + " Fix these problems from the last attempt: " + last
    return {"status": "fallback", "reason": last or "no passing portrait", "cost": budget.spent - start}


def store(con, job, data: bytes, ref, prompt, model, cost, verdict, checks, ok, media: Path) -> str:
    Image = __import__("PIL.Image", fromlist=["Image"])
    im = Image.open(io.BytesIO(data)).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    raw = buf.getvalue()
    sha = hashlib.sha256(raw).hexdigest()
    folder = media if ok else media / "rejected"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"card-{job['league']}-{job['player_id']}-{sha[:12]}.jpg"
    tmp = folder / f".{name}.tmp"
    tmp.write_bytes(raw)
    os.replace(tmp, folder / name)
    asset_id = f"card-{job['league']}-{job['player_id']}-{job['team'].lower()}-{job['season']}-{sha[:8]}"
    face = [0.5, 0.3]
    focal = {s: lib.focal_for(boxes[-1], im.size, face) for s, boxes in lib.SLOT_BOXES.items()}
    validation = {"policy": POLICY, "checks": checks, "verdict": verdict, "reference": ref["id"],
                  "reference_source": ref.get("source_url"), "slots": {"mobile": ok, "hero": False, "story": False}}
    con.execute(
        """INSERT INTO athlete_images(id, league, player_id, player, team, season, opponent, status, kind,
               treatment_level, file, sha256, width, height, parent_id, source_url, source_title, author, license_name,
               license_url, attribution, focal_json, aspects_json, prompt, model, cost_usd, validation_json, rejection,
               test_only, created_at)
           VALUES (?,?,?,?,?,?, '*', ?, 'card_art', 5, ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 0, ?)""",
        (asset_id, job["league"], str(job["player_id"]), job.get("player"), job["team"], job["season"],
         "usable" if ok else "rejected", name if ok else None, sha, im.size[0], im.size[1], ref["id"],
         ref.get("source_url"), ref.get("source_title"), ref.get("author"), ref.get("license_name"), ref.get("license_url"),
         "AI artwork" + (f"; reference photo: {ref['attribution']}" if ref.get("attribution") else ""),
         json.dumps(focal), json.dumps(["card"]), prompt, model, round(cost, 5), json.dumps(validation, default=str),
         None if ok else "; ".join(k for k, v in checks.items() if not v)[:500], _now().isoformat()))
    con.commit()
    return asset_id


def work(con, max_jobs: int = 10, t=None, media: Optional[Path] = None, now=None, budget=None) -> Dict[str, Any]:
    """Make portraits for due jobs. Makes no call unless LP_CARD_ART is shadow or on and the key
    is set; spending then stops at the pipeline's own run and daily budgets."""
    init(con)
    why = blocked_reason()
    if why:
        return {"made": 0, "spent_usd": 0.0, "paid_calls": 0, "skipped": why, "queue": queue_size(con)}
    import editorial_pipeline as ep
    media = Path(lib.MEDIA if media is None else media)
    media.mkdir(parents=True, exist_ok=True)
    t = t or ep.Transport()
    budget = budget or ep.Budget(con, now=now)
    lock = open(media / ".card-art.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return {"made": 0, "skipped": "another card art worker is running"}
    results = []
    try:
        rows = lib._rows(con, """SELECT * FROM card_art_jobs WHERE status IN ('queued','waiting')
                                 OR (status='fallback' AND (next_attempt_at IS NULL OR next_attempt_at <= ?))
                                 ORDER BY priority, created_at LIMIT ?""", (_now(now).isoformat(), max_jobs))
        for job in rows:
            key = (job["league"], job["player_id"], job["team"], job["season"])
            if lib.lookup(con, {"league": job["league"], "player": job["player_id"], "team": job["team"],
                                "opponent": "*", "slot": "mobile"}, kinds=lib.CARD_ART, media=media)["usable"]:
                con.execute("UPDATE card_art_jobs SET status='done', updated_at=? WHERE league=? AND player_id=? AND team=? AND season=?",
                            (_now(now).isoformat(), *key))
                con.commit()
                continue
            try:
                out = make(con, job, t, budget, media)
            except ep.BudgetExhausted as exc:
                results.append({"player_id": job["player_id"], "status": "stopped", "reason": str(exc)})
                break
            except Exception as exc:
                out = {"status": "fallback", "reason": f"{type(exc).__name__}: {exc}", "cost": 0.0}
            retry = (_now(now) + dt.timedelta(hours=RETRY_HOURS)).isoformat() if out["status"] == "fallback" else None
            con.execute("""UPDATE card_art_jobs SET status=?, attempts=attempts+1, cost_usd=cost_usd+?, asset_id=?,
                           last_error=?, next_attempt_at=?, updated_at=? WHERE league=? AND player_id=? AND team=? AND season=?""",
                        (out["status"], out.get("cost", 0.0), out.get("asset_id"), out.get("reason"), retry,
                         _now(now).isoformat(), *key))
            con.commit()
            results.append({"player_id": job["player_id"], **out})
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
    return {"made": sum(1 for r in results if r.get("status") == "done"), "spent_usd": round(budget.spent, 4),
            "model": ep.IMAGE_MODEL, "results": results}


def queue_size(con) -> Dict[str, int]:
    return dict(con.execute("SELECT status, COUNT(*) FROM card_art_jobs GROUP BY status").fetchall())


def warm(con, days: int = 2, leagues=("nhl",), now=None) -> Dict[str, Any]:
    """Queue portraits for rostered players on today's and upcoming games who already have a free
    reference, so art exists before a pack is opened. Players who already appeared on a card come
    first. Queueing spends nothing; work() spends only when enabled."""
    import athlete_photo_worker as apw
    init(con)
    now = _now(now)
    media = Path(lib.MEDIA)
    carded = set()
    try:
        carded = {(r[0], str(r[1])) for r in con.execute("SELECT DISTINCT league, athlete_id FROM collectible_cards")}
    except sqlite3.Error:
        pass
    out = {"queued": 0, "no_reference": 0, "errors": {}}
    central = now - dt.timedelta(hours=6)
    for league in leagues:
        for d in range(days):
            day = (central + dt.timedelta(days=d)).date().isoformat()
            try:
                games = apw.games_on(league, day)
            except Exception as exc:
                out["errors"][f"{league} {day}"] = f"{type(exc).__name__}: {exc}"
                continue
            for g in games:
                for team in apw.game_teams(g):
                    for p in apw.roster(con, league, team):
                        if not reference(con, league, str(p["id"]), media):
                            out["no_reference"] += 1
                            continue
                        espn = con.execute("SELECT espn_id FROM players WHERE id=?", (p["id"],)).fetchone()
                        prio = 2 if (league, str((espn or [None])[0])) in carded else 3 + d
                        enqueue(con, {"league": league, "player_id": p["id"], "team": team, "player": p.get("name"),
                                      "color": team_color(league, team), "priority": prio, "reason": f"roster for {day}"}, now)
                        out["queued"] += 1
    return out


def main(argv: List[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    w = sub.add_parser("warm")
    w.add_argument("--days", type=int, default=2)
    w.add_argument("--leagues", default="nhl")
    k = sub.add_parser("work")
    k.add_argument("--max-jobs", type=int, default=10)
    r = sub.add_parser("report")
    r.add_argument("--league", required=True)
    r.add_argument("--player-id", required=True)
    a = p.parse_args(argv)
    if a.db:
        con = sqlite3.connect(a.db)
    else:
        import _core
        con = _core._db()
    init(con)
    if a.cmd == "status":
        import editorial_pipeline as ep
        out: Any = {"mode": mode(), "blocked": blocked_reason(), "model": ep.IMAGE_MODEL, "checker": ep.VALIDATOR_MODEL,
                    "run_budget_usd": ep.RUN_BUDGET, "daily_budget_usd": ep.DAILY_BUDGET,
                    "spent_today": spent_today(con), "queue": queue_size(con)}
    elif a.cmd == "warm":
        out = warm(con, a.days, [x for x in a.leagues.split(",") if x])
    elif a.cmd == "work":
        out = work(con, a.max_jobs)
    else:
        out = {"jobs": lib._rows(con, "SELECT * FROM card_art_jobs WHERE league=? AND player_id=?", (a.league, a.player_id)),
               "spend": lib._rows(con, """SELECT at, stage, model, cost_usd, ok FROM image_attempts
                                          WHERE stage LIKE 'card_art%' AND candidate=?""", (f"{a.league}:{a.player_id}",)),
               "art": lib._rows(con, """SELECT id, status, file, cost_usd, rejection FROM athlete_images
                                        WHERE league=? AND player_id=? AND kind='card_art'""", (a.league, a.player_id))}
    print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
