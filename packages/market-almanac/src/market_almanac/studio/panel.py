"""Verified, bounded local Studio input and calendar construction."""

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from market_almanac.workbench.spec import ResearchSpec

from .schema import Dataset

ROOT = Path("apps/web/public/studio")
INDEX = "84dcf683bbca270429b01b5af4ac53cb8049470d525a20d9f3d456bf4099f098"
GROUP = ["country", "unit", "currency", "type", "flag"]
Record = dict[str, Any]


def read(path: Path, digest: str) -> Record:
    if path.stat().st_size > 16_000_000:
        raise ValueError("Studio partition exceeds limit")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Edition hash mismatch for {path.name}")
    return json.loads(raw)


def discover(root: Path = ROOT) -> Record:
    return read(root / "index.json", INDEX)


def country(iso: str, root: Path = ROOT) -> Record:
    pin = discover(root)["countries"].get(iso)
    if not pin:
        raise ValueError(f"No Studio observations in {iso}")
    return read(root / f"{iso}.json", pin["sha256"])


def changes(values: pd.Series, breaks: list[str]) -> pd.Series:
    if (values.dropna() <= 0).any() or not np.isfinite(values.dropna()).all():
        raise ValueError("Invalid logarithm input")
    return np.log(values).diff().mask(values.index.isin(breaks))


def controls(d: Dataset, source: Record, months: pd.Index) -> pd.DataFrame:
    frame = pd.DataFrame(index=months)
    world = "world_maize" if d.commodity == "Maize" else "world_rice"
    for key in d.indicators:
        c = source.get(world if key == "world" else key, {})
        if key == "fx" and c and c["unit"] != "domestic currency per USD":
            raise ValueError("Wrong FX direction")
        frame[key] = pd.Series(c.get("values", {}), dtype=float).reindex(months)
        frame["dlog_" + key] = changes(frame[key], c.get("breaks", []))
    if d.exposure in d.indicators:
        for lag in d.lags:
            frame[f"lag_{lag}"] = frame["dlog_" + d.exposure].shift(lag)
    return frame


def transform(price: pd.Series) -> pd.DataFrame:
    frame = price.to_frame("price")
    frame["dlog"] = changes(price, [])
    frame["log_price"] = np.log(price)
    frame["pct"] = 100 * (price / price.shift() - 1)
    frame["yoy"] = 100 * (price / price.shift(12) - 1)
    frame["index100"] = 100 * price / price.dropna().iloc[0]
    frame["ma3"] = price.rolling(3).mean()
    frame["sd12"] = frame.dlog.rolling(12).std()
    return frame


def build(spec: ResearchSpec, root: Path = ROOT) -> tuple[pd.DataFrame, pd.DataFrame, Record]:
    spec = ResearchSpec.model_validate(spec.model_dump())
    d, p = spec.dataset, spec.population
    if d is None or discover(root)["release"] != d.release:
        raise ValueError("Studio dataset and matching release required")
    months = pd.Index(pd.period_range(d.start, d.end, freq="M").astype(str), name="month")
    frames: list[pd.DataFrame] = []
    decisions = []
    lineage = {}
    ids: set[str] = set()
    for iso in p.countries:
        source = country(iso, root)
        context = controls(d, source["context"], months)
        lineage[iso] = {k: {a: b for a, b in v.items() if a != "values"} for k, v in source["context"].items()}
        for s in source["series"]:
            if s["commodity"] != d.commodity or s["type"] != p.price_types[0]:
                continue
            sid = s["id"]
            if sid in ids:
                raise ValueError(f"Duplicate series {sid}")
            ids.add(sid)
            x = pd.Series(s["prices"], dtype=float).reindex(months)
            n = x.count()
            reason = next(
                (
                    label
                    for reject, label in [
                        (d.series and sid not in d.series, "outside selection"),
                        (d.unit and d.unit != s["unit"], "unit"),
                        (d.currency and d.currency != s["currency"], "currency"),
                        (d.flag and d.flag != s["flag"], "source flag"),
                        (p.require_coordinates and None in (s["lat"], s["lon"]), "coordinates"),
                        (n < p.min_observations, "short history"),
                        (n / len(x) < p.min_coverage, "low coverage"),
                        (d.balanced and n != len(x), "unbalanced"),
                    ]
                    if reject
                ),
                "",
            )
            meta = {k: v for k, v in s.items() if k not in ("prices", "excluded", "refs")}
            decisions.append(
                dict(
                    **meta,
                    country=iso,
                    n=n,
                    coverage=n / len(x),
                    rejected=reason,
                    references=" ".join(s["refs"]),
                    quality=json.dumps({m: r for m, r in s["excluded"].items() if m in months}),
                )
            )
            if reason:
                continue
            if (len(frames) + 1) * len(x) > 420_000:
                raise ValueError("Local limit 420,000 panel rows")
            f = pd.concat([transform(x), context], axis=1).assign(**meta, country=iso)
            f["reason"] = [s["excluded"].get(m, "missing or invalid") if pd.isna(v) else "" for m, v in x.items()]
            if "cpi" in context:
                f["relative"] = f.dlog - f.dlog_cpi
            frames.append(f.reset_index())
    if set(d.series) - ids:
        raise ValueError("Unknown or incompatible series selection")
    if not frames:
        raise ValueError("No eligible series. Check window, coverage, units and source filters.")
    panel = pd.concat(frames, ignore_index=True)
    if panel.duplicated([*GROUP, "code", "month"]).any():
        raise ValueError("Repeated market in a compatible group")
    return panel, pd.DataFrame(decisions), lineage
