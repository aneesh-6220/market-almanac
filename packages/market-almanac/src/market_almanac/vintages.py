"""List country price snapshots or compare two local editions, including revised calendar returns."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_almanac.data.identity import SERIES_IDENTITY_FIELDS, series_id
from market_almanac.globaldata.partitions import PartitionManifest, PartitionStore
from market_almanac.globaldata.prices import valid_mask
from market_almanac.refresh import local, revisions

KEY = ["series_id", "period"]


def _describe(m: PartitionManifest) -> dict[str, Any]:
    fields = (
        "snapshot_id",
        "created_at",
        "retrieved_at_min",
        "retrieved_at_max",
        "schema_version",
        "country_iso3",
        "parent_snapshot_id",
        "file_sha256",
        "row_count",
    )
    return {k: getattr(m, k) for k in fields}


def editions(root: Path, country: str) -> list[dict[str, Any]]:
    """Manifest inventory. File hashes are checked at comparison time."""
    store = PartitionStore(local(root).lake_dir, "live")
    return [_describe(m) for m in store.list_snapshots("prices", country)]


def _read(root: Path, country: str, sid: str) -> tuple[PartitionManifest, pd.DataFrame]:
    store = PartitionStore(local(root).lake_dir, "live")
    m = store.get("prices", country, sid)
    if (m.dataset, m.mode, m.country_iso3) != ("prices", "live", country):
        raise ValueError("edition identity disagrees with the requested partition")
    data = store.read("prices", country, sid, verify=True)
    if len(data) != m.row_count or not data.country_iso3.eq(country).all():
        raise ValueError("edition contents disagree with manifest")
    return m, data


def _values(df: pd.DataFrame) -> pd.DataFrame:
    """Match Studio by dropping every duplicate month, including ties."""
    if not df.period.eq(df.period.dt.to_period("M").dt.to_timestamp()).all():
        raise ValueError("expected calendar month starts")
    identities = df[["series_id", *SERIES_IDENTITY_FIELDS]].drop_duplicates()
    if any(series_id(**row) != row["series_id"] for row in identities.to_dict("records")):
        raise ValueError("incompatible series identity")
    valid = valid_mask(df.quality_flags, df.price) & np.isfinite(df.price)
    levels = df.loc[valid & ~df.duplicated(KEY, keep=False), [*KEY, "price"]]
    indexed = levels.set_index(KEY)
    for k in (1, 12):
        lagged = levels.assign(period=levels.period + pd.DateOffset(months=k)).set_index(KEY)
        indexed[f"pct_{k}m"] = 100 * (indexed.price / lagged.price - 1)
    return indexed


def impacts(old: pd.DataFrame, new: pd.DataFrame) -> dict[str, Any]:
    """Source changes plus derived differences, including the months after a revised denominator."""
    delta = revisions(old, new)
    counts: Counter[str] = Counter()
    for series in delta.values():
        counts.update({category: len(months) for category, months in series.items()})
    a, b = _values(old), _values(new)
    table = a.add_suffix("_old").join(b.add_suffix("_new"), how="outer")
    affected = pd.Series(False, index=table.index)
    for field in a.columns:
        before, after = table[field + "_old"], table[field + "_new"]
        affected |= before.ne(after) & (before.notna() | after.notna())
    changes = table.loc[affected].sort_index().reset_index()
    changes["period"] = changes.period.dt.strftime("%Y-%m")
    metadata = {}
    for name, frame, values in [("old", old, a), ("new", new, b)]:
        pub = frame.published_at.dropna()
        metadata[name] = dict(
            rows=len(frame),
            usable_months=len(values),
            monthly_pairs=int(values.pct_1m.count()),
            known_publication_rows=len(pub),
            published_min=None if pub.empty else pub.min().isoformat(),
            published_max=None if pub.empty else pub.max().isoformat(),
        )
    diagnostics = {}
    for horizon in (1, 12):
        before, after = table[f"pct_{horizon}m_old"], table[f"pct_{horizon}m_new"]
        shared = before.notna() & after.notna()
        diagnostics[f"pct_{horizon}m"] = dict(
            common_pairs=int(shared.sum()),
            gained_pairs=int((before.isna() & after.notna()).sum()),
            lost_pairs=int((before.notna() & after.isna()).sum()),
            changed_on_common=int((shared & before.ne(after)).sum()),
            strict_sign_flips=int(((before.gt(0) & after.lt(0)) | (before.lt(0) & after.gt(0))).sum()),
        )
    return dict(
        source_changes=delta,
        impact_summary=diagnostics,
        source_counts=dict(counts),
        coverage=metadata,
        changed_calculations=json.loads(changes.to_json(orient="records", double_precision=15)),
    )


def compare(root: Path, country: str, old: str, new: str, *, new_root: Path | None = None) -> dict[str, Any]:
    left, a = _read(root, country, old)
    right, b = _read(new_root or root, country, new)
    if old == new or datetime.fromisoformat(left.created_at) >= datetime.fromisoformat(right.created_at):
        raise ValueError("select distinct editions in increasing archive creation order")
    return dict(
        source="Market Almanac price archives",
        previous=_describe(left),
        current=_describe(right),
        schema_changed=left.schema_version != right.schema_version,
        **impacts(a, b),
    )


def demo() -> dict[str, Any]:
    identity = dict(
        provider="synthetic",
        country_iso3="TST",
        market_code="1",
        commodity_code="A",
        unit="kg",
        price_type="Retail",
        price_flag="actual",
        currency="XXX",
    )
    df = pd.DataFrame({"period": pd.date_range("2020-01-01", periods=15, freq="MS"), "price": [100.0] * 15}).assign(
        **identity, series_id=series_id(**identity), quality_flags="", published_at=pd.NaT, market_name="A"
    )
    a, b = df.drop([4, 14]), df.drop([8])
    b.loc[1, "price"] = 125.0
    b.loc[3, "market_name"] = "B"
    return dict(source="Synthetic demonstration only", **impacts(a, b))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--new-data", type=Path)
    parser.add_argument("--country", help="ISO3 code")
    parser.add_argument("--old", help="earlier snapshot ID")
    parser.add_argument("--new", help="later snapshot ID")
    args = parser.parse_args()
    result: Any
    if args.demo:
        if args.country or args.old or args.new or args.new_data:
            parser.error("run the synthetic demonstration separately")
        result = demo()
    elif not args.country:
        parser.error("supply --country or --demo")
    elif args.old and args.new:
        result = compare(args.data, args.country, args.old, args.new, new_root=args.new_data)
    elif args.old or args.new or args.new_data:
        parser.error("supply both --old and --new to compare editions")
    else:
        result = editions(args.data, args.country)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
