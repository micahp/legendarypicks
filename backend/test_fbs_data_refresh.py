"""The weekly NCAAF data refresh: only the current season is replaced, the swap is one rename, nothing live is lost."""
import datetime as dt
import os

import pytest

import fbs_data_refresh as refresh


def _touch(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def test_season_runs_june_to_may():
    assert refresh.current_season(dt.date(2026, 12, 15)) == 2026
    assert refresh.current_season(dt.date(2027, 1, 19)) == 2026
    assert refresh.current_season(dt.date(2027, 6, 1)) == 2027


def test_unchanged_entries_link_to_the_real_file_and_this_season_is_left_for_the_download(tmp_path):
    live, dest = tmp_path / "live", tmp_path / "dest"
    for name in ("cfb_schedules_2025.parquet", "cfb_schedules_2026.parquet", "espn_pbp_2026.parquet",
                 "cfb_team_info_2025.parquet", "fbs_coverage/manifest.json",
                 "espn_cfb_pbp/play_by_play_2025.parquet", "espn_cfb_pbp/play_by_play_2026.parquet",
                 "cfbfastR_cfb_pbp/play_by_play_2026.parquet"):
        _touch(str(live / name))
    dest.mkdir()
    refresh.link_unchanged(str(live), str(dest), 2026)
    names = {os.path.relpath(os.path.join(d, f), dest) for d, _, fs in os.walk(dest) for f in fs}
    names |= {os.path.relpath(os.path.join(d, x), dest) for d, xs, _ in os.walk(dest) for x in xs
              if os.path.islink(os.path.join(d, x))}
    assert "cfb_schedules_2025.parquet" in names and "espn_cfb_pbp/play_by_play_2025.parquet" in names
    assert not any("2026" in n for n in names)
    assert not any(n.startswith("fbs_coverage") for n in names)
    assert os.readlink(dest / "cfb_schedules_2025.parquet") == str(live / "cfb_schedules_2025.parquet")
    assert not os.path.islink(dest / "espn_cfb_pbp")


def test_swap_moves_a_real_folder_aside_once_then_only_repoints_the_link(tmp_path):
    _touch(str(tmp_path / "parquet" / "a.parquet"))
    first, second = tmp_path / "data-20261215T000000Z", tmp_path / "data-20261222T000000Z"
    first.mkdir()
    second.mkdir()
    refresh.point_live_at(str(tmp_path), str(first))
    assert os.path.realpath(tmp_path / "parquet") == str(first)
    assert (tmp_path / "data-initial" / "a.parquet").exists()
    refresh.point_live_at(str(tmp_path), str(second))
    assert os.path.realpath(tmp_path / "parquet") == str(second)
    assert (tmp_path / "data-initial" / "a.parquet").exists()


def test_prune_keeps_the_live_folder_the_initial_one_and_the_newest_earlier_ones(tmp_path):
    stamps = ["data-202612%02dT000000Z" % d for d in (1, 8, 15, 22, 29)]
    for name in stamps + ["data-initial"]:
        (tmp_path / name).mkdir()
    live = str(tmp_path / stamps[0])
    removed = refresh.prune(str(tmp_path), live, keep=2)
    assert removed == stamps[1:3]
    assert sorted(os.listdir(tmp_path)) == sorted([stamps[0], stamps[3], stamps[4], "data-initial"])


def test_a_failed_check_leaves_the_live_data_and_no_half_folder(tmp_path, monkeypatch):
    live = tmp_path / "live"
    _touch(str(live / "cfb_schedules_2025.parquet"))
    (tmp_path / "parquet").symlink_to(live)
    monkeypatch.setattr(refresh, "download", lambda season, dest: [])
    monkeypatch.setattr(refresh, "previous_training_end", lambda db: "2026-10-17")

    def refuse(*args):
        raise RuntimeError("training end moved back")
    monkeypatch.setattr(refresh, "check_frame", refuse)
    import fbs_cfbfastr_coverage as coverage
    import fbs_model_service as service
    monkeypatch.setattr(coverage, "build", lambda *a: {"counts_by_season": {}})
    monkeypatch.setattr(service, "load_coverage", lambda: {"manifest": {"counts_by_season": {"2025": {}}}})
    with pytest.raises(RuntimeError, match="moved back"):
        refresh.run(str(tmp_path), 2026, dt.datetime(2026, 12, 21, tzinfo=dt.timezone.utc), db_path="unused")
    assert os.path.realpath(tmp_path / "parquet") == str(live)
    assert sorted(os.listdir(tmp_path)) == ["live", "parquet"]
