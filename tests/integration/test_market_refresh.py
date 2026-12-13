"""Exercise the monthly candidate on isolated snapshots, a failed country and a resumed delivery."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from market_almanac import refresh as job
from market_almanac.context.store import ContextStore
from market_almanac.data.schema import PRICES, coerce
from market_almanac.globaldata import qc, registry
from tests import context_support as cs
from tests.global_support import obs_rows


def test_series_month_revisions_are_disjoint_from_new_reporting() -> None:
    old = obs_rows(months=6, skip={1}, extra=[(0, 333, "")])
    new = obs_rows(months=7, skip={3}, prices={2: 500}, extra=[(0, 333, "")])
    new.loc[new.period.eq(pd.Timestamp("2023-05-01")), "market_name"] = "New label"
    new["retrieved_at"] += pd.Timedelta(days=2)
    expected = {
        "new": ["2023-07"],
        "backfill": ["2023-02"],
        "removed": ["2023-04"],
        "corrected": ["2023-03"],
        "metadata": ["2023-05"],
    }
    assert job.revisions(old, new.iloc[::-1]) == {old.series_id.iloc[0]: expected}
    distinct = obs_rows(months=1, unit="bag")
    assert job.revisions(old, distinct)[distinct.series_id.iloc[0]] == {"backfill": ["2023-01"]}


def test_changed_definitions_survive_equal_values(tmp_path: Path) -> None:
    snap = cs.build_snapshot(tmp_path)
    store = ContextStore(snap.dir.parent)
    result = store.write_snapshot(
        snap.observations(),
        snap.series_table().to_dict("records"),
        json.loads((snap.dir / "rejected.json").read_text()),
        snap.manifest["sources"],
        definitions={"rice": "new definition"},
        now=datetime(2026, 12, 1, tzinfo=UTC),
    )
    assert result.status == "written"
    assert result.manifest["revision_diff"]["revised"] == 0
    assert result.manifest["parent_snapshot_id"] == snap.snapshot_id


def test_recovery_clean_install_and_immutable_pilot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base, work = job.local(tmp_path / "base"), tmp_path / "trial"
    store = job.PartitionStore(base.lake_dir, "live")
    old = {c: coerce(obs_rows(country=c), PRICES) for c in ("KEN", "NER")}
    for code, rows in old.items():
        store.write("prices", code, rows, provider="hdx_hapi", qc=qc.summarise_partition(rows))
    job.build_global_catalog(base)
    job.shocks.build_shock_catalog(base)
    snap = cs.build_snapshot(tmp_path / "ctx")
    shutil.copytree(snap.dir, ContextStore.for_settings(base).path(snap.snapshot_id))
    pub = job.GlobalPrices(base).public_dir
    for obj, key, filename in (
        (registry, "PACKAGED_REGISTRY", "coverage_registry.json"),
        (registry, "PACKAGED_MARKETS", "coverage_markets.json"),
        (job.prices, "RELEASE_FILE", "prices_release.json"),
        (job.contexts, "RELEASE_FILE", "context_release.json"),
    ):
        monkeypatch.setattr(obj, key, pub / filename)
    job.write(registry.PACKAGED_REGISTRY, registry.build_registry(**registry.collect_inputs(base)))
    job.write(registry.PACKAGED_MARKETS, registry.build_market_index(base))
    job.write(job.prices.RELEASE_FILE, dict(snapshots=job.snapshot_ids(base), observations=60, sha256="1" * 64))
    job.write(
        job.contexts.RELEASE_FILE,
        dict(snapshot_id=snap.snapshot_id, observation_hash=snap.manifest["observation_hash"], sha256="2" * 64),
    )
    job.write(
        pub / "market_release.json",
        job.prices.release_lock(
            None, job._sha256(job.GlobalPrices(base).catalog_path()), job._sha256(pub / job.shocks.SHOCK_CATALOG)
        ),
    )
    calls = []

    async def discover(_, *, market_directory):
        assert not market_directory
        return dict(countries={c: {"name": c} for c in old})

    async def fetch(country):
        calls.append(country)
        if country == "NER":
            if calls.count(country) == 1:
                raise TimeoutError("provider unavailable")
            return coerce(obs_rows(country=country, months=31), PRICES), [], 1
        return old[country], [], 1

    async def context(*args):
        return snap

    monkeypatch.setattr(job.discovery, "discover_hdx", discover)
    monkeypatch.setattr(job.ingest, "hdx_price_fetcher", lambda s: fetch)
    monkeypatch.setattr(job, "refresh", context)
    with pytest.raises(ValueError, match="price retrieval incomplete"):
        job.run(base, work, "trial")
    candidate = work / "candidate"
    assert not candidate.exists()
    job.run(base, work, "trial")
    job.run(base, work, "trial")
    assert calls.count("KEN") == 1 and calls.count("NER") == 2
    assert len(store.list_snapshots("prices", "NER")) == 1
    changes = json.loads((candidate / "revisions.json").read_text())
    assert changes["series"] == {old["NER"]["series_id"].iloc[0]: {"new": ["2025-07"]}}
    assert json.loads((candidate / "prospective.json").read_text())["matured"] == 0
    assert (candidate / "ledger/00000001.json").read_bytes() == Path("docs/benchmark/ledger/00000001.json").read_bytes()
    (candidate / "revisions.json").write_text("{}")
    with pytest.raises(ValueError, match="mismatch"):
        job.run(base, work, "trial")


def test_price_refresh_does_not_depend_on_market_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    import asyncio

    class Provider:
        async def _paginate(self, path, params, use_cache):
            assert path == "/metadata/data-availability" and not use_cache
            assert params == {"subcategory": "food-prices-market-monitor"}
            return [dict(location_code="NER", location_name="Niger", **params)]

    monkeypatch.setattr("market_almanac.providers.build_providers", lambda s: {"hdx_hapi": Provider()})
    record = asyncio.run(job.discovery.discover_hdx(job.local(tmp_path), market_directory=False))
    assert record["market_rows"] is None
    assert "markets_listed" not in record["countries"]["NER"]
