"""The screening comparison is paired, causal in observation time and explicit about missing prices."""

from __future__ import annotations

import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from market_almanac.analytics.shocks import compute_signals
from market_almanac.benchmark import anomaly

PUBLIC = Path("apps/web/public/benchmark/anomaly.json")


def test_screen_matches_investigator_across_calendar_boundaries_and_missing_reports():
    rng = np.random.default_rng(28)
    p = rng.lognormal(4, 0.15, 160)
    p[65:73] = np.nan
    p[[12, 73, 99, 101]] = [np.inf, 0, -1, np.nan]
    dates = pd.date_range("2001-08", periods=len(p), freq="MS")
    expected = compute_signals(pd.Series(p, index=dates)).z.to_numpy()
    observed = [anomaly.scores(p[: i + 1], d.month)[0] for i, d in enumerate(dates)]
    np.testing.assert_allclose(observed, expected, equal_nan=True)


def test_growth_uses_only_previous_same_month_pairs_and_excludes_current_from_scale():
    p = np.random.default_rng(49).lognormal(4, 0.12, 121)
    p[-1] *= 9
    expected = 0.0
    for lag, weight in [(3, 0.4), (12, 0.6)]:
        samples = [(p[i] / p[i - lag]) ** (1 / lag) - 1 for i in range(12, 121, 12)]
        expected += weight * (samples[-1] - np.mean(samples[:-1])) / np.std(samples[:-1], ddof=1)
    assert anomaly.scores(p, 1)[1] == pytest.approx(expected)
    p[-4] = np.nan
    assert np.isnan(anomaly.scores(p, 1)[1])


def test_seasonal_regression_is_fitted_on_prior_prices_only_and_respects_units():
    p = np.random.default_rng(5).lognormal(4, 0.1, 121)
    y = p[:-1].reshape(10, 12)
    years = (np.arange(10) - 4.5)[:, None]
    trend = (years * y).sum() / (12 * np.square(years).sum())
    residual = y - y.mean(axis=0) - years * trend
    expected = (p[-1] - y[:, 0].mean() - 5.5 * trend) / np.sqrt((residual**2).sum() / 107)
    assert anomaly.scores(p, 1)[2] == pytest.approx(expected)
    np.testing.assert_allclose(anomaly.scores(p, 1), anomaly.scores(p / 1000, 1))
    p[:-1:12] = np.nan
    assert np.isnan(anomaly.scores(p, 1)[2])


def test_no_imputation_or_artificial_scale():
    p = np.ones(121)
    p[-1] = 200
    assert np.isnan(anomaly.scores(p, 1)).all()
    p[-1] = np.nan
    assert np.isnan(anomaly.scores(p, 1)).all()
    assert np.isnan(anomaly.scores(np.arange(1, 30), 1)).all()
    with pytest.raises(ValueError):
        anomaly.scores(p, 13)


def test_matched_detection_control_flags_and_delay_on_known_intervention():
    rows = anomaly.synthetic()
    assert rows == json.loads(PUBLIC.read_text())["synthetic"]
    for row in rows:
        assert 0 <= row["false_alarms"] <= row["detected"] <= row["common"] <= anomaly.TRIALS - row["withheld"]
        assert sum(row["first_detection_by_lag"]) <= row["balanced"] <= row["common"]
        if row["regime"] == "Stable":
            assert row["detected"] > 0.9 * row["common"]
            assert row["false_alarms"] < 0.05 * row["common"]
        if row["regime"] == "Sparse":
            assert 0 < row["common"] < anomaly.TRIALS
        if row["regime"] == "Prior break":
            assert row["false_alarms"] > row["common"] / 2


def test_agreement_does_not_count_withholding_as_a_negative():
    result = anomaly._agreement(np.array([[np.nan, 4, 5], [3, 3, 3], [1, 1, 1], [2, 3, 1]]))
    assert (result["common"], result["unanimous"], result["all_flag"]) == (3, 2, 1)
    assert result["methods"][1]["flags"] == 2


def test_wrong_partition_rejected_before_parquet_read(tmp_path):
    directory = tmp_path / "partitions" / "prices" / "NER" / anomaly.SNAPSHOT
    directory.mkdir(parents=True)
    (directory / "data.parquet").write_bytes(b"substituted")
    with pytest.raises(ValueError, match="SHA-256"):
        anomaly.historical(tmp_path)


def test_real_panel_reproduces_public_counts_when_installed():
    lake = Path(os.getenv("MARKET_ALMANAC_REAL_DATA_DIR", "data")) / "lake" / "live"
    if not (lake / "partitions" / "prices" / "NER" / anomaly.SNAPSHOT).exists():
        pytest.skip("Install global-prices-v2 to verify the real panel")
    assert anomaly.historical(lake) == json.loads(PUBLIC.read_text())["historical"]
