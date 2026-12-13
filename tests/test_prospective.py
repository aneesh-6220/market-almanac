"""Synthetic immutable WFP partitions, with a controlled UTC clock only in tests."""

import hashlib
import json
import math
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from market_almanac.benchmark import prospective as pilot
from market_almanac.data.identity import series_id

KEY = dict(
    provider="hdx_hapi",
    country_iso3="NER",
    market_code="99",
    commodity_code="1",
    price_type="Retail",
    price_flag="actual",
    currency="XOF",
    unit="KG",
    market_name="A",
    commodity_name="Rice",
    lat=12.0,
    lon=8.0,
)
SID = series_id(**KEY)


class Clock(datetime):
    current = datetime(2026, 12, 12, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        return cls.current


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(pilot, "datetime", Clock)
    monkeypatch.setattr(Clock, "current", datetime(2026, 12, 12, tzinfo=UTC))
    monkeypatch.setattr(pilot, "_revision", lambda: "a" * 40)


def vintage(root: Path, stamp: str, prices: dict[str, float], **changes) -> tuple[Path, str]:
    directory = root / stamp
    directory.mkdir()
    retrieved = datetime.fromisoformat(stamp).replace(tzinfo=UTC)
    rows = []
    for month, price in prices.items():
        period = datetime.fromisoformat(month + "-01")
        rows.append(
            dict(
                KEY,
                series_id=SID,
                period=period,
                price=float(price),
                quality_flags="",
                reference_period_start=period.replace(tzinfo=UTC),
                reference_period_end=period.replace(day=28, tzinfo=UTC),
                published_at=None,
                retrieved_at=retrieved,
            )
        )
    rows[-1].update(changes)
    path = directory / "data.parquet"
    pq.write_table(pa.Table.from_pylist(rows), path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    meta = dict(
        snapshot_id=stamp,
        dataset="prices",
        provider="hdx_hapi",
        mode="live",
        country_iso3="NER",
        file_sha256=digest,
        retrieved_at_max=retrieved.isoformat(),
        created_at=retrieved.isoformat(),
    )
    (directory / "manifest.json").write_text(json.dumps(meta))
    return directory, digest


def history():
    return {pilot._month(Clock.current, i): 100 + i for i in range(-13, -1)}


def test_horizon_matching_and_vintages(tmp_path):
    ledger = tmp_path / "ledger"
    initial = vintage(tmp_path, "2026-12-01", history() | {"2026-11": 99999})
    issue = pilot.update(ledger, *initial, [SID])
    forecast = issue["records"][0]
    assert forecast["target"] == "2027-01" and forecast["cutoff"] == "2026-10"
    assert (forecast["median3"], forecast["no_change"], forecast["seasonal"]) == (97, 98, 89)
    assert pilot.summary(ledger)["pending"] == 1
    with pytest.raises(ValueError, match="already issued"):
        pilot.update(ledger, *initial, [SID])
    Clock.current = datetime(2027, 5, 1, tzinfo=UTC)
    with pytest.raises(ValueError, match="no mature"):
        pilot.update(ledger, *vintage(tmp_path, "2027-01-30", {"2027-01": 10}))
    missing = pilot.update(ledger, *vintage(tmp_path, "2027-02-02", {"2026-10": 10}))
    assert missing["records"][0]["actual"] is None
    assert pilot.summary(ledger)["missing"] == 1
    first = vintage(tmp_path, "2027-03-01", {"2027-01": 194})
    score = pilot.update(ledger, *first, anchor=issue["sha256"])["records"][0]
    assert score["kind"] == "first"
    assert score["absolute_log_error"]["median3"] == pytest.approx(math.log(2))
    with pytest.raises(ValueError, match="newer"):
        pilot.update(ledger, *first)
    correction = pilot.update(ledger, *vintage(tmp_path, "2027-04-01", {"2027-01": 97}))
    assert correction["records"][0]["kind"] == "subsequent"
    report = pilot.summary(ledger)
    assert report["matured"] == report["revised"] == 1 and report["performance"] is None
    assert pilot.read(ledger)[0] == issue and pilot.read(ledger)[2]["records"][0] == score
    (ledger / "00000004.json").unlink()
    with pytest.raises(ValueError, match="anchor"):
        pilot.read(ledger, correction["sha256"])
    (ledger / "00000001.json").write_text(json.dumps(issue | {"revision": "fabricated"}))
    with pytest.raises(ValueError, match="broken ledger"):
        pilot.summary(ledger)


@pytest.mark.parametrize(
    "change",
    [
        {"currency": "USD"},
        {"unit": "100 KG"},
        {"market_name": "New market"},
        {"published_at": datetime(2027, 1, 2, tzinfo=UTC)},
        {"quality_flags": "duplicate_conflict"},
        {"reference_period_end": datetime(2027, 2, 2, tzinfo=UTC)},
        {"price": float("inf")},
    ],
)
def test_reject_ambiguous_or_unavailable_training_data(tmp_path, change):
    folder, digest = vintage(tmp_path, "2026-12-01", history(), **change)
    with pytest.raises(ValueError):
        pilot.update(tmp_path / "ledger", folder, digest, [SID])
    assert not (tmp_path / "ledger").exists()


def test_explicit_hash_target_and_key_guard(tmp_path):
    ledger = tmp_path / "ledger"
    folder, digest = vintage(tmp_path, "2026-12-01", history() | {"2027-01": 999})
    with pytest.raises(ValueError, match="hash"):
        pilot.update(ledger, folder, "0" * 64, [SID])
    with pytest.raises(ValueError, match="target"):
        pilot.update(ledger, folder, digest, [SID])
    with pytest.raises(ValueError, match="duplicate IDs"):
        pilot.update(ledger, folder, digest, [SID, SID])
    with pytest.raises(ValueError, match="timestamp"):
        pilot.update(ledger, *vintage(tmp_path, "2026-12-13", history()), [SID])
    assert not ledger.exists()


def test_release_only_after_twelve_target_months_and_preserve_first_value(tmp_path):
    ledger = tmp_path / "ledger"
    for i in range(12):
        Clock.current = datetime(2026, i + 1, 12, tzinfo=UTC)
        stamp = Clock.current.date().isoformat()
        pilot.update(ledger, *vintage(tmp_path, stamp, history()), [SID])
    Clock.current = datetime(2027, 3, 1, tzinfo=UTC)
    earlier = {f"2026-{i:02}": 194 for i in range(2, 13)}
    pilot.update(ledger, *vintage(tmp_path, "2027-02-01", earlier))
    assert pilot.summary(ledger)["performance"] is None
    pilot.update(ledger, *vintage(tmp_path, "2027-02-20", dict.fromkeys([*earlier, "2027-01"], 97)))
    result = pilot.summary(ledger)
    assert result["revised"] == 11 and result["matured_months"] == 12
    assert result["performance"]["median3"] == pytest.approx(11 * math.log(2) / 12)
