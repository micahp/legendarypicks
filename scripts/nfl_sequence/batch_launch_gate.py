"""Bounded fail-closed batch launch helpers; no engine or database dependency."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import islice


def run_stage(jobs, worker, on_result, concurrency):
    """Run bounded waves. Drain in-flight jobs; never start another wave after failure.

    on_result(job, result, error) must return True only for accepted jobs.
    """
    if type(concurrency) is not int or concurrency < 1:
        raise ValueError('concurrency must be a positive integer')
    pending = iter(jobs)
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        while True:
            wave = list(islice(pending, concurrency))
            if not wave:
                return True
            accepted = True
            futures = {pool.submit(worker, job): job for job in wave}
            for future in as_completed(futures):
                try:
                    result, error = future.result(), None
                except Exception as exc:
                    result, error = None, exc
                if not on_result(futures[future], result, error):
                    accepted = False
            if not accepted:
                return False


def accepted_full_game_row(row, *, research_penalties=False):
    """Separate verified mechanical penalty research from release-ready games."""
    if not isinstance(row, dict):
        return False
    scope = row.get('score_scope')
    release = row.get('forecast_release_validated')
    research = row.get('research_only_penalty_model')
    if research_penalties:
        accepted_scope = (scope == 'research_mechanically_verified_final'
                          and research is True and release is False)
    else:
        accepted_scope = (research is not True and
                          ((scope == 'valid_final' and release is not False)
                           or (scope == 'release_validated_final' and release is True)))
    return (row.get('valid_full_game') is True and row.get('complete_game') is True
            and accepted_scope
            and all(type(row.get(k)) is int and row[k] >= 0 for k in ('home_points', 'away_points')))


def require_full_seed_census(rows, start, count, *, research_penalties=False):
    """Require exactly the planned complete, legal seeds in the explicit scope."""
    if (not isinstance(rows, list) or len(rows) != count
            or any(not isinstance(row, dict) or type(row.get('seed')) is not int for row in rows)
            or {row['seed'] for row in rows} != set(range(start, start + count))):
        raise ValueError('SEED_CENSUS_MISMATCH')
    for row in rows:
        if not accepted_full_game_row(row, research_penalties=research_penalties):
            raise ValueError(f"INVALID_SEED seed={row['seed']} status={row.get('status')} "
                             f"blocker={row.get('blocker')} error={row.get('error')}")
    return count


def require_report(report, game, snapshot_sha, commit, start, count, *, research_penalties=False):
    sim = report.get("simulation") or {}
    summary = report.get("summary") or {}
    if (report.get("game_id") != game
            or (report.get("data_sources") or {}).get("source_snapshot_sha256") != snapshot_sha
            or (report.get("source") or {}).get("base_commit") != commit
            or (report.get("source") or {}).get("producer_worktree_dirty") is not False
            or (report.get("pregame_snapshot", {}).get("evaluation") or {}).get("verified") is not True):
        raise ValueError("RUN_IDENTITY_OR_PROVENANCE_MISMATCH")
    if (sim.get("requested_games") != count or sim.get("seed_start") != start
            or sim.get("seed_end_inclusive") != start + count - 1):
        raise ValueError("RUN_SEED_PLAN_MISMATCH")
    require_full_seed_census(summary.get("outcomes"), start, count, research_penalties=research_penalties)
    # Some frozen aggregators omit completed overtime games. The actual seed census
    # is authoritative; retain the historical summary count as a separate diagnostic.
    return count
