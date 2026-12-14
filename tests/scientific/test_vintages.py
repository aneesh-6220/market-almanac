"""Archived deliveries and transparent synthetic changes."""

from pathlib import Path

import pandas as pd
import pytest

from market_almanac.vintages import compare, demo, editions, impacts
from tests.global_support import obs_rows, write_country


def test_synthetic_correction_revises_future_denominators_only_at_exact_lags():
    report = demo()
    assert "Synthetic" in report["source"]
    assert report["source_counts"] == dict(new=1, backfill=1, removed=1, corrected=1, metadata=1)
    rows = {r["period"]: r for r in report["changed_calculations"]}
    assert rows["2020-02"]["pct_1m_new"] == 25
    assert rows["2020-03"]["pct_1m_new"] == pytest.approx(-20)
    assert rows["2021-02"]["pct_12m_new"] == pytest.approx(-20)
    assert rows["2020-06"]["pct_1m_old"] is None
    assert rows["2020-10"]["pct_1m_new"] is None
    assert "2020-04" not in rows


def test_sha_verified_comparison_of_separately_installed_editions(tmp_path: Path):
    a, b = tmp_path / "original", tmp_path / "candidate"
    old = write_country(a, "TST", obs_rows(months=4))
    updated = obs_rows(months=5, prices={1: 101.5})
    updated["retrieved_at"] += pd.Timedelta(days=1)
    new = write_country(b, "TST", updated)
    assert editions(a, "TST")[0]["snapshot_id"] == old
    report = compare(a, "TST", old, new, new_root=b)
    assert report["source_counts"] == {"corrected": 1, "new": 1}
    assert report["coverage"]["new"]["known_publication_rows"] == 0
    with pytest.raises(ValueError, match="order"):
        compare(b, "TST", new, old, new_root=a)
    path = b / "lake/live/partitions/prices/TST" / new / "data.parquet"
    path.write_bytes(path.read_bytes() + b"corrupt")
    with pytest.raises(ValueError, match="integrity"):
        compare(a, "TST", old, new, new_root=b)


@pytest.mark.parametrize("extra", [101.0, 999.0])
def test_duplicated_month_loses_both_pairs(extra):
    old = obs_rows(months=3)
    new = obs_rows(months=3, extra=[(1, extra, "")])
    change = impacts(old, new)
    assert change["coverage"]["old"]["monthly_pairs"] == 2
    assert change["coverage"]["new"]["monthly_pairs"] == 0
    assert change["changed_calculations"][0]["price_new"] is None


def test_changed_definition_requires_a_distinct_series():
    old = obs_rows(months=3)
    with pytest.raises(ValueError, match="identity"):
        impacts(old, old.assign(currency="USD"))
    change = impacts(old, obs_rows(months=3, currency="USD"))
    assert change["source_counts"] == dict(removed=3, backfill=3)


def test_sign_reversals_on_common_support_exclude_zero_and_missing():
    a = obs_rows(months=4, prices={0: 10.0, 1: 15.0, 2: 15.0, 3: 20.0})
    b = obs_rows(months=4, prices={0: 10.0, 1: 8.0, 2: 9.0}, skip={3})
    exact = impacts(a, b)["impact_summary"]["pct_1m"]
    assert exact == dict(common_pairs=2, gained_pairs=0, lost_pairs=1, changed_on_common=2, strict_sign_flips=1)
