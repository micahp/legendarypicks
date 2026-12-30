"""Exact NFL clip to ESPN play joins at collection time, never on a Home request."""
import datetime as dt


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
            changes = sorted(score[k] - previous[k] for k in score)
            if changes[0] == 0 and changes[1] in (0, 1, 2, 3, 6, 7, 8):
                context = dict(score, before=previous, period=period,
                               clock=(play.get("clock") or {}).get("displayValue"))
                kind = str((play.get("type") or {}).get("text") or "").lower()
                context["touchdown"] = "touchdown" in kind and changes[1] >= 6
                context["turnover"] = "interception" in kind or "fumble recovery (opponent)" in kind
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
