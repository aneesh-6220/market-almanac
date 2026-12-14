"""Independent reconstruction of the v2 imported-rice study. No Studio code or static extracts."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import zipfile
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
import statsmodels
from statsmodels.regression.linear_model import OLS

# The benchmark archives contain the same Nov 2026 input files. The native context
# and redistribution Parquet encodings differ. Both hashes are pinned below.
PINS = Path(__file__).resolve().parents[1] / "packages/market-almanac/src/market_almanac/benchmark/pins.json"
NATIVE_CONTEXT = "9843f66bad693688d405e9c1840aab80e1684e6b67d9ce108e0237be3a065d12"
COUNTRIES = {"NER", "MLI", "BEN", "BFA"}
LAGS = [f"lag_{i}" for i in range(4)]
TOL = 1e-10

# Build a full calendar. A point is paired only with its exact calendar predecessor,
# including when the previous physical source row describes a much earlier month.
PANEL = """
WITH months AS (
 SELECT period FROM generate_series(date '2017-01-01',date '2026-09-01',interval 1 month) AS g(period)
), prices AS (
 SELECT country_iso3 AS iso, series_id AS id, period, price, lat, lon
 FROM raw
 WHERE commodity_name='Rice (imported)' AND commodity_code='64'
   AND unit='KG' AND currency='XOF' AND price_type='Retail' AND price_flag='actual'
   AND period IN (SELECT period FROM months)
 QUALIFY count(*) OVER (PARTITION BY series_id,period)=1
     AND price>0 AND isfinite(price)
     AND NOT regexp_matches(coalesce(quality_flags,''),'invalid_price|duplicate_conflict')
), eligible AS (
 SELECT iso,id,lat,lon FROM prices GROUP BY iso,id,lat,lon HAVING count(*) >= 90 AND count(*)/117.0 >= 0.8
), aligned AS (
 SELECT e.iso,e.id,e.lat,e.lon,m.period,p.price, ln(p.price / prev.price) AS dlog,
        w.value AS world,c.value AS cpi,f.value AS fx
 FROM eligible e CROSS JOIN months m
 LEFT JOIN prices p ON p.id=e.id AND p.period=m.period
 LEFT JOIN prices prev ON prev.id=e.id AND prev.period=m.period-interval 1 month
 LEFT JOIN economics w ON w.period=m.period AND w.series_key='wb.pink.rice_thai_5'
 LEFT JOIN economics c ON c.period=m.period AND c.series_key='imf.cpi_headline.'||e.iso
 LEFT JOIN economics f ON f.period=m.period AND f.series_key='imf.fx_period_avg.'||e.iso
)
SELECT iso,id,lat,lon,strftime(period,'%Y-%m') AS month,price,dlog,world,cpi,fx,
       ln(cpi / lag(cpi,1) OVER cal) AS dcpi,ln(fx / lag(fx,1) OVER cal) AS dfx,
       ln(world / lag(world,1) OVER cal) AS lag_0,
       ln(lag(world,1) OVER cal / lag(world,2) OVER cal) AS lag_1,
       ln(lag(world,2) OVER cal / lag(world,3) OVER cal) AS lag_2,
       ln(lag(world,3) OVER cal / lag(world,4) OVER cal) AS lag_3
FROM aligned WINDOW cal AS (PARTITION BY id ORDER BY period)
"""
MODEL = """
SELECT iso,month,median(dlog) AS outcome,avg(dlog) AS mean_change,count(dlog) AS markets,
       lag_0,lag_1,lag_2,lag_3,dcpi,dfx
