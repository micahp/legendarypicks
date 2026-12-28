"""The top of a finished NFL game page, read from the stored final only.

No publisher traffic and no generated text. The headline is the scoring play that put the
winner ahead for good. The photo comes from the athlete image library (editorial_images.py).
"""
import datetime as dt
import logging
import re
import sqlite3

import editorial_images

LOG = logging.getLogger(__name__)
PLAY = re.compile(r"^(?P<who>.+?) (?P<yards>\d+) Yd (?P<how>pass from (?P<passer>[^(]+)|rush|run|field goal)", re.I)
ESPN_CLIP = re.compile(r"https://www\.espn\.com/video/clip/_/id/([0-9]+)(?:/[a-z0-9-]+)?")


def _when(value):
    when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)


def espn_clips(summary, now=None):
    """Official ESPN clip pages named in the stored summary, newest first.

    Page links only: never the media files or thumbnails, which need their own permission.
    ESPN names no play for these, so playId stays empty rather than guessed from a caption.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    clips = []
    for video in summary.get("videos") or []:
        try:
            page = ESPN_CLIP.fullmatch(video["links"]["web"]["href"])
            limits = video["timeRestrictions"]
            if (not page or page.group(1) != str(video["id"]) or not video["headline"]
                    or not _when(limits["embargoDate"]) <= now < _when(limits["expirationDate"])):
                continue
            clip = dict(id=f"espn-{video['id']}", title=video["headline"], url=page.group(0),
                        playId=None, duration=video.get("duration"), source="ESPN",
                        published=video["originalPublishDate"], expires=limits["expirationDate"])
            clips.append((_when(clip["published"]), clip))
        except (KeyError, TypeError, ValueError, AttributeError):
            LOG.warning("Skipped ESPN clip with missing link or dates: %r", (video or {}).get("id")
                        if isinstance(video, dict) else video)
    return [clip for _, clip in sorted(clips, key=lambda c: c[0], reverse=True)]


def deciding_play(summary, winner, loser):
    """The score after which the winner was never tied or behind. None if the list does not
    add up to the final score."""
    plays = summary.get("scoringPlays") or []
    ours, theirs = winner["homeAway"] + "Score", loser["homeAway"] + "Score"
    if not plays or [plays[-1][ours], plays[-1][theirs]] != [int(winner["score"]), int(loser["score"])]:
        return None
    found, ahead = None, False
    for play in plays:
        leads = play[ours] > play[theirs]
        if leads and not ahead:
            found = play
        ahead = leads
    return found


def _headline(play, winner, loser):
    teams = winner["team"]["name"], loser["team"]["name"]
    score = f"{winner['score']}-{loser['score']}"
    match = PLAY.match(play["text"]) if play else None
    if not match or play["team"]["id"] != winner["team"]["id"]:
        return f"{teams[0]} beat {teams[1]}, {score}", []
    who, how = match["who"], match["how"].lower()
    names = [who] + ([match["passer"].strip()] if match["passer"] else [])
    if play["period"]["number"] < 4:  # an early lead that held did not decide the game
        return f"{teams[0]} beat {teams[1]}, {score}", names
    kind = ("field goal" if how == "field goal" else
            "touchdown catch" if match["passer"] else "touchdown run")
    owner = who + ("’" if who.endswith("s") else "’s")
    title = f"{owner} {match['yards']}-yard {kind} lifts {teams[0]} past {teams[1]}, {score}"
    return title, names


def _image(con, summary, names, team, opponent):
    """First usable hero photo among the players in the deciding play. Players are matched
    by the ESPN id in this game's own box score, never by name across the league. This only
    looks: unlike resolve(), it queues no image job, so opening a recap can never cost money."""
    ids = {a["athlete"]["displayName"]: str(a["athlete"]["id"])
           for side in summary.get("boxscore", {}).get("players", []) if side["team"]["id"] == team["id"]
           for group in side["statistics"] for a in group["athletes"]}
    for name in names:
        rows = con.execute("SELECT id FROM players WHERE league='nfl' AND espn_id=?",
                           (ids.get(name),)).fetchall()
        if len(rows) != 1:
            continue
        image = editorial_images.image_for(editorial_images.lookup(con, dict(
            league="nfl", player=str(rows[0][0]), team=team["abbreviation"],
            opponent=opponent["abbreviation"], slot="hero")), "hero")
        if image:
            return {**image, "alt": name}
    return None


def recap(con, summary):
    sides = summary["header"]["competitions"][0]["competitors"]
    won = [s for s in sides if s.get("winner")]
    if len(sides) != 2 or len(won) != 1:
        return None
    winner = won[0]
    loser = next(s for s in sides if s is not winner)
    play = deciding_play(summary, winner, loser)
    title, names = _headline(play, winner, loser)
    try:
        image = _image(con, summary, names, winner["team"], loser["team"])
    except (editorial_images.LibraryUnavailable, sqlite3.Error):
        LOG.error("Recap photo skipped: image library unavailable", exc_info=True)
        image = None
    color = winner["team"].get("color") or ""
    return {"headline": title, "image": image,
            "winner": {"team": winner["team"]["abbreviation"],
                       "color": "#" + color if re.fullmatch(r"[0-9a-fA-F]{6}", color) else None},
            "play": play and {"text": play["text"], "period": play["period"]["number"],
                              "clock": play["clock"]["displayValue"]}}
