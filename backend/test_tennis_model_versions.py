import json
import sqlite3

import pytest

import tennis_daily_projections as tdp


def _store_with_version(model_version):
    con = sqlite3.connect(":memory:")
    tdp.store_candidates(con, "atp", "2026-10-20", {"g1": {"modelVersion": model_version}}, "2026-10-20T00:00:00Z")
    return con


def test_v2_is_the_active_model():
    assert tdp.ACTIVE_MODEL == "v2"
    assert tdp.MODEL_VERSION_STRINGS[tdp.ACTIVE_MODEL] == "tennis-global-surface-elo-blend-v2"


def test_unknown_model_version_is_refused():
    con = sqlite3.connect(":memory:")
    with pytest.raises(ValueError, match="unknown tennis model version"):
        tdp.project_day(con, "atp", "2026-10-20", [], model="v3")


def test_a_stored_day_from_another_version_is_not_served():
    con = _store_with_version(tdp.MODEL_VERSION_STRINGS["v1"])
    assert tdp.stored_candidates(con, "atp", "2026-10-20") is None


def test_a_stored_day_from_the_active_version_is_served():
    con = _store_with_version(tdp.MODEL_VERSION_STRINGS["v2"])
    assert tdp.stored_candidates(con, "atp", "2026-10-20") == {"g1": {"modelVersion": tdp.MODEL_VERSION_STRINGS["v2"]}}
