#!/usr/bin/env python3
"""Explicit, versioned SQLite schema migrations.

``--check`` is read-only. ``--apply`` requires an existing absolute database
path, takes a verified SQLite online backup, and applies/adopts migrations in a
single transaction. Migrations are never run implicitly by application startup.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Sequence
from urllib.parse import quote

import collectibles as collectibles_schema
import pack_rewards
import nba_sportsdataverse as nba_sdv_schema
import player_game_logs_view


REGISTRY_TABLE = "app_schema_migrations"

PARTICIPATION_EVENTS_SQL = (
    "CREATE TABLE participation_events ("
    "id INTEGER PRIMARY KEY, device_hash TEXT NOT NULL, event TEXT NOT NULL, "
    "cohort TEXT, surface TEXT, competition_window TEXT, created_at INTEGER NOT NULL)"
)
DISCOVERY_EVENTS_SQL = (
    "CREATE TABLE discovery_events ("
    "id INTEGER PRIMARY KEY, event_id TEXT NOT NULL, owner_hash TEXT NOT NULL, event TEXT NOT NULL, "
    "entity TEXT, sport TEXT, surface TEXT, content TEXT, intro TEXT, reason TEXT, rank INTEGER, "
    "version TEXT, arm TEXT, detail TEXT, occurred_at INTEGER NOT NULL, created_at INTEGER NOT NULL)"
)
DISCOVERY_EVENTS_UNIQUE_SQL = (
    "CREATE UNIQUE INDEX discovery_events_once ON discovery_events(owner_hash, event_id)"
)
REGISTRY_SQL = """
CREATE TABLE IF NOT EXISTS app_schema_migrations (
    migration_id TEXT PRIMARY KEY,
    checksum TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT (datetime('now')),
    status TEXT NOT NULL DEFAULT 'applied',
    note TEXT
)
""".strip()


class MigrationError(RuntimeError):
    """A migration precondition, contract, or verification failed."""


@dataclass(frozen=True)
class ColumnContract:
    name: str
    declared_type: str
    not_null: bool = False
    default: str | None = None
    primary_key: int = 0


@dataclass(frozen=True)
class ColumnAddition:
    contract: ColumnContract
    sql: str


@dataclass(frozen=True)
class SchemaObject:
    object_type: str
    name: str
    sql: str
    previous_sql: str | None = None


@dataclass(frozen=True)
class Migration:
    migration_id: str
    table: str
    additions: tuple[ColumnAddition, ...]
    create_sql: str | None = None
    objects: tuple[SchemaObject, ...] = ()
    required_columns: tuple[ColumnContract, ...] = ()

    @property
    def checksum(self) -> str:
        payload = {
            "migration_id": self.migration_id,
            "table": self.table,
            "additions": [
                {
                    "contract": asdict(addition.contract),
                    "sql": " ".join(addition.sql.split()),
                }
                for addition in self.additions
            ],
        }
        # Keep checksums for the original column-only migrations byte-for-byte
        # stable. New schema features are included only when they are used.
        if self.create_sql is not None:
            payload["create_sql"] = " ".join(self.create_sql.split())
        if self.objects:
            payload["objects"] = [
                {
                    "object_type": item.object_type,
                    "name": item.name,
                    "sql": " ".join(item.sql.split()),
                    **({"previous_sql": " ".join(item.previous_sql.split())}
                       if item.previous_sql is not None else {}),
                }
                for item in self.objects
            ]
        if self.required_columns:
            payload["required_columns"] = [
                asdict(contract) for contract in self.required_columns
            ]
        return hashlib.sha256(
            json.dumps(
                payload, sort_keys=True, separators=(",", ":")
            ).encode("utf-8")
        ).hexdigest()


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        migration_id="20260728_001_player_game_logs_game_type",
        table="player_game_logs",
        additions=(
            ColumnAddition(
                contract=ColumnContract("game_type", "TEXT"),
                sql=(
                    "ALTER TABLE player_game_logs "
                    "ADD COLUMN game_type TEXT"
                ),
            ),
        ),
    ),
    Migration(
        migration_id="20260728_002_team_game_stats_backfill_columns",
        table="team_game_stats",
        additions=tuple(
            ColumnAddition(
                contract=ColumnContract(name, declared_type),
                sql=(
                    f"ALTER TABLE team_game_stats "
                    f"ADD COLUMN {name} {declared_type}"
                ),
            )
            for name, declared_type in (
                ("run_id", "TEXT"),
                ("first_downs", "INTEGER"),
                ("total_offensive_plays", "INTEGER"),
                ("total_yards", "INTEGER"),
                ("net_passing_yards", "INTEGER"),
                ("rushing_yards", "INTEGER"),
                ("defensive_special_teams_tds", "INTEGER"),
            )
        ),
    ),
    Migration(
        migration_id="20260805_002_migration_ledger_status",
        table="app_schema_migrations",
        additions=(
            ColumnAddition(
                contract=ColumnContract(
                    "status",
                    "TEXT",
                    not_null=True,
                    default="'applied'",
                ),
                sql=(
                    "ALTER TABLE app_schema_migrations "
                    "ADD COLUMN status TEXT NOT NULL DEFAULT 'applied'"
                ),
            ),
            ColumnAddition(
                contract=ColumnContract("note", "TEXT"),
                sql=(
                    "ALTER TABLE app_schema_migrations "
                    "ADD COLUMN note TEXT"
                ),
            ),
        ),
    ),
    # The news schema is created by `CREATE TABLE IF NOT EXISTS` at
    # _core.py:216. Prod's tables were created under the older shape, so every
    # column added since has been skipped silently -- the table exists, so the
    # guard fires and nothing reports a gap. `conv_id` is what ties an item to
    # the conversation it belongs to; without it prod's news serves items that
    # can never be grouped.
    Migration(
        migration_id="20260812_001_news_items_conv_id",
        table="news_items",
        additions=(
            ColumnAddition(
                contract=ColumnContract("conv_id", "TEXT"),
                sql="ALTER TABLE news_items ADD COLUMN conv_id TEXT",
            ),
        ),
    ),
    # Soccer draws: `win` cannot express one, so a three-valued result rides
    # alongside it. Nullable and unbackfilled by design -- a blank means the
    # ingest never wrote one, not that the game was a draw.
    Migration(
        migration_id="20260812_002_team_game_results_result",
        table="team_game_results",
        additions=(
            ColumnAddition(
                contract=ColumnContract("result", "TEXT"),
                sql="ALTER TABLE team_game_results ADD COLUMN result TEXT",
            ),
        ),
    ),
    Migration(
        migration_id="20260826_001_predictions_multi_sport_ledger",
        table="predictions",
        additions=tuple(
            ColumnAddition(
                contract=ColumnContract(name, declared_type),
                sql=f"ALTER TABLE predictions ADD COLUMN {name} {declared_type}",
            )
            for name, declared_type in (
                ("device_id", "TEXT"),
                ("match_key", "TEXT"),
                ("side", "TEXT"),
                ("team_a", "TEXT"),
                ("team_b", "TEXT"),
                ("event_date", "TEXT"),
                ("created_at_ms", "INTEGER"),
                ("lock_at", "INTEGER"),
                ("settled_at", "INTEGER"),
                ("result", "TEXT"),
                ("points", "REAL"),
                ("crowd_share_at_lock", "REAL"),
            )
        ),
    ),
    # A cancelled event is terminal but has no score or appearance log.  Keep
    # the publisher evidence on the game row so settlement can void its props
    # idempotently instead of guessing from a missing event id.
    Migration(
        migration_id="20260827_001_prop_game_cancellation",
        table="prop_games",
        additions=tuple(
            ColumnAddition(
                contract=ColumnContract(name, "TEXT"),
                sql=f"ALTER TABLE prop_games ADD COLUMN {name} TEXT",
            )
            for name in ("cancelled_at", "cancel_reason", "cancel_source")
        ),
    ),
    Migration(
        migration_id="20261017_001_home_prop_cache",
        table="home_prop_cache",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("generated_at", "TEXT", not_null=True),
            ColumnContract("payload", "TEXT", not_null=True),
        ),
        create_sql=(
            "CREATE TABLE home_prop_cache ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "generated_at TEXT NOT NULL, payload TEXT NOT NULL)"
        ),
        objects=(
            SchemaObject(
                "table",
                "home_prop_cache",
                "CREATE TABLE home_prop_cache ("
                "id INTEGER PRIMARY KEY CHECK (id = 1), "
                "generated_at TEXT NOT NULL, payload TEXT NOT NULL)",
            ),
        ),
    ),
    Migration(
        migration_id="20261017_002_tennis_grade_provenance",
        table="tennis_model_grades",
        additions=tuple(
            ColumnAddition(
                contract=ColumnContract(name, "TEXT"),
                sql=f"ALTER TABLE tennis_model_grades ADD COLUMN {name} TEXT",
            )
            for name in (
                "result_source",
                "result_game_date",
                "result_fetched_at",
                "result_payload_sha256",
            )
        ),
        required_columns=(
            ColumnContract("league", "TEXT", not_null=True, primary_key=1),
            ColumnContract("game_id", "TEXT", not_null=True, primary_key=2),
            ColumnContract("winner", "TEXT", not_null=True),
            ColumnContract("total_games_error", "REAL"),
            ColumnContract("graded_at", "TEXT", not_null=True),
            ColumnContract("result_source", "TEXT"),
            ColumnContract("result_game_date", "TEXT"),
            ColumnContract("result_fetched_at", "TEXT"),
            ColumnContract("result_payload_sha256", "TEXT"),
        ),
        create_sql=(
            "CREATE TABLE tennis_model_grades ("
            "league TEXT NOT NULL CHECK(league IN ('atp','wta')), "
            "game_id TEXT NOT NULL, "
            "winner TEXT NOT NULL CHECK(winner IN ('correct','incorrect')), "
            "total_games_error REAL, graded_at TEXT NOT NULL, "
            "result_source TEXT, result_game_date TEXT, result_fetched_at TEXT, "
            "result_payload_sha256 TEXT, PRIMARY KEY(league, game_id))"
        ),
        objects=(
            SchemaObject(
                "trigger",
                "tennis_model_grades_immutable_update",
                """CREATE TRIGGER tennis_model_grades_immutable_update
                   BEFORE UPDATE ON tennis_model_grades BEGIN
                     SELECT RAISE(ABORT, 'tennis model grades are immutable');
                   END""",
            ),
            SchemaObject(
                "trigger",
                "tennis_model_grades_immutable_delete",
                """CREATE TRIGGER tennis_model_grades_immutable_delete
                   BEFORE DELETE ON tennis_model_grades BEGIN
                     SELECT RAISE(ABORT, 'tennis model grades are immutable');
                   END""",
            ),
        ),
    ),
    Migration(
        migration_id="20261020_001_nba_sportsdataverse_history_view",
        table="player_game_logs",
        additions=(),
        objects=tuple(
            SchemaObject(*item) for item in nba_sdv_schema.MIGRATION_OBJECTS
        ) + (
            SchemaObject(
                "view",
                player_game_logs_view.VIEW,
                player_game_logs_view.SDV_SUBQUERY_DDL_VIEW,
                previous_sql=player_game_logs_view.PREVIOUS_DDL_VIEW,
            ),
        ),
    ),
    Migration(
        migration_id="20261021_001_player_game_logs_view_indexed_sdv_join",
        table="player_game_logs",
        additions=(),
        objects=(
            SchemaObject(
                "view",
                player_game_logs_view.VIEW,
                player_game_logs_view.DDL_VIEW,
                previous_sql=player_game_logs_view.SDV_SUBQUERY_DDL_VIEW,
            ),
        ),
    ),
    # A signed-in person's game picks follow the account to another phone. Empty for
    # guests; the device id stays the owner of record for anything picked before sign-in.
    Migration(
        migration_id="20261225_001_predictions_account_id",
        table="predictions",
        additions=(
            ColumnAddition(
                contract=ColumnContract("account_id", "TEXT"),
                sql="ALTER TABLE predictions ADD COLUMN account_id TEXT",
            ),
        ),
    ),
    # Participation measurement for the participatory-sports experiment: what happened,
    # when, for which anonymous device and cohort. No names, emails or picks.
    Migration(
        migration_id="20261225_002_participation_events",
        table="participation_events",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("device_hash", "TEXT", not_null=True),
            ColumnContract("event", "TEXT", not_null=True),
            ColumnContract("cohort", "TEXT"),
            ColumnContract("surface", "TEXT"),
            ColumnContract("competition_window", "TEXT"),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=PARTICIPATION_EVENTS_SQL,
        objects=(SchemaObject("table", "participation_events", PARTICIPATION_EVENTS_SQL),),
    ),
    # Earned collectibles (docs/specifications/EARNED-COLLECTIBLES.md): next-goal picks, the
    # cards they and game-winner picks earn, game packs, and which finals were re-checked.
    Migration(
        migration_id="20261228_001_collectibles_live_picks",
        table="live_picks",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("league", "TEXT", not_null=True),
            ColumnContract("game_id", "TEXT", not_null=True),
            ColumnContract("device_id", "TEXT", not_null=True),
            ColumnContract("pick_type", "TEXT", not_null=True),
            ColumnContract("athlete_id", "TEXT", not_null=True),
            ColumnContract("locked_at_ms", "INTEGER", not_null=True),
        ),
        create_sql=collectibles_schema.SCHEMA_LIVE_PICKS,
        objects=(
            SchemaObject("table", "live_picks", collectibles_schema.SCHEMA_LIVE_PICKS),
            SchemaObject("index", "live_picks_game", dict(collectibles_schema.INDEXES)["live_picks_game"]),
            SchemaObject("index", "live_picks_owner", dict(collectibles_schema.INDEXES)["live_picks_owner"]),
        ),
    ),
    Migration(
        migration_id="20261228_002_collectible_cards",
        table="collectible_cards",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("code", "TEXT", not_null=True),
            ColumnContract("source", "TEXT", not_null=True),
            ColumnContract("kind", "TEXT", not_null=True),
            ColumnContract("status", "TEXT", not_null=True, default="'active'"),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=collectibles_schema.SCHEMA_CARDS,
        objects=(
            SchemaObject("table", "collectible_cards", collectibles_schema.SCHEMA_CARDS),
            SchemaObject("index", "collectible_cards_owner",
                         dict(collectibles_schema.INDEXES)["collectible_cards_owner"]),
        ),
    ),
    Migration(
        migration_id="20261228_003_collectible_packs",
        table="collectible_packs",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("code", "TEXT", not_null=True),
            ColumnContract("device_id", "TEXT", not_null=True),
            ColumnContract("picks_correct", "INTEGER", not_null=True),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=collectibles_schema.SCHEMA_PACKS,
        objects=(
            SchemaObject("table", "collectible_packs", collectibles_schema.SCHEMA_PACKS),
            SchemaObject("index", "collectible_packs_owner",
                         dict(collectibles_schema.INDEXES)["collectible_packs_owner"]),
        ),
    ),
    Migration(
        migration_id="20261228_004_collectible_finals",
        table="collectible_finals",
        additions=(),
        required_columns=(
            ColumnContract("league", "TEXT", not_null=True, primary_key=1),
            ColumnContract("game_id", "TEXT", not_null=True, primary_key=2),
            ColumnContract("finalized_at", "INTEGER", not_null=True),
        ),
        create_sql=collectibles_schema.SCHEMA_FINALS,
        objects=(SchemaObject("table", "collectible_finals", collectibles_schema.SCHEMA_FINALS),),
    ),
    # Free welcome pack (Micah, 2026-12-28): every user may claim one pack from a recent game.
    # Its own table, so collectible_packs is never altered; one per device and per account.
    Migration(
        migration_id="20261228_005_collectible_welcome",
        table="collectible_welcome",
        additions=(),
        required_columns=(
            ColumnContract("device_id", "TEXT", primary_key=1),
            ColumnContract("pack_id", "INTEGER", not_null=True),
            ColumnContract("account_id", "TEXT"),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=collectibles_schema.SCHEMA_WELCOME,
        objects=(SchemaObject("table", "collectible_welcome", collectibles_schema.SCHEMA_WELCOME),)
        + tuple(SchemaObject("index", name, sql) for name, sql in collectibles_schema.WELCOME_INDEXES),
    ),
    # Discovery measurement (docs/specifications/MOBILE-ONBOARDING.md): introductions shown and
    # opened, follows, hides and engagement, against a one-way hash of the device or account.
    Migration(
        migration_id="20261230_001_discovery_events",
        table="discovery_events",
        additions=(),
        required_columns=(
            ColumnContract("id", "INTEGER", primary_key=1),
            ColumnContract("event_id", "TEXT", not_null=True),
            ColumnContract("owner_hash", "TEXT", not_null=True),
            ColumnContract("event", "TEXT", not_null=True),
            ColumnContract("entity", "TEXT"),
            ColumnContract("sport", "TEXT"),
            ColumnContract("surface", "TEXT"),
            ColumnContract("content", "TEXT"),
            ColumnContract("intro", "TEXT"),
            ColumnContract("reason", "TEXT"),
            ColumnContract("rank", "INTEGER"),
            ColumnContract("version", "TEXT"),
            ColumnContract("arm", "TEXT"),
            ColumnContract("detail", "TEXT"),
            ColumnContract("occurred_at", "INTEGER", not_null=True),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=DISCOVERY_EVENTS_SQL,
        objects=(
            SchemaObject("table", "discovery_events", DISCOVERY_EVENTS_SQL),
            SchemaObject("index", "discovery_events_once", DISCOVERY_EVENTS_UNIQUE_SQL),
        ),
    ),
    Migration(
        migration_id="20270102_001_pack_redemptions",
        table="pack_redemptions",
        additions=(),
        required_columns=(
            ColumnContract("device_id", "TEXT", not_null=True, primary_key=1),
            ColumnContract("sequence", "INTEGER", not_null=True, primary_key=2),
            ColumnContract("pack_id", "INTEGER", not_null=True),
            ColumnContract("cost", "INTEGER", not_null=True),
            ColumnContract("created_at", "INTEGER", not_null=True),
        ),
        create_sql=pack_rewards.SCHEMA,
        objects=(SchemaObject("table", "pack_redemptions", pack_rewards.SCHEMA),),
    ),
)

REGISTRY_CONTRACT = (
    ColumnContract("migration_id", "TEXT", primary_key=1),
    ColumnContract("checksum", "TEXT", not_null=True),
    ColumnContract(
        "applied_at",
        "TEXT",
        not_null=True,
        default="datetime('now')",
    ),
)


@dataclass(frozen=True)
class MigrationStatus:
    migration_id: str
    state: str
    detail: str


@dataclass(frozen=True)
class CheckResult:
    path: str
    statuses: tuple[MigrationStatus, ...]

    @property
    def ok(self) -> bool:
        return all(status.state == "applied" for status in self.statuses)


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _read_only_connection(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(
        "file:{}?mode=ro".format(quote(path, safe="/")), uri=True
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA query_only=ON")
    return connection


def _backup_read_connection(path: str) -> sqlite3.Connection:
    """Read-only source for VACUUM INTO.

    ``mode=ro`` alone is enough to guarantee the source is never written;
    ``PRAGMA query_only=ON`` would additionally block VACUUM INTO, which the
    read-only connection performs against the *destination* file.
    """
    connection = sqlite3.connect(
        "file:{}?mode=ro".format(quote(path, safe="/")), uri=True
    )
    return connection


def _normalize_type(value: object) -> str:
    return " ".join(str(value or "").upper().split())


def _normalize_default(value: object) -> str | None:
    if value is None:
        return None
    normalized = " ".join(str(value).strip().split())
    while (
        len(normalized) >= 2
        and normalized[0] == "("
        and normalized[-1] == ")"
    ):
        normalized = normalized[1:-1].strip()
    return normalized


def _table_exists(
    connection: sqlite3.Connection, table: str
) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone() is not None


def table_columns(
    connection: sqlite3.Connection, table: str
) -> dict[str, ColumnContract]:
    contracts = {}
    for row in connection.execute(
        f"PRAGMA table_info({_quote_identifier(table)})"
    ):
        contracts[row["name"]] = ColumnContract(
            name=row["name"],
            declared_type=_normalize_type(row["type"]),
            not_null=bool(row["notnull"]),
            default=_normalize_default(row["dflt_value"]),
            primary_key=int(row["pk"]),
        )
    return contracts


def _contract_difference(
    actual: ColumnContract, expected: ColumnContract
) -> str | None:
    differences = []
    checks = (
        (
            "type",
            _normalize_type(actual.declared_type),
            _normalize_type(expected.declared_type),
        ),
        ("not_null", actual.not_null, expected.not_null),
        (
            "default",
            _normalize_default(actual.default),
            _normalize_default(expected.default),
        ),
        ("primary_key", actual.primary_key, expected.primary_key),
    )
    for label, found, wanted in checks:
        if found != wanted:
            differences.append(
                f"{label}={found!r}, expected {wanted!r}"
            )
    return "; ".join(differences) if differences else None


def _verify_table_contract(
    connection: sqlite3.Connection,
    table: str,
    expected_columns: Iterable[ColumnContract],
) -> list[str]:
    if not _table_exists(connection, table):
        return [f"required table {table!r} is missing"]
    actual = table_columns(connection, table)
    errors = []
    for expected in expected_columns:
        found = actual.get(expected.name)
        if found is None:
            errors.append(f"{table}.{expected.name} is missing")
            continue
        difference = _contract_difference(found, expected)
        if difference:
            errors.append(
                f"{table}.{expected.name} has wrong contract: {difference}"
            )
    return errors


def _normalize_sql(sql: str) -> str:
    return " ".join(sql.strip().rstrip(";").lower().split())


def _schema_object_sql(
    connection: sqlite3.Connection, object_type: str, name: str
) -> str | None:
    row = connection.execute(
        "SELECT sql FROM sqlite_master WHERE type=? AND name=?",
        (object_type, name),
    ).fetchone()
    return None if row is None else str(row[0] or "")


def _superseding_views(migration: Migration) -> dict[str, set[str]]:
    """View definitions that LATER migrations install, by view name.

    A later migration may replace a view an earlier one created (it names the earlier text
    as `previous_sql`). The earlier migration is still re-verified on every run, and the
    replaced text is no longer in the database, so its view passes when a later migration
    declares exactly what is there. Only later ones: an old definition never satisfies a
    newer migration.
    """
    ids = [item.migration_id for item in MIGRATIONS]
    if migration.migration_id not in ids:
        return {}
    later: dict[str, set[str]] = {}
    for item in MIGRATIONS[ids.index(migration.migration_id) + 1:]:
        for obj in item.objects:
            if obj.object_type == "view":
                later.setdefault(obj.name, set()).add(_normalize_sql(obj.sql))
    return later


def _verify_schema_objects(
    connection: sqlite3.Connection, objects: Iterable[SchemaObject],
    superseded: dict[str, set[str]] | None = None,
) -> tuple[list[str], list[str]]:
    missing = []
    wrong = []
    for item in objects:
        actual = _schema_object_sql(connection, item.object_type, item.name)
        label = f"{item.object_type} {item.name}"
        if actual is None:
            missing.append(label)
        elif (item.object_type == "view" and superseded
                and _normalize_sql(actual) in superseded.get(item.name, ())):
            continue
        elif _normalize_sql(actual) != _normalize_sql(item.sql):
            if (item.previous_sql is not None
                    and _normalize_sql(actual)
                    == _normalize_sql(item.previous_sql)):
                missing.append(label)
            else:
                wrong.append(label)
    return missing, wrong


def _verify_migration_contract(
    connection: sqlite3.Connection, migration: Migration
) -> list[str]:
    expected = {
        contract.name: contract for contract in migration.required_columns
    }
    expected.update({
        addition.contract.name: addition.contract
        for addition in migration.additions
    })
    errors = _verify_table_contract(
        connection,
        migration.table,
        expected.values(),
    )
    missing, wrong = _verify_schema_objects(
        connection, migration.objects, _superseding_views(migration)
    )
    errors.extend(f"missing {item}" for item in missing)
    errors.extend(f"wrong definition for {item}" for item in wrong)
    return errors


def _registry_rows(
    connection: sqlite3.Connection,
) -> dict[str, str]:
    if not _table_exists(connection, REGISTRY_TABLE):
        return {}
    errors = _verify_table_contract(
        connection, REGISTRY_TABLE, REGISTRY_CONTRACT
    )
    if errors:
        raise MigrationError("; ".join(errors))
    return {
        row["migration_id"]: row["checksum"]
        for row in connection.execute(
            "SELECT migration_id, checksum FROM app_schema_migrations"
        )
    }


def inspect_connection(
    connection: sqlite3.Connection,
    migrations: Sequence[Migration] = MIGRATIONS,
) -> tuple[MigrationStatus, ...]:
    try:
        registry = _registry_rows(connection)
    except MigrationError as exc:
        return (MigrationStatus("registry", "error", str(exc)),)

    registry_exists = _table_exists(connection, REGISTRY_TABLE)
    statuses = []
    for migration in migrations:
        existing = table_columns(connection, migration.table)
        registered = registry.get(migration.migration_id)
        if not existing:
            if migration.table == REGISTRY_TABLE:
                # The registry is bootstrapped by the runner itself
                # (REGISTRY_SQL) before any migration applies; a missing
                # registry is "pending", never an error.
                statuses.append(
                    MigrationStatus(
                        migration.migration_id,
                        "pending",
                        "registry table bootstrap required",
                    )
                )
                continue
            if migration.create_sql is not None and registered is None:
                statuses.append(
                    MigrationStatus(
                        migration.migration_id,
                        "pending",
                        f"migration required; create table {migration.table!r}",
                    )
                )
                continue
            statuses.append(
                MigrationStatus(
                    migration.migration_id,
                    "error",
                    f"required table {migration.table!r} is missing",
                )
            )
            continue

        expected_columns = {
            contract.name: contract for contract in migration.required_columns
        }
        expected_columns.update({
            addition.contract.name: addition.contract
            for addition in migration.additions
        })
        missing = []
        wrong = []
        for contract in expected_columns.values():
            actual = existing.get(contract.name)
            if actual is None:
                missing.append(contract.name)
                continue
            difference = _contract_difference(actual, contract)
            if difference:
                wrong.append(
                    f"{migration.table}.{contract.name}: "
                    f"{difference}"
                )

        missing_objects, wrong_objects = _verify_schema_objects(
            connection, migration.objects, _superseding_views(migration)
        )
        if wrong:
            state, detail = "error", (
                "wrong column contract: " + "; ".join(wrong)
            )
        elif wrong_objects:
            state, detail = "error", (
                "wrong schema object definition: " + "; ".join(wrong_objects)
            )
        elif registered is not None and registered != migration.checksum:
            state, detail = "error", (
                f"checksum mismatch: database has {registered}, "
                f"code has {migration.checksum}"
            )
        elif registered is not None and (missing or missing_objects):
            absent = missing + [f"{item} missing" for item in missing_objects]
            state, detail = "error", (
                "registered migration is missing schema: "
                + ", ".join(absent)
            )
        elif registered is not None:
            state, detail = "applied", (
                f"checksum={migration.checksum}"
            )
        elif missing or missing_objects:
            absent = missing + [f"{item} missing" for item in missing_objects]
            state, detail = "pending", (
                "migration required; missing " + ", ".join(absent)
            )
        else:
            state, detail = "adopt", (
                "schema is exact; registry adoption required"
                if registry_exists
                else "schema is exact; registry creation and adoption required"
            )
        statuses.append(
            MigrationStatus(migration.migration_id, state, detail)
        )
    return tuple(statuses)


def _validated_database_path(path: str) -> str:
    candidate = Path(path)
    if not candidate.is_absolute():
        raise MigrationError(
            f"database path must be absolute: {path!r}"
        )
    if not candidate.is_file():
        raise MigrationError(
            f"database does not exist or is not a file: {candidate}"
        )
    return str(candidate)


def check_database(
    path: str,
    migrations: Sequence[Migration] = MIGRATIONS,
) -> CheckResult:
    absolute = _validated_database_path(path)
    with _read_only_connection(absolute) as connection:
        statuses = inspect_connection(connection, migrations)
    return CheckResult(absolute, statuses)


def _backup_path(path: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime(
        "%Y%m%dT%H%M%S.%fZ"
    )
    return f"{path}.pre-schema-{timestamp}.bak"


def create_verified_backup(
    path: str, destination: str | None = None
) -> str:
    absolute = _validated_database_path(path)
    backup_path = destination or _backup_path(absolute)
    if not os.path.isabs(backup_path):
        raise MigrationError(
            f"backup path must be absolute: {backup_path!r}"
        )
    if os.path.exists(backup_path):
        raise MigrationError(
            f"backup path already exists: {backup_path}"
        )

    try:
        with _backup_read_connection(absolute) as source:
            source_check = source.execute(
                "PRAGMA quick_check"
            ).fetchone()[0]
            if source_check != "ok":
                raise MigrationError(
                    f"source quick_check failed: {source_check}"
                )
            # VACUUM INTO, never cp: a plain copy of a live database races
            # writers and produces a torn snapshot (proved 2026-08-05: the
            # copy reported `database disk image is malformed` while the
            # source passed a full integrity_check). VACUUM INTO writes a
            # consistent snapshot and works from a read-only connection in
            # both `delete` and `wal` journal modes.
            source.execute(
                f"VACUUM INTO {_quote_identifier(backup_path)}"
            )
        with sqlite3.connect(backup_path) as backup:
            backup_check = backup.execute(
                "PRAGMA quick_check"
            ).fetchone()[0]
        if backup_check != "ok":
            raise MigrationError(
                f"backup quick_check failed: {backup_check}"
            )
    except Exception:
        if os.path.exists(backup_path):
            os.unlink(backup_path)
        raise
    return backup_path


def _raise_on_errors(
    statuses: Sequence[MigrationStatus],
) -> None:
    errors = [
        f"{status.migration_id}: {status.detail}"
        for status in statuses
        if status.state == "error"
    ]
    if errors:
        raise MigrationError("; ".join(errors))


def apply_database(
    path: str,
    migrations: Sequence[Migration] = MIGRATIONS,
    backup_destination: str | None = None,
) -> tuple[str, tuple[MigrationStatus, ...]]:
    absolute = _validated_database_path(path)
    before = check_database(absolute, migrations)
    _raise_on_errors(before.statuses)
    backup_path = create_verified_backup(
        absolute, backup_destination
    )

    connection = sqlite3.connect(absolute)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=60000")
    applied = []
    try:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(REGISTRY_SQL)
        registry = _registry_rows(connection)
        for migration in migrations:
            registered = registry.get(migration.migration_id)
            if registered is not None:
                if registered != migration.checksum:
                    raise MigrationError(
                        f"{migration.migration_id}: checksum mismatch"
                    )
                errors = _verify_migration_contract(connection, migration)
                if errors:
                    raise MigrationError(
                        f"{migration.migration_id}: "
                        + "; ".join(errors)
                    )
                applied.append(
                    MigrationStatus(
                        migration.migration_id,
                        "applied",
                        f"unchanged checksum={migration.checksum}",
                    )
                )
                continue

            existing = table_columns(connection, migration.table)
            if not existing:
                if migration.create_sql is None:
                    raise MigrationError(
                        f"{migration.migration_id}: required table "
                        f"{migration.table!r} is missing"
                    )
                connection.execute(migration.create_sql)
                existing = table_columns(connection, migration.table)
                changed = True
            else:
                changed = False
            for addition in migration.additions:
                actual = existing.get(addition.contract.name)
                if actual is not None:
                    difference = _contract_difference(
                        actual, addition.contract
                    )
                    if difference:
                        raise MigrationError(
                            f"{migration.migration_id}: "
                            f"{migration.table}."
                            f"{addition.contract.name} has wrong "
                            f"contract: {difference}"
                        )
                    continue
                connection.execute(addition.sql)
                changed = True

            superseded = _superseding_views(migration)
            for item in migration.objects:
                actual = _schema_object_sql(
                    connection, item.object_type, item.name
                )
                if actual is None:
                    connection.execute(item.sql)
                    changed = True
                elif (item.object_type == "view"
                        and _normalize_sql(actual) in superseded.get(item.name, ())):
                    continue
                elif _normalize_sql(actual) != _normalize_sql(item.sql):
                    if (item.previous_sql is not None
                            and _normalize_sql(actual)
                            == _normalize_sql(item.previous_sql)):
                        if item.object_type != "view":
                            raise MigrationError(
                                f"{migration.migration_id}: only views may "
                                "declare a replaceable previous definition"
                            )
                        connection.execute(
                            f"DROP VIEW IF EXISTS {_quote_identifier(item.name)}"
                        )
                        connection.execute(item.sql)
                        changed = True
                    else:
                        raise MigrationError(
                            f"{migration.migration_id}: wrong definition for "
                            f"{item.object_type} {item.name}"
                        )

            errors = _verify_migration_contract(connection, migration)
            if errors:
                raise MigrationError(
                    f"{migration.migration_id}: " + "; ".join(errors)
                )
            connection.execute(
                "INSERT INTO app_schema_migrations"
                "(migration_id, checksum) VALUES(?, ?)",
                (migration.migration_id, migration.checksum),
            )
            applied.append(
                MigrationStatus(
                    migration.migration_id,
                    "applied" if changed else "adopted",
                    f"checksum={migration.checksum}",
                )
            )
        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()

    verified = check_database(absolute, migrations)
    if not verified.ok:
        raise MigrationError(
            "post-commit verification failed: "
            + "; ".join(
                f"{status.migration_id}: {status.state} {status.detail}"
                for status in verified.statuses
            )
        )
    return backup_path, tuple(applied)


def _print_result(result: CheckResult) -> None:
    print(f"database: {result.path}")
    for status in result.statuses:
        print(
            f"{status.state.upper():7} "
            f"{status.migration_id}: {status.detail}"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check or apply LegendaryPicks SQLite migrations"
    )
    parser.add_argument("--db", required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.check:
            result = check_database(args.db)
            _print_result(result)
            return 0 if result.ok else 1
        backup_path, statuses = apply_database(args.db)
        print(f"backup: {backup_path} (quick_check=ok)")
        for status in statuses:
            print(
                f"{status.state.upper():7} "
                f"{status.migration_id}: {status.detail}"
            )
        _print_result(check_database(args.db))
        return 0
    except (MigrationError, sqlite3.Error) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
