import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from market_almanac.studio.export import export
from market_almanac.studio.models import analyze, fit, spatial
from market_almanac.studio.panel import ROOT, build, changes, controls, country, discover, transform
from market_almanac.workbench.spec import ResearchSpec, load_spec

STUDY = Path("docs/research/specs/transmission.json")


def design(kind="associational", **fields):
    spec = json.loads(STUDY.read_text())
    spec["study_type"] = kind
    spec["dataset"].update(fields)
    return ResearchSpec.model_validate(spec)


def test_pins_and_observation_accounting(tmp_path):
    idx = discover()
    assert len(idx["countries"]) == 42
    for iso in idx["countries"]:
        for s in country(iso)["series"]:
            assert set(s["prices"]).isdisjoint(s["excluded"])
            assert min(s["prices"].values(), default=1) > 0
    (tmp_path / "index.json").write_bytes((ROOT / "index.json").read_bytes())
    (tmp_path / "NER.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="hash mismatch"):
        country("NER", tmp_path)
    with pytest.raises(ValueError):
        design(release="other")


def test_calendar_gaps_rebase_and_fx():
    idx = pd.Index(["2020-01", "2020-02", "2020-03", "2020-04"])
    x = pd.Series([1.0, np.nan, 4.0, 8.0], index=idx)
    a = transform(x)
    assert a.dlog.iloc[:3].isna().all() and a.pct.iloc[-1] == 100
    assert a.ma3.isna().all()
    assert changes(x, ["2020-04"]).isna().all()
    np.testing.assert_allclose(changes(x, []), changes(x * 123, []))
    with pytest.raises(ValueError, match="logarithm"):
        changes(-x, [])
    d = design().dataset
    with pytest.raises(ValueError, match="direction"):
        controls(d, {"fx": {"unit": "USD per domestic"}}, idx)
    frame = controls(d, {"world_rice": {"values": x.dropna().to_dict()}}, idx)
    assert frame.lag_1.isna().all()
    assert frame.lag_0.iloc[-1] == pytest.approx(np.log(2))


def test_no_retrospective_revision_leakage():
    with pytest.raises(ValueError, match="Revised"):
        design("predictive", end="2019-02", cutoff="2020-02")
    with pytest.raises(ValueError, match="cutoff"):
        design("predictive", end="2026-11", cutoff="2026-12")
    with pytest.raises(ValueError, match="delay"):
        design("predictive", cutoff="2026-12", delay=1)
    with pytest.raises(ValueError, match="leads"):
        design(lags=[-1])
    with pytest.raises(ValueError, match="causal"):
        design("causal")
    with pytest.raises(ValueError, match="extra_forbidden"):
        design(fixed_effects=["period"])
    d = design("predictive", cutoff="2026-12", balanced=True)
    panel, _, _ = build(d)
    assert panel.price.notna().all() and panel.month.max() == "2026-09"


def test_time_support_rank_and_nonstationary_levels():
    rng = np.random.default_rng(71)
    n = 120
    x, y = rng.normal(size=(2, n))
    t = np.arange(n)
    assert np.corrcoef(t + x, t + y)[0, 1] > 0.99
    assert abs(np.corrcoef(np.diff(t + x), np.diff(t + y))[0, 1]) < 0.25
    f = pd.DataFrame(
        dict(lag_0=x, lag_1=y, outcome=0.5 * x - 0.2 * y + 0.1),
        index=pd.period_range("2010-01", periods=n, freq="M").astype(str),
    )
    cols = ["lag_0", "lag_1"]
    r = fit(f, cols)
    assert r["cumulative"] == pytest.approx(0.3)
    assert "pvalue" not in r
    for bad in [f.iloc[:30], pd.concat([f, f]), f.assign(lag_1=x), f.assign(lag_1=x + y * 1e-7), f.assign(lag_1=0.0)]:
        with pytest.raises(ValueError):
            fit(bad, cols)
    f.iloc[89, 2] += 100
    assert fit(f, cols)["diagnostics"]["influential_month"] == f.index[89]


def test_spatial_known_distance_and_incompatible_group():
    f = pd.DataFrame(dict(id=["a", "b"], price=[2.0, 6.0], lat=[0.0, 0.0], lon=[-135.0, 135.0], month=["2021-02"] * 2))
    pair = next(spatial(f))
    assert pair["km"] == pytest.approx(np.pi * 6371.0088 / 2)
    assert pair["median_abs_log_gap"] == pytest.approx(np.log(3))
    with pytest.raises(ValueError, match="incompatible"):
        analyze(f.assign(commodity=["Maize", "Rice"]), False)


def test_real_workflow(tmp_path):
    spec = load_spec(STUDY)
    out = tmp_path / "rice"
    result = export(spec, out)
    assert result["summary"]["observed"] == 12240
    assert [m["n"] for m in result["models"]] == [113, 110, 113]
    assert result["withheld"][0].startswith("BEN")
    assert load_spec(out / "spec.json").spec_hash() == spec.spec_hash()
    f = pd.read_parquet(out / "panel.parquet")
    with pytest.raises(ValueError, match="Conflicting"):
        analyze(f.assign(lag_0=np.arange(len(f))), True)
    with zipfile.ZipFile(out / "study.zip") as z:
        for name, sha in json.loads(z.read("manifest.json"))["sha256"].items():
            assert hashlib.sha256(z.read(name)).hexdigest() == sha
