"""Independent recalculation for the archived Jan 2023–Jun 2026 benchmark.

No project imports. Read source Parquet directly, use calendar-month dictionaries,
and solve penalized least squares as an augmented rectangular system. The roster
is an input. Reconstruct the observed support on this fixed pair of snapshots.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

CPI_SHA = {
    "0cb72f88321ecf9dd7ebeefbe063790cd389777c21ec27a2772319f1335ea825",
    "9843f66bad693688d405e9c1840aab80e1684e6b67d9ce108e0237be3a065d12",
}
PINS = Path(__file__).resolve().parents[1] / "packages/market-almanac/src/market_almanac/benchmark/pins.json"
TARGETS = range(72, 114)  # January 2017 = 0
MODELS = ("no_change", "history", "economic")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def check(actual: float, reported: str | float, label: str) -> None:
    if not math.isfinite(actual) or not math.isclose(actual, float(reported), abs_tol=1e-10, rel_tol=1e-9):
        raise ValueError(f"{label}: reconstructed {actual!r}, reported {reported!r}")


def index(date: datetime) -> int:
    return (date.year - 2017) * 12 + date.month - 1


def month(u: int) -> datetime:
    return datetime(2017 + u // 12, u % 12 + 1, 1, tzinfo=UTC)


def inflation(data: Path) -> dict[str, dict[int, float]]:
    path = data / "context/live/20261120T134942_14798b/observations.parquet"
    require(hashlib.sha256(path.read_bytes()).hexdigest() in CPI_SHA, "Unexpected economic snapshot")
    levels: dict[str, dict[int, tuple[str, float]]] = defaultdict(dict)
    cols = ["series_key", "period", "value", "reference_period"]
    for row in pq.read_table(path, columns=cols).to_pylist():
        if not row["series_key"].startswith("imf.cpi_headline."):
            continue
        c = row["series_key"].split(".")[-1]
        u = index(row["period"])
        if u >= 0 and row["value"] > 0 and row["reference_period"]:
            require(u not in levels[c], f"Duplicate CPI {c} {u}")
            levels[c][u] = (row["reference_period"], row["value"])
    growth: dict[str, dict[int, float]] = defaultdict(dict)
    for c, observations in levels.items():
        for u, (base, value) in observations.items():
            if all(k in observations and observations[k][0] == base for k in range(u - 3, u)):
                growth[c][u + 3] = math.log(value / observations[u - 3][1])
    return growth


def market_prices(data: Path, roster: dict[str, dict]) -> dict[str, dict[int, float]]:
    prices: dict[str, dict[int, float]] = defaultdict(dict)
    pins = json.loads(PINS.read_text())
    for country in sorted({row["country"] for row in roster.values()}):
        selected = [sid for sid, row in roster.items() if row["country"] == country]
        (key,) = [k for k in pins if k.startswith(f"lake/live/partitions/prices/{country}/")]
        path = data / key
        require(hashlib.sha256(path.read_bytes()).hexdigest() == pins[key], f"{country} hash")
        cols = [
            "series_id",
            "period",
            "country_iso3",
            "commodity_name",
            "currency",
            "market_code",
            "unit",
            "price_type",
            "price_flag",
            "quality_flags",
            "price",
            "market_name",
            "lat",
            "lon",
            "reference_period_end",
        ]
        rows = pq.read_table(path, columns=cols, filters=[("series_id", "in", selected)]).to_pylist()
        for row in rows:
            sid = row["series_id"]
            u = index(row["period"])
            if not 0 <= u <= max(TARGETS):
                continue
            r = roster[sid]
            require(
                (
                    row["country_iso3"],
                    row["commodity_name"],
                    row["currency"],
                    row["market_code"],
                    row["unit"],
                    row["price_type"],
                )
                == (r["country"], r["commodity"], r["currency"], r["market_code"], "KG", "Retail"),
                f"Unexpected price identity for {sid}",
            )
            if (
                row["price_flag"] != "actual"
                or row["quality_flags"]
                or not row["price"]
                or not math.isfinite(row["price"])
                or row["price"] <= 0
                or row["market_name"] != r["market_name"]
                or row["lat"] != float(r["lat"])
                or row["lon"] != float(r["lon"])
                or not row["reference_period_end"]
                or row["reference_period_end"] >= month(u + 2)
            ):
                continue
            require(u not in prices[sid], f"Duplicate price {sid} {u}")
            prices[sid][u] = row["price"]
        for sid in selected:
            require(sum(u < 71 for u in prices[sid]) == int(roster[sid]["months"]), f"Training price count {sid}")
    return prices


def clip(value: float) -> float:
    return max(-0.3, min(0.3, value))


def design(p: dict[int, float], cpi: dict[int, float] | None) -> dict[int, list[float]]:
    rows = {}
    for u in range(5, TARGETS.stop):
        if not all(u - k in p for k in (2, 3, 5)):
            continue
        angle = math.tau * (u % 12) / 12
        row = [
            1.0,
            clip(math.log(p[u - 2] / p[u - 3])) * 10,
            clip(math.log(p[u - 2] / p[u - 5])) * 10,
            math.sin(angle),
            math.cos(angle),
        ]
        if cpi is not None:
            if u not in cpi:
                continue
            row.append(clip(cpi[u]) * 10)
        rows[u] = row
    return rows


def refit(features: dict[int, list[float]], p: dict[int, float], target: int, penalty: float) -> float:
    mature = [u for u in features if u <= target - 2 and u in p]
    require(len(mature) >= 18, f"Insufficient mature pairs at {target}")
    width = len(features[target])
    x = np.vstack([np.asarray([features[u] for u in mature]), math.sqrt(penalty) * np.eye(width)])
    y = np.asarray([clip(math.log(p[u] / p[u - 2])) for u in mature] + [0.0] * width)
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    require(rank == width, f"Ambiguous fit at {target}")
    return p[target - 2] * math.exp(clip(float(beta @ features[target])))


def select_alpha(
    features: dict[int, list[float]], prices: dict[int, float], target: int, cache: dict[int, list[float]]
) -> int:
    """Reconstruct expanding validation with a fresh two-month embargo at every pseudo-origin."""
    penalties = [100, 10, 1]
    cases = [u for u in features if u in prices and u <= target - 2]
    validation = [u for u in cases if sum(k <= u - 2 for k in cases) >= 18][-8:]
    if len(validation) < 4:
        return 10
    for u in validation:
        if u not in cache:
            cache[u] = [abs(math.log(refit(features, prices, u, a) / prices[u])) for a in penalties]
    losses = [math.fsum(cache[u][j] for u in validation) for j in range(len(penalties))]
    return penalties[losses.index(min(losses))]


def audit(data: Path, out: Path) -> dict:
    with (out / "roster.csv").open(encoding="utf-8") as stream:
        eligible = [r for r in csv.DictReader(stream) if r["reason"] == "eligible"]
    roster = {r["series_id"]: r for r in eligible}
    require(len(roster) == len(eligible) and bool(roster), "Empty or duplicate roster")
    remaining = {(sid, month(u).strftime("%Y-%m")) for sid in roster for u in TARGETS}
    cpi = inflation(data)
    for sid, r in roster.items():
        require(sum(t <= 72 for t in cpi[r["country"]]) == int(r["cpi_changes"]), f"CPI count {sid}")
    prices = market_prices(data, roster)
    designs = {
        sid: {"history": design(p, None), "economic": design(p, cpi[roster[sid]["country"]])}
        for sid, p in prices.items()
    }
    counts: Counter[str] = Counter()
    reasons: Counter[str] = Counter()
    errors: dict[str, list[list[float]]] = defaultdict(list)
    validation: dict[str, dict[int, list[float]]] = defaultdict(dict)
    with gzip.open(out / "predictions.csv.gz", "rt", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            sid = row["series_id"]
            key = (sid, row["target"])
            require(key in remaining, f"Unexpected or duplicate prediction {key}")
            remaining.remove(key)
            for name in ("country", "commodity", "currency", "market_code"):
                require(row[name] == roster[sid][name], f"{key} {name}")
            t = index(datetime.strptime(row["target"], "%Y-%m"))
            p, g = prices[sid], cpi[row["country"]]
            for lag, field in enumerate(("origin", "cutoff", "cpi_cutoff"), 1):
                require(row[field] == month(t - lag).strftime("%Y-%m"), f"{key} {field}")
            train = [u for u in designs[sid]["history"] if u <= t - 2 and u in p]
            # On this release only local prices, contemporaneous and delayed CPI, and
            # the minimum mature pair count bind. The world benchmark has no holes.
            if t not in p:
                require(not row["actual"], f"{key} spurious target")
                status, reason = "missing", "unavailable_target"
            else:
                check(p[t], row["actual"], f"{key} actual")
                if not all(t - k in p for k in (2, 3, 5, 12, 14)):
                    status, reason = "withheld", "local_gap"
                elif t not in g or t - 12 not in g:
                    status, reason = "withheld", "external_gap"
                elif min(sum(u - lag in g for u in train) for lag in (0, 1, 12)) < 18:
                    status, reason = "withheld", "insufficient_fit"
                else:
                    status, reason = "scored", "matched"
            require((row["status"], row["reason"]) == (status, reason), f"{key} expected {status}, {reason}")
            counts[status] += 1
            reasons[reason] += 1
            if status != "scored":
                continue
            check(len(train), row["n_history"], f"{key} training count")
            check(sum(u in g for u in train), row["n_economic"], f"{key} CPI training count")
            check(g[t], row["cpi"], f"{key} CPI")
            check(math.log(p[t - 2] / p[t - 5]), row["growth3"], f"{key} three-month price change")
            penalty = select_alpha(designs[sid]["history"], p, t, validation[sid])
            check(penalty, row["alpha"], f"{key} penalty")
            forecasts = {"no_change": p[t - 2]}
            for name, features in designs[sid].items():
                forecasts[name] = refit(features, p, t, penalty)
            for name, pred in forecasts.items():
                check(pred, row[name], f"{key} {name}")
            errors[sid].append([math.log(forecasts[k] / p[t]) for k in MODELS])
    require(not remaining, f"Missing {len(remaining)} expected keys")
    # Give each scored series its country by commodity weight, split equally across its targets.
    cells: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for sid in errors:
        r = roster[sid]
        cells[r["country"]][r["commodity"]].append(sid)
    require(bool(cells), "Empty scored sample")
    losses, weights = [], []
    for groups in cells.values():
        for series in groups.values():
            for sid in series:
                weight = 1 / (len(cells) * len(groups) * len(series) * len(errors[sid]))
                losses.extend(errors[sid])
                weights.extend([weight] * len(errors[sid]))
    check(math.fsum(weights), 1, "Total score weight")
    matrix = np.array(losses)
    mae = np.average(abs(matrix), axis=0, weights=weights)
    rmse = np.sqrt(np.average(matrix**2, axis=0, weights=weights))
    bias = np.average(matrix, axis=0, weights=weights)
    summary = json.loads((out / "summary.json").read_text())
    require(dict(reasons) == summary["reasons"], "Reason counts")
    for status in ("missing", "scored", "withheld", "failed"):
        require(summary[status] == counts[status], f"Summary {status}")
    require(summary["scored_series"] == len(errors) and summary["scored_countries"] == len(cells), "Summary support")
    require(
        summary["scheduled"] == len(roster) * len(TARGETS) and summary["eligible"] == len(roster), "Scheduled sample"
    )
    methods = {r["name"]: r for r in summary["methods"]}
    for j, name in enumerate(MODELS):
        for k, v in {"mae": mae[j], "rmse": rmse[j], "bias": bias[j], "skill": 1 - mae[j] / mae[0]}.items():
            check(v, methods[name][k], f"{name} {k}")
    contrasts = {r["baseline"]: r for r in summary["contrasts"]}
    deltas = {}
    for j, name in enumerate(MODELS[:-1]):
        delta = float(mae[-1] - mae[j])
        check(delta, contrasts[name]["delta"], f"{name} delta")
        deltas[name] = delta
    return {
        "scheduled": len(roster) * len(TARGETS),
        "scored": len(losses),
        "withheld": counts["withheld"],
        "missing": counts["missing"],
        "countries": len(cells),
        "series": len(errors),
        "refits": 2 * len(losses),
        "mae": dict(zip(MODELS, mae.tolist(), strict=True)),
        "economic_minus_baseline": deltas,
        "scope": "Source data, cutoffs, support, penalty selection, primary refits and pooled estimates.",
        "outside_scope": "Roster selection, other models, uncertainty and prospective evidence.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("apps/web/public/benchmark"))
    args = parser.parse_args()
    print(json.dumps(audit(args.data, args.out), indent=2, allow_nan=False))