FROM panel WHERE lag_0 IS NOT NULL AND lag_1 IS NOT NULL AND lag_2 IS NOT NULL AND lag_3 IS NOT NULL
GROUP BY ALL HAVING count(dlog)>=5 ORDER BY iso,month
"""


def reconstruct(data: Path) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, str]]:
    pins = json.loads(PINS.read_text())
    paths = []
    files = {}
    for iso in sorted(COUNTRIES):
        (key,) = [p for p in pins if p.startswith(f"lake/live/partitions/prices/{iso}/")]
        paths.append(str(data / key))
        files[key] = hashlib.sha256((data / key).read_bytes()).hexdigest()
        if files[key] != pins[key]:
            raise ValueError(f"{iso} input hash mismatch")
    key = "context/live/20261120T134942_14798b/observations.parquet"
    files[key] = hashlib.sha256((data / key).read_bytes()).hexdigest()
    if files[key] not in (pins[key], NATIVE_CONTEXT):
        raise ValueError("wrong context snapshot")
    with duckdb.connect(config={"threads": 1}) as db:
        db.read_parquet(paths).create_view("raw")
        db.read_parquet(str(data / key)).create_view("economics")
        db.execute("CREATE TEMP TABLE panel AS " + PANEL)
        panel = db.execute("SELECT * FROM panel").df()
        sample = db.execute(MODEL).df()
    return panel, sample, files


def payload(package: Path, name: str) -> bytes:
    if package.is_dir():
        return (package / name).read_bytes()
    with zipfile.ZipFile(package) as z:
        if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 32_000_000:
            raise ValueError(f"expected one bounded {name}")
        return z.read(name)


def compare(
    panel: pd.DataFrame, sample: pd.DataFrame, observed: pd.DataFrame, result: dict[str, Any]
) -> dict[str, Any]:
    keys = ["id", "month"]
    expected = panel.set_index(keys).sort_index()
    actual = observed.set_index(keys).sort_index()
    if not expected.index.is_unique or not actual.index.is_unique:
        raise ValueError("duplicate series-month")
    if not expected.index.equals(actual.index):
        raise ValueError("market-month roster differs")
    if not expected.iso.equals(actual.country):
        raise ValueError("country assignments differ")
    columns = ["price", "dlog", "world", "cpi", "fx", "lat", "lon", *LAGS]
    diffs = {}
    for col in columns:
        a, b = expected[col].to_numpy(dtype=float), actual[col].to_numpy(dtype=float)
        if not np.allclose(a, b, rtol=0, atol=TOL, equal_nan=True):
            raise ValueError(f"{col} values or missingness differ")
        diffs[col] = float(np.nanmax(abs(a - b)))
    models = {m["group"][:3]: m for m in result["models"]}
    counts = sample.groupby("iso").size()
    eligible = set(counts[counts >= 36].index)
    if len(models) != len(result["models"]) or set(models) != eligible:
        raise ValueError("wrong country model set")
    estimates = {}
    for iso, m in models.items():
        rows = sample[sample.iso == iso]
        x = rows.assign(intercept=1.0)[["intercept", *LAGS]]
        if m["n"] != len(rows) or rows.month.duplicated().any() or np.linalg.matrix_rank(x) != x.shape[1]:
            raise ValueError(f"{iso} estimation support differs or design is rank deficient")
        beta = OLS(rows.outcome, x, missing="raise").fit(method="qr").params
        coefficients = beta.to_dict()
        if set(coefficients) != set(m["coefficients"]):
            raise ValueError(f"{iso} coefficient labels differ")
        cumulative = float(beta[LAGS].sum())
        for k, v in [*coefficients.items(), ("cumulative", cumulative)]:
            reported = m[k] if k == "cumulative" else m["coefficients"][k]
            if not math.isclose(v, reported, rel_tol=0, abs_tol=TOL):
                raise ValueError(f"{iso} {k} differs")
        estimates[iso] = dict(n=len(rows), coefficients=coefficients, cumulative=cumulative)
    return dict(
        rows=len(panel),
        series=panel.groupby("iso").id.nunique().to_dict(),
        complete_months={c: int(counts.get(c, 0)) for c in sorted(COUNTRIES)},
        max_absolute_error=diffs,
        ols_qr=estimates,
        absolute_tolerance=TOL,
    )


def sensitivities(sample: pd.DataFrame, result: dict[str, Any]) -> dict[str, Any]:
    """Check the reported influence diagnostics and refit each study sensitivity on the reconstructed months."""
    audit = {}
    for model in result["models"]:
        iso = model["group"][:3]
        rows = sample[sample.iso == iso].assign(intercept=1.0)
        x = ["intercept", *LAGS]
        primary = OLS(rows.outcome, rows[x], missing="raise").fit(method="qr")
        influence = primary.get_influence()
        cook = influence.cooks_distance[0]
        peak = rows.month.iloc[np.argmax(cook)]
        d = model["diagnostics"]
        metrics = dict(
            max_cook=float(max(cook)),
            max_leverage=float(max(influence.hat_matrix_diag)),
            rmse=math.sqrt(primary.ssr / len(rows)),
        )
        if peak != d["influential_month"] or any(
            not math.isclose(d[k], v, abs_tol=TOL, rel_tol=0) for k, v in metrics.items()
        ):
            raise ValueError(f"{iso} influence or RMSE differs")
        i = len(rows) // 2
        complete = rows.dropna(subset=["dcpi", "dfx"])
        plans = {
            "first_half": (rows.iloc[:i], x),
            "second_half": (rows.iloc[i:], x),
            "ten_markets": (rows[rows.markets >= 10], x),
            "mean_outcome": (rows.assign(outcome=rows.mean_change), x),
            "shortest_lag_only": (rows, x[:2]),
            "drop_influential": (rows[rows.month != peak], x),
            "matched_unadjusted": (complete, x),
            "with_dlog_cpi_dlog_fx": (complete, [*x, "dcpi", "dfx"]),
        }
        variants: dict[str, dict[str, float] | None] = {}
        for name, (subset, terms) in plans.items():
            reported = model["sensitivity"][name]
            if len(subset) < max(36, 6 * len(terms)) or subset.outcome.std(ddof=0) < 1e-8:
                if "withheld" not in reported:
                    raise ValueError(f"{iso} {name} insufficient support")
                variants[name] = None
                continue
            b = OLS(subset.outcome, subset[terms], missing="raise").fit(method="qr").params
            total = float(b.filter(regex="^lag_").sum())
            if len(subset) != reported["n"] or not math.isclose(total, reported["cumulative"], rel_tol=0, abs_tol=TOL):
                raise ValueError(f"{iso} {name} sensitivity differs")
            variants[name] = dict(n=len(subset), cumulative=total)
        audit[iso] = dict(**metrics, influential_month=peak, sensitivity=variants)
    return audit


# Construct the chord between two points on the unit sphere in Cartesian coordinates.
PAIRS = """
WITH points AS (
 SELECT *,cos(radians(lat))*cos(radians(lon)) AS x,
          cos(radians(lat))*sin(radians(lon)) AS y,sin(radians(lat)) AS z FROM prices
)
SELECT p.iso,p.id AS a,q.id AS b,
  2*6371.0088*asin(sqrt((p.x-q.x)^2+(p.y-q.y)^2+(p.z-q.z)^2)/2) AS km,
  count(p.price*q.price) AS levels,median(abs(ln(p.price)-ln(q.price))) AS median_abs_log_gap,
  count(p.dlog*q.dlog) AS changes,
  CASE WHEN count(p.dlog*q.dlog)>=12 THEN corr(p.dlog,q.dlog) END AS correlation,
  count(*) FILTER(WHERE abs(p.dlog)>=0.1 AND abs(q.dlog)>=0.1) AS both_large
