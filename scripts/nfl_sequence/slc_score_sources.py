"""Acquire the rolling NFLverse Parquet asset without new runtime dependencies."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen

API = "https://api.github.com/repos/nflverse/nflverse-data/releases/tags/pbp"
COLUMNS = {"game_id", "play_id", "season_type", "posteam_score", "defteam_score",
           "score_differential", "goal_to_go"}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def stamp(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("SCORE_SOURCE_TIMEZONE_REQUIRED")
    return dt.astimezone(timezone.utc)


def _release(tag="pbp"):
    req = Request(API.rsplit("/", 1)[0] + "/" + tag, headers={"Accept": "application/vnd.github+json",
                                "User-Agent": "legendarypicks-score-source"})
    with urlopen(req, timeout=30) as response:
        return json.load(response)


def select_asset(release, season, *, tag="pbp", name=None):
    name = name or f"play_by_play_{season}.parquet"
    matches = [a for a in release["assets"] if a["name"] == name and a.get("state") == "uploaded"]
    if len(matches) != 1:
        raise ValueError("NFLVERSE_PARQUET_ASSET_NOT_UNIQUE: " + name)
    asset = matches[0]
    digest = asset.get("digest", "")
    if not isinstance(digest, str) or len(digest) != 71 or not digest.startswith("sha256:") or any(
            c not in "0123456789abcdef" for c in digest[7:]):
        raise ValueError("NFLVERSE_PUBLISHER_DIGEST_MISSING")
    url = asset["browser_download_url"]
    if url != "https://github.com/nflverse/nflverse-data/releases/download/" + tag + "/" + name:
        raise ValueError("NFLVERSE_ASSET_URL_MISMATCH")
    return {"asset_id": asset["id"], "name": name, "url": url, "sha256": digest[7:],
            "size": int(asset["size"]), "available_at_utc": max(
                stamp(release["published_at"]), stamp(asset["created_at"]),
                stamp(asset["updated_at"])).isoformat()}


def _download(asset, path):
    req = Request(asset["url"], headers={"User-Agent": "legendarypicks-score-source"})
    with urlopen(req, timeout=90) as response, path.open("wb") as output:
        total = 0
        while block := response.read(1 << 20):
            total += len(block)
            if total > asset["size"]:
                raise ValueError("NFLVERSE_DOWNLOAD_SIZE_MISMATCH")
            output.write(block)


def acquire(season, cache, *, cutoff=None):
    """Download once per immutable publisher digest; never use RDS or overwrite a valid input."""
    asset = select_asset(_release(), season)
    if cutoff is not None and stamp(asset["available_at_utc"]) > cutoff:
        raise ValueError("NFLVERSE_ROLLING_ASSET_AFTER_CUTOFF")
    folder = Path(cache).resolve() / asset["sha256"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / asset["name"]
    manifest = folder / "score-source-manifest.json"
    if manifest.is_file():
        data = json.loads(manifest.read_text())
        if (data.get("publisher") != asset or data.get("sha256") != asset["sha256"]
                or not path.is_file() or sha256(path) != asset["sha256"]):
            raise ValueError("NFLVERSE_CACHE_IDENTITY_MISMATCH")
        return manifest
    import pyarrow.parquet as pq
    with tempfile.TemporaryDirectory(prefix=".download-", dir=folder) as temp:
        raw = Path(temp) / asset["name"]
        _download(asset, raw)
        if raw.stat().st_size != asset["size"] or sha256(raw) != asset["sha256"]:
            raise ValueError("NFLVERSE_PUBLISHER_DIGEST_MISMATCH")
        metadata = pq.ParquetFile(raw)
        if not COLUMNS <= set(metadata.schema_arrow.names) or not metadata.metadata.num_rows:
            raise ValueError("NFLVERSE_SCORE_PARQUET_SCHEMA_INVALID")
        data = {"schema": "lp-nflverse-score-source-v1", "path": path.name,
                "sha256": asset["sha256"], "available_at_utc": asset["available_at_utc"],
                "publisher": asset, "acquired_at_utc": datetime.now(timezone.utc).isoformat()}
        tmp_manifest = Path(temp) / manifest.name
        tmp_manifest.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
        os.replace(raw, path)
        os.replace(tmp_manifest, manifest)
    return manifest


def acquire_named(tag, name, cache):
    """Use the same publisher digest checks for weekly snap/roster/player assets."""
    asset = select_asset(_release(tag), None, tag=tag, name=name)
    folder = Path(cache).resolve() / asset["sha256"]
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    if not path.is_file():
        with tempfile.TemporaryDirectory(prefix=".download-", dir=folder) as temp:
            raw = Path(temp) / name
            _download(asset, raw)
            if raw.stat().st_size != asset["size"] or sha256(raw) != asset["sha256"]:
                raise ValueError("NFLVERSE_PUBLISHER_DIGEST_MISMATCH")
            os.replace(raw, path)
    if path.stat().st_size != asset["size"] or sha256(path) != asset["sha256"]:
        raise ValueError("NFLVERSE_CACHE_IDENTITY_MISMATCH")
    return path, asset
