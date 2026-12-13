import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from market_almanac.benchmark.__main__ import generate, validate
from market_almanac.benchmark.extensions import challenge, weather
from market_almanac.benchmark.models import METHODS, forecast, peer_signal, ridge, tune
from market_almanac.benchmark.population import MONTHS, changes, inputs
from market_almanac.benchmark.statistics import blocks, holm, simulation, summarize, weights

OUT = Path("apps/web/public/benchmark")


def example():
    rng = np.random.default_rng(27)
    return 100 * np.exp(rng.normal(size=len(MONTHS)) * 0.1), *rng.normal(size=(3, len(MONTHS))) * 0.1


def test_embargo_and_feature_publication():
    args = example()
    before = forecast(*args)
    u = 90
    for a, delay in zip(args, [2, 3, 2, 2], strict=True):
        a[u - delay + 1 :] = 999
    for k, v in forecast(*args).items():
        np.testing.assert_allclose(before[k][: u + 1], v[: u + 1])
    assert before["n_history"][u] == u - 6
    assert before["n_economic"][u] == u - 6  # Synthetic complete CPI changes already supplied.


def test_tuning_purges_overlapping_labels_and_prefers_shrinkage():
    y = np.zeros(110)
    y[79:] = 1
    alpha = tune(y, [np.zeros_like(y), np.ones_like(y), np.ones_like(y)])
    assert alpha[80] == 100 and alpha[85] == 10


def test_rebase_gap_and_unsupported_fx():
    key = "imf.cpi_headline.X"
    table = pd.DataFrame(
        dict(series_key=key, month=MONTHS[:10], value=range(1, 11), reference_period=["a"] * 4 + ["b"] * 6)
    )
    c = changes(table, key)
    assert np.isfinite(c[3]) and np.isnan(c[4:7]).all() and np.isfinite(c[7])
    table.loc[6, "value"] = np.nan
    assert np.isnan(changes(table, key)[6:10]).all()
    with pytest.raises(ValueError, match="unsupported"):
        changes(table, "imf.fx_end_period.X")


def test_incompatible_peers_and_market_duplicates():
    table = pd.DataFrame(dict(country="X", commodity="Rice", currency=["A", "A", "B", "A"], market_code=[1, 1, 2, 3]))
    prices = pd.DataFrame([[1.0, 2.0], [2.0, 10.0], [5.0, 9.0], [1.0, 3.0]])
    m = peer_signal(prices, table)
    assert m[0][0][1] == pytest.approx(np.log(3))
    assert m[2][1][1] == 0


def test_conditioning_extremes_and_signal():
    rng = np.random.default_rng(77)
    x = rng.standard_normal(600)
    design = np.column_stack([x, x, x * 0])
    y = x * 0.08
    y[100] = 1e7
    signal, _ = ridge(design, y, np.ones(600))
    placebo, _ = ridge(rng.permutation(design), y, np.ones(600))
    assert np.max(abs(signal[200:])) <= 0.3
    assert np.mean(abs(signal[200:] - y[200:])) < 0.1 * np.mean(abs(placebo[200:] - y[200:]))


def test_weights_duplicate_fail_closed_and_multiplicity():
    rows = pd.DataFrame(
        dict(
            country=["a", "a", "a", "b"],
            commodity="rice",
            series_id=["1", "1", "2", "3"],
            target=[1, 2, 1, 1],
            status="scored",
        )
    )
    np.testing.assert_allclose(weights(rows), [0.125, 0.125, 0.25, 0.5])
    with pytest.raises(ValueError, match="duplicate"):
        summarize(pd.concat([rows, rows]), METHODS, [1, 2])
    with pytest.raises(ValueError, match="model failure"):
        summarize(rows.assign(status="failed"), METHODS, [1, 2])
    np.testing.assert_allclose(holm([0.8, 0.02, 0.01]), [0.8, 0.04, 0.03])
    assert (np.diff(blocks(42, 6, 10, 92)[:, :6], axis=1) % 42 == 1).all()
    results = simulation()
    assert results[-3]["rejection_rate"] > 0.1 and results[-2]["rejection_rate"] < 0.6


def test_task_and_challenge():
    p, c, w, _ = example()
    meta = pd.DataFrame(dict(country=["NER"], commodity=["Maize"], currency=["XOF"], market_code=["001"]))
    panel = pd.DataFrame([p], columns=MONTHS)
    spec = validate(None, meta)
    with pytest.raises(ValueError):
        validate(dict(spec, end="2026-07"), meta)
    with pytest.raises(ValueError):
        validate(dict(spec, methods=["economic"]), meta)
    rows = pd.DataFrame(generate(meta, panel, {"imf.cpi_headline.NER": c, "wb.pink.maize": w}, spec))
    assert len(rows) == 42 and rows.status.eq("scored").all()
    test, metric = challenge(lambda h, _: h.iloc[-1], panel, rows)
    np.testing.assert_allclose(test.prediction, rows.no_change)
    assert metric is not None
    for invalid in (None, -1, np.nan):
        result, metric = challenge(lambda h, _, v=invalid: v if len(h) > 80 else 1, panel, rows)
        assert metric is None and len(result) == 42


def test_weather_vintage():
    frame = pd.DataFrame(
        dict(
            series_id="s",
            month="2021-01",
            available=["2021-02", "2022-01"],
            value=[1, 2],
            snapshot="a" * 64,
            provider="NASA POWER",
        )
    )
    assert weather(frame, "s", pd.Period("2021-03", "M")).value.tolist() == [1]
    with pytest.raises(ValueError):
        weather(frame.assign(available="2021-01"), "s", pd.Period("2021-03", "M"))


def test_pins_and_published_population(tmp_path):
    manifest = json.loads((OUT / "manifest.json").read_text())
    first = tmp_path / next(iter(manifest["files"]))
    first.parent.mkdir(parents=True)
    first.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="snapshot mismatch"):
        inputs(tmp_path)
    rows = pd.read_csv(OUT / "predictions.csv.gz")
    report = json.loads((OUT / "summary.json").read_text())
    assert len(rows) == 42 * report["eligible"] == report["scheduled"]
    assert rows.status.value_counts().to_dict() == {k: report[k] for k in ("missing", "scored", "withheld")}
    assert not rows.duplicated(["series_id", "target"]).any()
    assert rows.loc[rows.status == "scored", list(METHODS)].notna().all().all()
    assert rows.loc[rows.status == "missing", "actual"].isna().all()
    assert len(rows.country.unique()) == report["eligible_countries"]


def test_short_subset_never_exposes_degenerate_ranges():
    rows = pd.read_csv(OUT / "predictions.csv.gz")
    sub = rows[(rows.country == "NER") & rows.target.between("2024-01", "2024-06")]
    result = summarize(sub, ["history", "economic", "no_change"], sorted(sub.target.unique()))
    assert all(set(c) == {"baseline", "delta"} for c in result["contrasts"])
    assert "blocks" not in result["robustness"]
