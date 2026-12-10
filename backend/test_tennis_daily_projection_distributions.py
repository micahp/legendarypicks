import math

from tennis_daily_projections import (_count_distribution, _count_dispersion,
                                      _historical_total_games_distribution, _total_games_from_score,
                                      resolve_event_metadata)


def test_count_distribution_is_normalized_and_has_the_requested_mean():
    probabilities = _count_distribution(8.0, 0.12, 80)
    assert abs(sum(probabilities.values()) - 1.0) < 1e-12
    expected = sum(int(value) * probability for value, probability in probabilities.items())
    assert abs(expected - 8.0) < 1e-8


def test_count_distribution_accepts_poisson_limit_and_zero_mean():
    poisson = _count_distribution(4.0, 0.0, 80)
    assert abs(sum(poisson.values()) - 1.0) < 1e-12
    assert abs(sum(int(value) * probability for value, probability in poisson.items()) - 4.0) < 1e-8
    assert _count_distribution(0.0, 0.1, 5) == {"0": 1.0}


def test_negative_binomial_mom_dispersion_is_zero_without_overdispersion():
    assert _count_dispersion([0.0, 1.0, 1.0, 2.0]) == 0.0
    assert math.isclose(_count_dispersion([0.0, 4.0, 8.0, 12.0]), 31.0 / 54.0)


def test_event_rules_cover_reviewed_hard_court_events_and_unknowns_fail_closed():
    assert resolve_event_metadata("atp", "315", "Shanghai") == {
        "surface": "Hard", "best_of": 3, "final_set": "tiebreak", "final_set_tiebreak_at": 6
    }
    assert resolve_event_metadata("wta", "381", "Wuhan")["surface"] == "Hard"
    assert resolve_event_metadata("atp", "", "Roland Garros")["best_of"] == 5
    assert resolve_event_metadata("wta", "", "Australian Open")["best_of"] == 3
    assert resolve_event_metadata("atp", "", "Unknown Open") is None


def test_score_parser_excludes_super_tiebreak_points_and_empirical_pmf_is_smoothed():
    assert _total_games_from_score("6-4 3-6 [10-8]") == 19
    assert _total_games_from_score("6-4 7-6(5)") == 23
    assert _total_games_from_score("RET 3-2") is None
    distribution = _historical_total_games_distribution([19, 23, 23])
    assert len(distribution) == 121
    assert abs(sum(distribution.values()) - 1.0) < 1e-12
    assert distribution["23"] > distribution["19"] > distribution["0"]
