"""The top of a finished NFL game page, read from the stored final only.

No publisher traffic and no generated text. The headline is the scoring play that put the
winner ahead for good. The photo comes from the athlete image library (editorial_images.py).
"""
import card_image_capture as audit
import logging
import re
import sqlite3

import editorial_images
from espn_clips import espn_clips

LOG = logging.getLogger(__name__)
PLAY = re.compile(r"^(?P<who>.+?) (?P<yards>\d+) Yd (?P<how>pass from (?P<passer>[^(]+)|rush|run|field goal)", re.I)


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


def _participants(summary, play, team):
    """{display name: ESPN athlete id} for the deciding play. The play's own participant ids come
    first; the box score of the scoring side is used only when the play lists none, and any name
    that appears twice there is dropped rather than guessed."""
    from espn_client.nfl import football_summary_plays
    found = {}
    for p in football_summary_plays(summary):
        same = (play.get("id") is not None and str(p.get("id")) == str(play.get("id"))) or (
            p.get("text") == play.get("text") and (p.get("period") or {}).get("number") == play["period"]["number"])
        if not same:
            continue
        for part in p.get("participants") or []:
            athlete = part.get("athlete") or {}
            if athlete.get("id") and athlete.get("displayName"):
                found.setdefault(athlete["displayName"], str(athlete["id"]))
        if found:
            return found
    counts, ids = {}, {}
    for side in summary.get("boxscore", {}).get("players", []):
        if str(side["team"]["id"]) != str(team["id"]):
            continue
        seen = set()
        for group in side.get("statistics") or []:
            for a in group.get("athletes") or []:
                name, aid = a["athlete"]["displayName"], str(a["athlete"]["id"])
                if (name, aid) in seen:
                    continue
                seen.add((name, aid))
                counts[name] = counts.get(name, 0) + 1
                ids[name] = aid
    return {n: i for n, i in ids.items() if counts[n] == 1}


def hero_story(con, summary):
    """The subject the game page photo must show, resolved against the page's own headline: the
    scorer it names, by this play's ESPN participant id, checked against the final's box score.
    A team-only headline may show the verified deciding participant, with a caption saying so.
    Shared with the free worker. Returns (story, caption, headline) or None for a tie."""
    import recap_photos as rp
    sides = summary["header"]["competitions"][0]["competitors"]
    won = [s for s in sides if s.get("winner")]
    if len(sides) != 2 or len(won) != 1:
        return None
    winner = won[0]
    loser = next(s for s in sides if s is not winner)
    play = deciding_play(summary, winner, loser)
    title, names = _headline(play, winner, loser)
    team, opp = winner["team"], loser["team"]
    who = names[0] if names else None
    espn = _participants(summary, play, team).get(who) if play and who else None
    subject = rp.lp_id_for(con, espn) if espn else None
    if subject and not rp.affiliated(summary, espn, team["abbreviation"], team.get("id")):
        subject = None
    named = bool(who) and title.startswith(who)
    caption = None
    if subject and not named:
        kind = "field goal" if "field goal" in play["text"].lower() else "touchdown"
        quarter = "overtime" if play["period"]["number"] > 4 else f"Q{play['period']['number']}"
        caption = f"{who}: the {kind} that put the {team['name']} ahead for good, {quarter}"
    competition = summary["header"]["competitions"][0]
    story = {"league": "nfl", "game_id": str(summary["header"].get("id")),
             "event_date": rp.event_date(competition.get("date")), "team": team["abbreviation"],
             "opponent": opp["abbreviation"], "subject_id": subject, "name": who if subject else None,
             "role": "scorer" if named else "deciding participant", "headline": title}
    return story, caption, title


def _hero(con, summary):
    """The new selection (LP_RECAP_PHOTOS=on), from stored candidates only."""
    import recap_photos as rp
    story, caption, _ = hero_story(con, summary)
    pool = rp.load_candidates(con, "nfl", [k for k in (rp.player_key(story["subject_id"]) if story["subject_id"] else None,
                                                       rp.team_key(story["team"])) if k])
    media = rp.media_folder()
    picks = rp.choose_for(story, ("hero", "mobile"), pool, media) if media is not None else {}
    hero = (picks.get("hero") or {}).get("image")
    mobile = (picks.get("mobile") or {}).get("image")
    for image in (hero, mobile):
        if image and caption and image.get("tier") in (1, 2, 3, 4):
            image["participant_caption"] = caption
    competition = summary["header"]["competitions"][0]
    colors, game = {}, {"state": "post"}
    for side in competition.get("competitors") or []:
        c = side["team"].get("color") or ""
        if re.fullmatch(r"[0-9a-fA-F]{6}", c):
            colors[side["team"]["abbreviation"]] = "#" + c
        game[side["homeAway"]] = {"abbrev": side["team"]["abbreviation"], "name": side["team"]["name"], "score": side["score"]}
    return hero, mobile, rp.score_graphic("nfl", game, None, colors)


@audit.capture("recap")
def recap(con, summary):
    sides = summary["header"]["competitions"][0]["competitors"]
    won = [s for s in sides if s.get("winner")]
    if len(sides) != 2 or len(won) != 1:
        return None
    winner = won[0]
    loser = next(s for s in sides if s is not winner)
    play = deciding_play(summary, winner, loser)
    title, names = _headline(play, winner, loser)
    import recap_photos
    mobile = fallback = None
    try:
        if recap_photos.serving():
            image, mobile, fallback = _hero(con, summary)
        else:
            image = _image(con, summary, names, winner["team"], loser["team"])
    except (editorial_images.LibraryUnavailable, sqlite3.Error):
        for slot in ("hero", "mobile"):
            audit.note(league="nfl", game_id=summary["header"].get("id"), slot=slot, error="Image library unavailable")
        LOG.error("Recap photo skipped: image library unavailable", exc_info=True)
        image = None
    color = winner["team"].get("color") or ""
    out = {"headline": title, "image": image,
           "winner": {"team": winner["team"]["abbreviation"],
                      "color": "#" + color if re.fullmatch(r"[0-9a-fA-F]{6}", color) else None},
           "play": play and {"text": play["text"], "period": play["period"]["number"],
                             "clock": play["clock"]["displayValue"]}}
    if recap_photos.serving():
        out.update(image_mobile=mobile, fallback=fallback)
    return out
