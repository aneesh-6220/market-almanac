"""Offline prospective pilot. One content-linked JSON batch per issue or scoring vintage."""

import argparse
import hashlib
import io
import json
import math
import os
import subprocess
import tempfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import fmean, median
from typing import Any

import pyarrow.parquet as pq

from market_almanac.data import identity

Record = dict[str, Any]
MODELS = ("median3", "no_change", "seasonal")
MIN_MONTHS = 12
FIELDS = (*identity.SERIES_IDENTITY_FIELDS, "market_name", "commodity_name", "lat", "lon")


def _month(stamp: datetime, offset: int = 0) -> str:
    year, m = divmod(stamp.year * 12 + stamp.month - 1 + offset, 12)
    return f"{year:04d}-{m + 1:02d}"


def _encode(obj: Any) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _revision() -> str:
    # Refuse untracked or edited algorithms. No need to stage unrelated work.
    def git(*args: str) -> str:
        return subprocess.check_output(["git", *args], cwd=Path(__file__).parent, text=True).strip()

    revision = git("rev-parse", "HEAD")
    root = Path(git("rev-parse", "--show-toplevel"))
    for path in (Path(__file__), Path(identity.__file__)):
        if git("hash-object", str(path)) != git("rev-parse", f"{revision}:{path.relative_to(root)}"):
            raise ValueError("commit the algorithm before issuing or scoring")
    return revision


def read(ledger: Path, anchor: str | None = None) -> list[Record]:
    """Verify the whole chain and optionally require a previously published prefix."""
    batches = []
    head = None
    for n, file in enumerate(sorted(ledger.glob("*.json")), 1):
        raw = file.read_bytes()
        batch = json.loads(raw)
        digest = batch.pop("sha256")
        if (
            file.name != f"{n:08d}.json"
            or batch["previous"] != head
            or batch["version"] != 1
            or digest != _digest(_encode(batch))
        ):
            raise ValueError(f"broken ledger at {file}")
        head = digest
        batch["sha256"] = digest
        batches.append(batch)
    if anchor and anchor not in {b["sha256"] for b in batches}:
        raise ValueError("published anchor not found")
    return batches


def _append(ledger: Path, batches: list[Record], batch: Record) -> None:
    ledger.mkdir(parents=True, exist_ok=True)
    batch.update(version=1, previous=batches[-1]["sha256"] if batches else None)
    batch["sha256"] = _digest(_encode(batch))
    # Hard linking a fully written file gives atomic create-if-absent, including concurrent writers.
    with tempfile.NamedTemporaryFile(dir=ledger) as tmp:
        tmp.write(_encode(batch))
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, ledger / f"{len(batches) + 1:08d}.json")


def _snapshot(folder: Path, expected: str, now: datetime) -> tuple[Record, bytes]:
    raw = (folder / "manifest.json").read_bytes()
    meta = json.loads(raw)
    raw_prices = (folder / "data.parquet").read_bytes()
    digest = _digest(raw_prices)
    retrieved = datetime.fromisoformat(meta["retrieved_at_max"])
    if (
        digest != expected
        or digest != meta["file_sha256"]
        or folder.name != meta["snapshot_id"]
        or meta["dataset"] != "prices"
        or meta["mode"] != "live"
        or meta["provider"] != "hdx_hapi"
        or not retrieved <= datetime.fromisoformat(meta["created_at"]) <= now
    ):
        raise ValueError("wrong snapshot, hash, provider or timestamp")
    return dict(
        country=meta["country_iso3"],
        snapshot_id=folder.name,
        sha256=digest,
        manifest_sha256=_digest(raw),
        retrieved_at=retrieved.astimezone(UTC).isoformat(),
    ), raw_prices


def _price(rows: list[Record], key: Record, retrieved: datetime) -> tuple[float | None, str]:
    if len(rows) != 1:
        return None, "absent" if not rows else "duplicate"
    row = rows[0]
    if any(row[k] != value for k, value in key.items()) or identity.series_id(**row) != row["series_id"]:
        return None, "identity_change"
    if row["quality_flags"] or not row["price"] or not math.isfinite(row["price"]) or row["price"] <= 0:
        return None, "quality"
    if (
        not row["reference_period_start"]
        or not row["reference_period_end"]
        or _month(row["reference_period_start"].astimezone(UTC)) != _month(row["period"])
        or row["reference_period_start"] > row["reference_period_end"]
        or not row["retrieved_at"]
        or not row["reference_period_end"] <= row["retrieved_at"] <= retrieved
        or (row["published_at"] and row["published_at"] > row["retrieved_at"])
    ):
        return None, "unavailable"
    return row["price"], "observed"


def _forecast(sid: str, history: dict[str, list[Record]], now: datetime, source: Record) -> Record:
    target = _month(now, 1)
    if any(m >= target for m in history):
        raise ValueError("target or later record already present")
    months = [_month(now, i) for i in range(-13, -1)]
    if not history.get(months[-1]):
        raise ValueError(f"{sid}: insufficient history")
    key = {k: history[months[-1]][0][k] for k in FIELDS}
    if (
        key["country_iso3"] != source["country"]
        or key["provider"] != "hdx_hapi"
        or key["price_flag"] != "actual"
        or key["price_type"] != "Retail"
        or not all(key[k] for k in identity.SERIES_IDENTITY_FIELDS)
    ):
        raise ValueError("requires identified WFP retail actuals")
    prices = {}
    for month in months:
        value, reason = _price(history.get(month, []), key, datetime.fromisoformat(source["retrieved_at"]))
        if value is None:
            raise ValueError(f"{sid} {month}: {reason}")
        prices[month] = value
    return dict(
        id=_digest(_encode(["pilot-v1", sid, target])),
        series_id=sid,
        identity=key,
        origin=_month(now),
        target=target,
        horizon_months=1,
        training_start=months[0],
        cutoff=months[-1],
        median3=median([prices[m] for m in months[-3:]]),
        no_change=prices[months[-1]],
        seasonal=prices[_month(now, -11)],
    )


