"""Exact NFL clip to ESPN play joins at collection time, never on a Home request."""
import datetime as dt


import re

# ESPN folds the try after a touchdown into the touchdown's own row: "D.Ward for 53 yards,
# TOUCHDOWN. A.Szmyt extra point is GOOD" moves CLE 13-20 to 20-20 in one row (CLE at BAL,
# 2026-12-27, event 401873149). The play itself made it 19-20. The conversion is read from the
# row's text and kept apart; a row whose score change the text cannot explain gets no score.
_XP_GOOD = re.compile(r"extra point is good", re.I)
_XP_MISSED = re.compile(r"extra point is (no good|blocked|aborted)", re.I)
_TWO = re.compile(r"two-point conversion attempt", re.I)
_TWO_GOOD = re.compile(r"attempt succeeds", re.I)
_TWO_FAILED = re.compile(r"attempt fails|no good", re.I)


def conversion(text):
    """Points from a try written into a touchdown row: 1, 2 or 0 (tried and missed), or None
    when the row names no try (it is its own row) or reads both ways."""
    text = str(text or "")
    if _TWO.search(text):
        good, bad = bool(_TWO_GOOD.search(text)), bool(_TWO_FAILED.search(text))
        return None if good == bad else (2 if good else 0)
    good, bad = bool(_XP_GOOD.search(text)), bool(_XP_MISSED.search(text))
    if good and bad:
        return None
    return 1 if good else 0 if bad else None


def _score_of_play(play, before, after):
    """(score after the play alone, conversion or None, touchdown) or None when ambiguous."""
    changes = {k: after[k] - before[k] for k in after}
    scorers = [k for k, n in changes.items() if n]
    if any(n < 0 for n in changes.values()) or len(scorers) > 1:
        return None
    gained = changes[scorers[0]] if scorers else 0
    kind = str((play.get("type") or {}).get("text") or "").lower()
    text = str(play.get("text") or "")
    touchdown = "touchdown" in kind or "TOUCHDOWN" in text
    if not touchdown:
        # A field goal, safety, try or conversion of its own; six or more without a touchdown
        # cannot be explained by one play.
        return (dict(after), None, False) if gained in (0, 1, 2, 3) else None
    tried = conversion(text)
    if tried is None:
        return (dict(after), None, True) if gained == 6 else None
    if gained != 6 + tried:
        return None
    play_only = dict(after)
    play_only[scorers[0]] -= tried
    return play_only, {"points": tried, "team": scorers[0], "away": after["away"], "home": after["home"]}, True


def attach(plays, clips):
    by_id = {c["playId"] for c in clips if c.get("playId")}
    matched = {}
    previous = None
    for play in plays:
        score = {side: play.get(side + "Score") for side in ("away", "home")}
        if not all(type(n) is int and n >= 0 for n in score.values()):
            previous = None
            continue
        key = str(play.get("id"))
        period = (play.get("period") or {}).get("number")
        if key in by_id and previous is not None and type(period) is int and period > 0:
            read = _score_of_play(play, previous, score)
            if read is None:
                matched[key] = None  # Ambiguous: show the clip without a score.
            else:
                play_only, tried, touchdown = read
                context = dict(play_only, before=previous, period=period,
                               clock=(play.get("clock") or {}).get("displayValue"))
                kind = str((play.get("type") or {}).get("text") or "").lower()
                context["touchdown"] = touchdown
                context["turnover"] = "interception" in kind or "fumble recovery (opponent)" in kind
                if tried is not None:
                    context["conversion"] = tried
                stamp = play.get("wallclock")
                try:
                    if not dt.datetime.fromisoformat(stamp).tzinfo:
                        stamp = None
                except (ValueError, TypeError):
                    stamp = None
                matched[key] = (context, stamp) if key not in matched else None
        previous = score
    for clip in clips:
        found = matched.get(clip.get("playId"))
        if found:
            clip["playScore"], clip["occurredAt"] = found


def attach_nfl(con, event, clips, final):
    """Reuse game-detail reads or settlement's final. A miss cannot issue an HTTP request."""
    if not any(c.get("playId") for c in clips):
        return
    import espn_client
    import time
    from espn_client.nfl import football_summary_plays
    from nfl_highlights import stored_final

    summary = stored_final(con, event) if final else None
    if not summary:
        _, path = espn_client._check("nfl")
        url = espn_client._SITE.format(path=path) + f"/summary?event={event}"
        hit = espn_client._CACHE.get(url)
        # Already observed play scores, not the current game score. Limit correction lag.
        summary = hit[1] if hit and hit[0] > time.time() - 120 else espn_client._FETCHER._read_disk(url, 120)
    if summary and str((summary.get("header") or {}).get("id")) == event:
        attach(football_summary_plays(summary), clips)
