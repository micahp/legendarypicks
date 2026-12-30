"""Deliver the last published Home edition independently of the ingestion database."""
from __future__ import annotations

import json
import fcntl
import os
import tempfile
from collections import Counter
from pathlib import Path

from prop_provider_health import provider_family


def _path(db_path: str) -> Path:
    return Path(db_path).with_suffix(".home-edition.jsonl")


def _encode(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def _replace(path: Path, contents: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(contents)
            temp.flush()
            os.fchmod(temp.fileno(), 0o644)
            os.fsync(temp.fileno())
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def _exclusion_path(db_path: str) -> Path:
    return Path(db_path).with_suffix(".prop-provider-exclusions.json")


def publish_exclusions(db_path: str, exclusions: dict) -> None:
    _replace(_exclusion_path(db_path), _encode({league: sorted(families) for league, families in exclusions.items()}))


def publish(db_path: str, edition: dict, research: list, *, exclusions=None) -> None:
    """Replace the response and search board together, including their eligibility evidence."""
    sections = [_encode(edition)]
    if exclusions is not None:
        leagues = {row["league"] for row in research}
        leads = [edition.get("lead"), *edition.get("discoveries", [])]
        leagues.update(lead["league"] for lead in leads if lead and not lead.get("frozen"))
        leagues.update(story["league"] for story in edition.get("stories", [])
                       if story.get("kind") == "preview" and story.get("lead"))
        sections.append(_encode({"exclusions": {league: sorted(exclusions[league]) for league in sorted(leagues)}}))
    sections.append(_encode(research))
    _replace(_path(db_path), b"\n".join(sections) + b"\n")


def published_day(db_path: str) -> str | None:
    """The Central day of the edition being served, or None when none was ever published."""
    snapshot = read(db_path)
    return snapshot[1]["day"] if snapshot else None


def _withdraw(edition: dict, research: list, withdrawn: dict) -> tuple[dict, list]:
    """Drop every pregame piece quoting a provider the latest audit excluded."""
    def quoted(league, piece):
        return provider_family((piece or {}).get("provider_source")) in withdrawn.get(league, ())

    def keep_lead(lead):
        return bool(lead) and (lead.get("frozen") or not quoted(lead["league"], lead.get("featured")))

    board = [row for row in research if not quoted(row["league"], row)]
    gone = {(row["league"], row["player_id"], row["market"]) for row in research if quoted(row["league"], row)}
    leads = [lead for lead in [edition.get("lead"), *edition.get("discoveries", [])] if keep_lead(lead)]
    free = [card for card in edition.get("free_research", []) if card.get("frozen") or not quoted(card["league"], card)]
    counts = Counter(row["league"] for row in board)
    summary = edition.get("research") or {}
    return {
        **edition, "lead": leads[0] if leads else None, "discoveries": leads[1:], "free_research": free,
        "stories": [story for story in edition.get("stories", [])
                    if not quoted(story["league"], (story.get("lead") or {}).get("featured"))],
        "research": {**summary, "total": len(board), "free": len(free),
                     "leagues": [{**league, "count": counts[league["league"]]}
                                 for league in summary.get("leagues", []) if counts[league["league"]]],
                     "rows": [row for row in summary.get("rows", []) if not quoted(row["league"], row)]},
        "trending": [{**item, "line": None} if (item["league"], item["player_id"], item["market"]) in gone else item
                     for item in edition.get("trending", [])],
    }, board


def read(db_path: str, *, include_research: bool = False):
    """The last published edition, whatever its day: it stays up until the next one replaces it."""
    try:
        with _path(db_path).open("rb") as snapshot:
            body = snapshot.readline().rstrip(b"\n")
            edition = json.loads(body)
            if edition.get("contract") != "home-edition-v1":
                return None
            policy_path = _exclusion_path(db_path)
            policy = json.loads(policy_path.read_bytes()) if policy_path.is_file() else None
            section = json.loads(snapshot.readline()) if include_research or policy is not None else None
            withdrawn = {}
            if policy is not None:
                if not isinstance(section, dict):
                    return None
                # A newer audit can revoke a provider before the next daily edition. Only the
                # pieces quoting it come down; a failed audit never replaces this manifest.
                withdrawn = {league: revoked for league, families in section["exclusions"].items()
                             if (revoked := set(policy[league]) - set(families))}
            research = None
            if include_research or withdrawn:
                research = json.loads(snapshot.readline()) if isinstance(section, dict) else section
            if withdrawn:
                edition, research = _withdraw(edition, research, withdrawn)
                body = _encode(edition)
            return body, edition, research
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None


def refresh_carousel_images(db_path: str, expected: dict, updates: dict) -> bool:
    """Photo-only compare-and-swap using the same lock as the edition publisher.
    Preserve raw hidden slides, exclusions, research and all editorial text."""
    path = _path(db_path)
    with Path(db_path).with_suffix(".home-edition.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        current = read(db_path)
        if not current or current[1] != expected:
            return False
        with path.open("rb") as snapshot:
            raw = json.loads(snapshot.readline())
            rest = snapshot.read()
        changed = False
        expected_cards = {(c["league"], str(c["game_id"])): c for c in
                          [expected.get("lead"), *expected["discoveries"]] if c}
        for card in [raw.get("lead"), *raw["discoveries"]]:
            if not card:
                continue
            key = card["league"], str(card["game_id"])
            if key not in updates or card != expected_cards.get(key):
                continue
            slots = card.setdefault("images", {})
            for slot, image in updates[key].items():
                if slot in ("hero", "mobile") and slots.get(slot) != image:
                    slots[slot] = image
                    changed = True
        if changed:
            _replace(path, _encode(raw) + b"\n" + rest)
        return changed
