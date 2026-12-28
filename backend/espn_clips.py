"""Validate publisher links and availability windows for ESPN summary videos."""
import datetime as dt
import logging
import re

LOG = logging.getLogger(__name__)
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
