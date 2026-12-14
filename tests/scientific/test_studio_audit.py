"""Mutation checks for the independent study verifier."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scripts.verify_studio import LAGS, compare, spatial


def test_auditor_rejects_shifted_panels_and_falsified_primary_models():
    rng = np.random.default_rng(922)
    x = rng.normal(size=(40, 4))
    sample = pd.DataFrame(x, columns=LAGS).assign(iso="NER", month=range(40), outcome=1 + x[:, 0] - x[:, 2])
    panel = sample.assign(id="a", country="NER", lat=1.0, lon=2.0, world=1.0, price=2.0, cpi=3.0, dlog=4.0, fx=5.0)
    model = dict(
        group="NER", n=40, cumulative=0.0, coefficients=dict(intercept=1.0, lag_0=1.0, lag_1=0.0, lag_2=-1.0, lag_3=0.0)
    )
    result = {"models": [model]}
    assert compare(panel, sample, panel.iloc[::-1], result)["rows"] == 40
    with pytest.raises(ValueError, match="lag_1"):
        compare(panel, sample, panel.assign(lag_1=panel.lag_0), result)
    with pytest.raises(ValueError, match="roster"):
        compare(panel, sample, panel.iloc[1:], result)
    with pytest.raises(ValueError, match="duplicate"):
        compare(panel, sample, pd.concat([panel, panel]), result)
    with pytest.raises(ValueError, match="support"):
        compare(panel, sample, panel, {"models": [dict(model, n=200)]})
    with pytest.raises(ValueError, match="cumulative"):
        compare(panel, sample, panel, {"models": [dict(model, cumulative=1.0)]})


def test_independent_chord_distance_and_sparse_support(tmp_path: Path):
    panel = pd.DataFrame(
        dict(
            iso="NER",
            id=["a", "b"],
            month="2020-01",
            lat=[90.0, 0.0],
            lon=[30.0, 30.0],
            price=[10.0, 20.0],
            dlog=[None, 0.3],
        )
    )
    pairs = pd.DataFrame(
        [
            dict(
                group="NER",
                a="a",
                b="b",
                km=np.pi * 6371.0088 / 2,
                levels=1,
                median_abs_log_gap=np.log(2.0),
                changes=0,
                correlation=None,
                both_large=0,
            )
        ]
    )
    months = pd.DataFrame([dict(group="NER", month="2020-01", reporters=2, changes=1, dispersion=None)])
    pairs.to_csv(tmp_path / "pairs.csv", index=False)
    months.to_csv(tmp_path / "monthly.csv", index=False)
    assert spatial(panel, tmp_path)["pairs.csv"]["rows"] == 1
    pairs.assign(km=90.0).to_csv(tmp_path / "pairs.csv", index=False)
    with pytest.raises(ValueError, match="km"):
        spatial(panel, tmp_path)
