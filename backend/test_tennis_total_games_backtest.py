import tennis_total_games_backtest as backtest


def test_total_games_parser_excludes_match_tiebreak_points_and_parenthetical_points():
    assert backtest.total_games("6-4 7-6(5) [10-8]") == 23
    assert backtest.total_games("6-3 3-6 6-4") == 28
    assert backtest.total_games("[10-8]") is None


def test_empirical_distribution_is_smoothed_over_the_declared_support():
    distribution = backtest.empirical_distribution([20, 20, 22])
    assert len(distribution) == backtest.SUPPORT_MAX + 1
    assert abs(sum(distribution.values()) - 1.0) < 1e-12
    assert distribution[20] > distribution[21] > 0


def test_perfect_point_mass_has_zero_crps_and_full_interval_coverage():
    distribution = {20: 1.0}
    metrics = backtest.distribution_metrics(distribution, 20)
    assert metrics["log_score"] == 0
    assert metrics["crps"] == 0
    assert backtest._interval_coverage(distribution, 20, 0.90)


def test_log_score_penalizes_a_miss_and_crps_is_finite():
    distribution = {20: 0.5, 21: 0.5}
    metrics = backtest.distribution_metrics(distribution, 23)
    assert metrics["log_score"] > 30
    assert metrics["crps"] == 2.25
