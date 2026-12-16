"""Read-only, source-based replay of the pilot-v1 ledger. No clock override or scoring side effects."""

import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from market_almanac.data.identity import series_id

from .population import digest
from .prospective import read


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def month(instant):
    return pd.Period(instant.astimezone(UTC).strftime("%Y-%m"), freq="M")


def observation(rows, identity, retrieved):
    if len(rows) != 1:
        return None
    row = rows[0]
    price = row["price"]
    start, end = row["reference_period_start"], row["reference_period_end"]
    if (
        not price
        or price <= 0
        or not math.isfinite(price)
        or row["quality_flags"]
        or any(row[key] != val for key, val in identity.items())
        or series_id(**row) != row["series_id"]
        or not start
        or not end
        or month(start) != pd.Period(row["period"], freq="M")
        or not row["retrieved_at"]
        or not start <= end <= row["retrieved_at"] <= retrieved
        or (row["published_at"] and row["published_at"] > row["retrieved_at"])
    ):
        return None
    return price


def audit(data: Path, ledger: Path, anchor: str):
    """Verify the chain and replay issuance, eligibility, revisions and score arithmetic from each source."""
    require(re.fullmatch("[0-9a-f]{64}", anchor), "published anchor required")
    batches = read(ledger, anchor)
    forecasts: dict[str, dict] = {}
    seen: set[str] = set()
    last: dict[str, datetime] = {}
    previous = datetime.min.replace(tzinfo=UTC)
    events = 0
    for batch in batches:
        source = batch["source"]
        country = source["country"]
        snapshot = source["snapshot_id"]
        require(re.fullmatch("[A-Z]{3}", country) and re.fullmatch("[A-Za-z0-9_-]+", snapshot), "invalid partition")
        folder = data / "lake/live/partitions/prices" / country / snapshot
        file = folder / "data.parquet"
        manifest = folder / "manifest.json"
        meta = json.loads(manifest.read_text())
        require(
            digest(file) == source["sha256"] == meta["file_sha256"]
            and digest(manifest) == source["manifest_sha256"]
            and meta["snapshot_id"] == snapshot
            and meta["country_iso3"] == country
            and meta["dataset"] == "prices"
            and meta["mode"] == "live"
            and meta["provider"] == "hdx_hapi",
            "snapshot mismatch",
        )
        stamp = datetime.fromisoformat(batch["created_at"])
        retrieved = datetime.fromisoformat(source["retrieved_at"])
        require(
            previous <= stamp <= datetime.now(UTC)
            and retrieved == datetime.fromisoformat(meta["retrieved_at_max"])
            and retrieved <= datetime.fromisoformat(meta["created_at"]) <= stamp,
            "invalid timing",
        )
        previous = stamp
        records = batch["records"]
        require(
            batch["configuration"] == "pilot-v1" and records and len({r["id"] for r in records}) == len(records),
            "duplicate or invalid records",
        )
        ids = (
            {r["series_id"] for r in records}
            if batch["action"] == "issue"
            else {f["series_id"] for f in forecasts.values() if f["identity"]["country_iso3"] == country}
        )
        rows: dict[tuple, list] = defaultdict(list)
        for row in pq.read_table(file, filters=[("series_id", "in", sorted(ids))]).to_pylist():
            rows[row["series_id"], pd.Period(row["period"], freq="M")].append(row)
        if batch["action"] == "issue":
            origin = month(stamp)
            require(all(m <= origin for _, m in rows), "target already available")
            for f in records:
                sid = f["series_id"]
                key = f["identity"]
                expected = hashlib.sha256((f'["pilot-v1","{sid}","{origin + 1}"]\n').encode()).hexdigest()
                require(
                    f["id"] == expected
                    and expected not in forecasts
                    and f["horizon_months"] == 1
                    and f["origin"] == str(origin)
                    and f["target"] == str(origin + 1)
                    and f["training_start"] == str(origin - 13)
                    and f["cutoff"] == str(origin - 2)
                    and series_id(**key) == sid
                    and key["country_iso3"] == country
                    and key["provider"] == "hdx_hapi"
                    and key["price_type"] == "Retail"
                    and key["price_flag"] == "actual"
                    and {"lat", "lon", "market_name", "commodity_name"} <= key.keys(),
                    "invalid issuance",
                )
                history = [observation(rows[sid, origin - j], key, retrieved) for j in range(2, 14)]
                require(
                    None not in history
                    and f["no_change"] == history[0]
                    and f["seasonal"] == history[9]
                    and f["median3"] == sorted(history[:3])[1],
                    "forecast mismatch",
                )
                forecasts[expected] = f
        else:
            due = {
                key
                for key, f in forecasts.items()
                if f["identity"]["country_iso3"] == country and f["target"] < str(month(retrieved))
            }
            require(
                batch["action"] == "score"
                and (country not in last or last[country] < retrieved)
                and due == {r["id"] for r in records},
                "incomplete or premature scoring",
            )
            last[country] = retrieved
            for score in records:
                f = forecasts[score["id"]]
                actual = observation(rows[f["series_id"], pd.Period(f["target"], freq="M")], f["identity"], retrieved)
                events += 1
                require(score["actual"] == actual, "observation mismatch")
                if actual is None:
                    require(score["absolute_log_error"] is None and score["kind"] == "missing", "invalid missing score")
                    continue
                require(
                    score["kind"] == ("subsequent" if score["id"] in seen else "first")
                    and all(
                        math.isclose(abs(math.log(f[k] / actual)), score["absolute_log_error"][k], abs_tol=1e-12)
                        for k in ("median3", "seasonal", "no_change")
                    ),
                    "score mismatch",
                )
                seen.add(score["id"])
    return dict(issued=len(forecasts), mature=len(seen), score_events=events, head=batches[-1]["sha256"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data"))
    cli.add_argument("--ledger", type=Path, default=Path("docs/benchmark/ledger"))
    cli.add_argument("--anchor", required=True)
    args = cli.parse_args()
    print(json.dumps(audit(args.data, args.ledger, args.anchor)))