FROM points p JOIN points q ON p.iso=q.iso AND p.id<q.id AND p.month=q.month
GROUP BY ALL
"""
DISPERSION = """
SELECT iso,month,count(price) AS reporters,count(dlog) AS changes,
 CASE WHEN count(price)>=3
 THEN ln(quantile_cont(price,0.75))-ln(quantile_cont(price,0.25)) END AS dispersion
FROM prices GROUP BY ALL
"""


def spatial(panel: pd.DataFrame, package: Path) -> dict[str, Any]:
    audit = {}
    with duckdb.connect(config={"threads": 1}) as db:
        db.register("prices", panel)
        for filename, sql, keys in (
            ("pairs.csv", PAIRS, ["iso", "a", "b"]),
            ("monthly.csv", DISPERSION, ["iso", "month"]),
        ):
            expected = db.execute(sql).df().set_index(keys).sort_index()
            raw = payload(package, filename)
            table = pd.read_csv(io.BytesIO(raw))
            actual = table.assign(iso=table.group.str[:3]).set_index(keys).sort_index()
            if not expected.index.is_unique or not expected.index.equals(actual.index):
                raise ValueError(f"{filename} group support differs")
            for col in expected.columns:
                if not np.allclose(expected[col], actual[col], atol=TOL, rtol=0, equal_nan=True):
                    raise ValueError(f"{filename} {col} differs")
            audit[filename] = dict(
                rows=len(expected), fields=expected.columns.tolist(), sha256=hashlib.sha256(raw).hexdigest()
            )
    return audit


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--package", type=Path, default=Path("apps/web/public/studio/study.zip"))
    parser.add_argument("--out", type=Path, help="Optional verification JSON file")
    args = parser.parse_args()
    panel, sample, files = reconstruct(args.data)
    csv = payload(args.package, "panel.csv")
    report = payload(args.package, "result.json")
    observed = pd.read_csv(io.BytesIO(csv))
    result = json.loads(report)
    if json.loads(payload(args.package, "spec.json")) != result["spec"]:
        raise ValueError("package and result specifications disagree")
    reference = json.loads((Path(__file__).resolve().parents[1] / "docs/research/specs/transmission.json").read_text())
    reference["population"]["countries"].sort()
    if reference != result["spec"]:
        raise ValueError("expected the published imported-rice specification")
    check = compare(panel, sample, observed, result)
    manifest = json.loads(payload(args.package, "manifest.json"))
    if manifest["spec_hash"] != result["spec_hash"]:
        raise ValueError("result and manifest specification digests disagree")
    for name in ("panel.csv", "panel.parquet", "monthly.csv", "pairs.csv", "spec.json", "result.json"):
        if hashlib.sha256(payload(args.package, name)).hexdigest() != manifest["sha256"][name]:
            raise ValueError(f"file hash mismatch for {name}")
    doc = dict(
        method="Independent DuckDB reconstruction and statsmodels QR refit of imported rice primary models",
        duckdb=duckdb.__version__,
        statsmodels=statsmodels.__version__,
        files=files,
        panel_sha256=hashlib.sha256(csv).hexdigest(),
        result_sha256=hashlib.sha256(report).hexdigest(),
        diagnostics=sensitivities(sample, result),
        spatial=spatial(panel, args.package),
        **check,
    )
    text = json.dumps(doc, indent=2, sort_keys=True, allow_nan=False)
    if args.out:
        args.out.write_text(text + "\n")
    else:
        print(text)


if __name__ == "__main__":
    main()
