"""Deliver the last published Home edition independently of the ingestion database."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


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


def read(db_path: str, day: str, *, include_research: bool = False):
    try:
        with _path(db_path).open("rb") as snapshot:
            body = snapshot.readline().rstrip(b"\n")
            edition = json.loads(body)
            if edition.get("contract") != "home-edition-v1" or edition.get("day") != day:
                return None
            policy_path = _exclusion_path(db_path)
            policy = json.loads(policy_path.read_bytes()) if policy_path.is_file() else None
            section = json.loads(snapshot.readline()) if include_research or policy is not None else None
            if policy is not None:
                if not isinstance(section, dict):
                    return None
                # A newer audit can revoke eligibility before the next edition finishes.
                # A failed audit never replaces this manifest or the last verified edition.
                if any(set(policy[league]) - set(families) for league, families in section["exclusions"].items()):
                    return None
            research = (json.loads(snapshot.readline()) if isinstance(section, dict) else section) if include_research else None
            return body, edition, research
    except (OSError, ValueError, AttributeError, KeyError, TypeError):
        return None