def update(
    ledger: Path, folder: Path, sha256: str, series: list[str] | None = None, anchor: str | None = None
) -> Record:
    """Supply series to issue, otherwise score every due forecast from this country."""
    batches = read(ledger, anchor)
    now = datetime.now(UTC)
    if batches and datetime.fromisoformat(batches[-1]["created_at"]) > now:
        raise ValueError("clock moved backwards")
    source, raw_prices = _snapshot(folder, sha256, now)
    retrieved = datetime.fromisoformat(source["retrieved_at"])
    forecasts = {f["id"]: f for b in batches if b["action"] == "issue" for f in b["records"]}
    due = [
        f
        for f in forecasts.values()
        if f["identity"]["country_iso3"] == source["country"] and f["target"] < _month(retrieved)
    ]
    ids = series if series is not None else sorted({f["series_id"] for f in due})
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("empty cohort, duplicate IDs or no mature targets")
    table = pq.read_table(io.BytesIO(raw_prices), filters=[("series_id", "in", ids)], use_threads=False)
    history: dict[str, dict[str, list[Record]]] = defaultdict(lambda: defaultdict(list))
    for row in table.to_pylist():
        history[row["series_id"]][_month(row["period"])].append(row)
    batch: Record = dict(source=source, revision=_revision(), configuration="pilot-v1")
    if series is not None:
        records = [_forecast(sid, history[sid], now, source) for sid in sorted(ids)]
        if any(f["id"] in forecasts for f in records):
            raise ValueError("forecast already issued")
        batch.update(
            action="issue",
            records=records,
            availability="Actuals retrieved by issuance through origin minus two months",
        )
    else:
        scores = [b for b in batches if b["action"] == "score" and b["source"]["country"] == source["country"]]
        if scores and datetime.fromisoformat(scores[-1]["source"]["retrieved_at"]) >= retrieved:
            raise ValueError("requires a strictly newer scoring vintage")
        seen = {r["id"] for b in scores for r in b["records"] if r["actual"] is not None}
        records = []
        for f in due:
            value, reason = _price(history[f["series_id"]][f["target"]], f["identity"], retrieved)
            errors = None if value is None else {k: abs(math.log(f[k]) - math.log(value)) for k in MODELS}
            kind = "missing" if value is None else ("subsequent" if f["id"] in seen else "first")
            records.append(dict(id=f["id"], actual=value, reason=reason, kind=kind, absolute_log_error=errors))
        batch.update(action="score", records=records)
    finished = datetime.now(UTC)
    if _month(finished) != _month(now):
        raise ValueError("UTC month rolled over, restart")
    batch["created_at"] = finished.isoformat()
    _append(ledger, batches, batch)
    return batch


def summary(ledger: Path, anchor: str | None = None) -> Record:
    batches = read(ledger, anchor)
    events: dict[str, list[Record]] = defaultdict(list)
    for batch in batches:
        if batch["action"] == "score":
            for record in batch["records"]:
                events[record["id"]].append(record)
    forecasts = []
    by_month: dict[str, list[Record]] = defaultdict(list)
    missing = revised = 0
    for b in batches:
        if b["action"] != "issue":
            continue
        for f in b["records"]:
            scores = events[f["id"]]
            valid = [s for s in scores if s["actual"] is not None]
            status = "pending"
            if valid:
                by_month[f["target"]].append(valid[0]["absolute_log_error"])
                changed = any(s["actual"] != valid[0]["actual"] for s in valid)
                revised += changed
                status = "revised" if changed else "matured"
            elif scores:
                missing += 1
                status = "missing"
            forecasts.append(
                {k: f[k] for k in ("id", "series_id", "origin", "target", *MODELS)}
                | dict(
                    country=b["source"]["country"],
                    currency=f["identity"]["currency"],
                    unit=f["identity"]["unit"],
                    status=status,
                )
            )
    performance = None
    if len(by_month) >= MIN_MONTHS:
        performance = {k: fmean(fmean(e[k] for e in group) for group in by_month.values()) for k in MODELS}
    matured = sum(map(len, by_month.values()))
    return dict(
        version=1,
        head=batches[-1]["sha256"] if batches else None,
        issued=len(forecasts),
        matured=matured,
        pending=len(forecasts) - matured - missing,
        missing=missing,
        revised=revised,
        matured_months=len(by_month),
        minimum_months=MIN_MONTHS,
        performance=performance,
        forecasts=forecasts,
    )


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    for name in ("issue", "score", "summary"):
        sub = commands.add_parser(name)
        sub.add_argument("ledger", type=Path)
        sub.add_argument("--anchor", help="require a previously published ledger digest")
        if name != "summary":
            sub.add_argument("folder", type=Path, help="immutable WFP partition directory")
            sub.add_argument("--sha256", required=True)
        if name == "issue":
            sub.add_argument("--series", required=True, nargs="+")
    args = cli.parse_args()
    if args.action == "summary":
        result = summary(args.ledger, args.anchor)
    else:
        result = update(args.ledger, args.folder, args.sha256, getattr(args, "series", None), args.anchor)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
