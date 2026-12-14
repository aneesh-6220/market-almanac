"""Independent arithmetic checks and invalid-design tests for the local extensions."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import pytest
from scipy.stats import ttest_1samp
from scripts.retail_challenger import CARD, blend

from market_almanac.benchmark import challenger, pilot_audit, prospective, stress
from market_almanac.benchmark.models import METHODS
from market_almanac.benchmark.population import MONTHS
from tests.test_prospective import SID, Clock, history, vintage


def synthetic():
    series = pd.DataFrame([np.arange(len(MONTHS)) + 100.0], columns=MONTHS, index=["sid"])
    task = pd.DataFrame(
        dict(
            series_id="sid",
            country="NER",
            commodity="Maize",
            target=["2023-01", "2023-02"],
            origin=["2022-12", "2023-01"],
            cutoff=["2022-11", "2022-12"],
            status="scored",
            reason="matched",
            actual=200.0,
            no_change=[170.0, 171.0],
            history=210.0,
            economic=205.0,
        )
    )
    return series, task


def test_calendar_and_coverage():
    panel, task = synthetic()
    panel.loc["sid", MONTHS[72:]] = 1e30
    rows, report = challenger._evaluate(CARD, blend, task, panel)
    np.testing.assert_allclose(rows.challenger, np.sqrt([170 * 160, 171 * 161]))
    assert report["full_reference"]["challenger"]["mae"] == pytest.approx(np.log(200 / rows.challenger).mean())
    for bad in [None, 0, -1, float("nan"), True, float("inf"), "5"]:
        _, summary = challenger._evaluate(CARD, lambda p, _, rng, v=bad: 200.0 if len(p) == 71 else v, task, panel)
        assert summary["common"] == 1 and summary["full_reference"] is None
        assert summary["common_support"]["no_change"]["mae"] == pytest.approx(np.log(200 / 170))
    _, summary = challenger._evaluate(CARD, lambda *_: 1 / 0, task, panel)
    assert summary["decisions"] == {"failed:ZeroDivisionError": 2} and summary["common_support"] is None
    with pytest.raises(ValueError, match="duplicate"):
        challenger._evaluate(CARD, blend, pd.concat([task, task]), panel)
    with pytest.raises(ValueError, match="cutoff"):
        challenger._evaluate(CARD, blend, task.assign(cutoff="2023-02"), panel)
    with pytest.raises(ValueError, match="cutoff"):
        challenger.Declaration(**(CARD.model_dump() | {"cutoff": "target_month"}))


def test_replayable_callback_package(monkeypatch, tmp_path):
    panel, _ = synthetic()
    roster = pd.DataFrame(
        dict(reason="eligible", country="NER", commodity="Maize", currency="XOF", market_code="m"), index=panel.index
    )
    context = dict.fromkeys(["imf.cpi_headline.NER", "wb.pink.maize"], np.zeros(len(MONTHS)))
    monkeypatch.setattr(challenger, "load", lambda _: (None, roster, panel, context))
    monkeypatch.setattr(challenger, "digest", lambda _: "0" * 64)
    spec = dict(
        version="1.0", countries=["NER"], commodities=["Maize"], methods=list(METHODS), start="2023-01", end="2023-02"
    )
    output = tmp_path / "result.zip"
    summary = challenger.run(tmp_path, spec, CARD, blend, output)
    assert summary["reference"] == summary["common"] == 2
    with ZipFile(output) as f:
        assert json.loads(f.read("scores.json")) == summary
        for name, expected in json.loads(f.read("manifest.json"))["files"].items():
            assert hashlib.sha256(f.read(name)).hexdigest() == expected


def test_stress_validation():
    x = np.random.default_rng(442).normal(size=(40, 42))
    np.testing.assert_array_equal(
        np.abs(x.mean(axis=1)) > stress.student_width(x), ttest_1samp(x, 0, axis=1).pvalue < 0.05
    )
    starts = np.random.default_rng(901).integers(42, size=(999, 7))
    months = ((starts[:, :, None] + np.arange(6)) % 42).reshape(999, 42)
    p = (
        1 + (np.abs(x[:, months].mean(axis=2) - x.mean(axis=1)[:, None]) >= np.abs(x.mean(axis=1)[:, None])).sum(axis=1)
    ) / 1000
    np.testing.assert_array_equal(np.abs(x.mean(axis=1)) > stress.circular_width(x), p <= 0.05)
    keep = np.array([[[True, False], [True, True]]])
    values = np.array([[[1, 999], [3, 5]]])
    assert stress.contributions(values, keep).mean() == 2.5
    report = json.loads(Path("docs/benchmark/stress-results.json").read_text())
    assert report["replications"] == 4000
    for method in ("circular6", "monthly_t", "group3_t"):
        rows = [r for r in report["results"] if r["method"] == method]
        assert {r["scenario"] for r in rows} == set(stress.SCENARIOS)
        assert not all(r["meets_scenario"] for r in rows)


def test_independent_pilot_replay_with_rehashed_corruption(monkeypatch, tmp_path):
    ledger = tmp_path / "ledger"
    partitions = tmp_path / "lake/live/partitions/prices/NER"
    partitions.mkdir(parents=True)
    monkeypatch.setattr(Clock, "current", datetime(2026, 12, 12, tzinfo=UTC))
    for mod in [prospective, pilot_audit]:
        monkeypatch.setattr(mod, "datetime", Clock)
    monkeypatch.setattr(prospective, "_revision", lambda: "a" * 40)
    issue = prospective.update(ledger, *vintage(partitions, "2026-12-01", history()), [SID])
    Clock.current = datetime(2027, 4, 1, tzinfo=UTC)
    for stamp, value in [("2027-02-01", 194), ("2027-03-01", 97)]:
        prospective.update(ledger, *vintage(partitions, stamp, {"2027-01": value}))
    verification = pilot_audit.audit(tmp_path, ledger, issue["sha256"])
    assert verification["mature"] == 1 and verification["score_events"] == 2
    file = ledger / "00000003.json"
    corrupt = json.loads(file.read_text())
    corrupt.pop("sha256")
    corrupt["records"][0]["absolute_log_error"]["no_change"] = 77
    corrupt["sha256"] = hashlib.sha256(prospective._encode(corrupt)).hexdigest()
    file.write_text(json.dumps(corrupt))
    with pytest.raises(ValueError, match="score mismatch"):
        pilot_audit.audit(tmp_path, ledger, issue["sha256"])
