"""Compile one compact, content-addressed food series index offline. Never fetch provider data."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

import duckdb
import pandas as pd

from market_almanac.context.reference import benchmark_mapping
from market_almanac.context.transforms import yoy_pct
from market_almanac.globaldata.prices import GlobalPrices
from market_almanac.refresh import local, verify

PACKAGE = Path("packages/market-almanac/src/market_almanac")
REGIONS = {
    "West Africa": "BEN BFA CIV CPV GHA GIN GMB GNB LBR MLI MRT NER NGA SEN SLE TGO",
    "East Africa": "BDI DJI ETH KEN MDG MWI MOZ RWA SOM SSD TZA UGA ZMB ZWE",
    "Central Africa": "AGO CAF CMR COD COG GAB TCD",
    "Southern Africa": "LSO NAM SWZ ZAF",
    "North Africa": "DZA EGY LBY SDN",
    "Americas": "ARG BOL COL DOM ECU GTM HND HTI MEX NIC PAN PER PRY SLV VEN",
    "West and Central Asia": "ARM IRQ JOR KAZ KGZ LBN PSE SYR TJK TUR YEM",
    "South Asia": "AFG BGD BTN IND IRN LKA NPL PAK",
    "East Asia and Pacific": "CHN FJI IDN JPN KHM LAO MMR MNG PHL THA TLS VNM",
    "Europe": "BLR MDA RUS UKR",
}
# Compare like with like, including the source series flag. One latest point per series.
SQL = """
WITH last_four AS (
 SELECT p.series_id,
 max(p.price) FILTER (p.period = c.last_period - interval 1 month) m1,
 max(p.price) FILTER (p.period = c.last_period - interval 2 month) m2,
 max(p.price) FILTER (p.period = c.last_period - interval 3 month) m3,
 max(p.price) FILTER (p.period = c.last_period - interval 12 month) m12,
 max(p.price) FILTER (p.period = c.last_period) m0,
 max(p.published_at) FILTER (p.period = c.last_period) pub
 FROM raw p JOIN catalog c USING(series_id)
 WHERE p.period >= c.last_period - interval 12 month AND p.price>0
 AND NOT regexp_matches(coalesce(p.quality_flags,''),'invalid_price|duplicate_conflict')
 GROUP BY p.series_id
), foods AS (
 SELECT c.*, l.*, m0/m1-1 mom, m0/m12-1 yoy,
 CASE WHEN m0>m1 AND m1>m2 AND m2>m3 THEN 1 WHEN m0<m1 AND m1<m2 AND m2<m3 THEN -1 ELSE 0 END run3
 FROM catalog c JOIN last_four l USING(series_id) WHERE commodity_category != 'non-food'
)
SELECT f.series_id,country_iso3,commodity_code,market_code,market_name,unit,currency,price_type,
 strftime(last_period,'%Y-%m'),latest_price,round(mom,9),round(yoy,9),eligible,n_observations,run3,
 price_flag, count(mom) over peers, count(*) filter(mom>0) over peers, count(*) filter(mom<0) over peers,
 s.kind, s.extent, s.data_concern, pub::VARCHAR, n_conflicting_duplicates,
 m0=latest_price AND abs(coalesce(mom,0)-coalesce(change_1m,0))<1e-7
 AND abs(coalesce(yoy,0)-coalesce(change_12m,0))<1e-7
 AND (mom is null)=(change_1m is null) AND (yoy is null)=(change_12m is null) matches_catalog
FROM foods f LEFT JOIN (
 SELECT series_id,peak,kind,extent,data_concern FROM shocks
) s ON f.series_id=s.series_id AND last_period=s.peak
WINDOW peers AS (PARTITION BY country_iso3,commodity_code,price_type,price_flag,unit,currency,last_period)
ORDER BY last_period DESC, (n_observations>=12) DESC, abs(mom) DESC NULLS LAST, f.series_id
"""


def identity(prices, context):
    return hashlib.sha256(json.dumps([prices, context], sort_keys=True).encode()).hexdigest()[:16]


def indicators(path, countries):
    observations = pd.read_parquet(path / "observations.parquet")
    series = pd.read_parquet(path / "series.parquet").fillna({"base_breaks": "", "benchmark_id": ""})
    result = {}
    for row in series.itertuples():
        if (row.country_iso3 not in countries and not row.benchmark_id) or row.concept == "fx_end_period":
            continue
        v = observations.loc[observations.series_key == row.series_key].set_index("period").value.sort_index()
        if v.empty:
            continue
        breaks = [pd.Timestamp(x) for x in (row.base_breaks or "").split(",") if x]
        y = yoy_pct(v, breaks).iloc[-1]
        result[row.series_key] = dict(
            label=row.label,
            period=v.index[-1].strftime("%Y-%m"),
            value=float(v.iloc[-1]),
            unit=row.unit,
            yoy=None if pd.isna(y) else round(y, 9),
        )
    return result


def build(args):
    price, ctx = [json.loads(p.read_text()) for p in (args.prices, args.context)]
    settings = local(args.data)
    gp = GlobalPrices(settings)
    coverage = gp.public_dir / "coverage_registry.json"
    if not coverage.exists():
        coverage = PACKAGE / "globaldata/coverage_registry.json"
    checks = verify(settings, price, ctx, coverage)
    ids = price["snapshots"]
    sources = gp.sources()[0]
    regions = {iso: name for name, group in REGIONS.items() for iso in group.split()}
    countries = {
        c["country_iso3"]: dict(
            name=c["name"],
            snapshot=ids[c["country_iso3"]],
            region=regions.get(c["country_iso3"], "Other"),
            retrieved=sources[c["country_iso3"]].manifest["retrieved_at_max"],
        )
        for c in json.loads(coverage.read_text())["countries"]
        if c["country_iso3"] in ids
    }
    diff = json.loads(args.revisions.read_text()) if args.revisions else None
    if diff and (diff["current"] != ids or diff["current_context"] != ctx["snapshot_id"]):
        raise ValueError("Revision comparison is for a different release")
    with duckdb.connect(config={"threads": 2, "memory_limit": "640MB"}) as db:
        db.execute("set timezone='UTC'")
        db.read_parquet([str(src.path) for src in sources.values()]).create_view("raw")
        db.read_parquet(str(gp.catalog_path())).create_view("catalog")
        db.read_parquet(str(gp.public_dir / "shock_catalog.parquet")).create_view("shocks")
        rows = db.execute(SQL).fetchall()
        keys = db.execute("""select distinct commodity_code,commodity_name from catalog
            where commodity_category!='non-food' order by 1""").fetchall()
        expected = db.execute("select count(*) from catalog where commodity_category!='non-food'").fetchone()[0]
    if (
        len(dict(keys)) != len(keys)
        or len(rows) != expected
        or len({r[0] for r in rows}) != expected
        or not all(r[-1] for r in rows)
    ):
        raise ValueError("Ambiguous IDs or incompatible catalog prices, dates or returns")
    summary = dict(
        schema=1,
        release=identity(ids, ctx["snapshot_id"]),
        prices=price["release"],
        created=price["created_at"],
        context=ctx["snapshot_id"],
        series=len(rows),
        latest=rows[0][8],
        checks=checks,
    )
    obj = dict(
        **summary,
        countries=countries,
        foods=dict(keys),
        mappings={k: benchmark_mapping(v) for k, v in keys if benchmark_mapping(v)["benchmarks"]},
        indicators=indicators(args.data / "context/live" / ctx["snapshot_id"], countries),
        previous=identity(diff["previous"], diff["previous_context"]) if diff else None,
        revisions=diff["series"] if diff else {},
        definitions=diff["definitions"] if diff else [],
        rows=[r[:-1] for r in rows],
    )
    payload = gzip.compress(
        json.dumps(obj, allow_nan=False, separators=(",", ":"), sort_keys=True).encode(), compresslevel=6, mtime=0
    )
    sha = hashlib.sha256(payload).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{sha}.bin").write_bytes(payload)
    examples = []
    for code in ("51", "64", "73", "84"):
        hit = next(
            (
                r
                for r in rows
                if r[2] == code and r[13] >= 12 and r[10] is not None and not r[21] and not r[23] and r[7] == "Retail"
            ),
            None,
        )
        if hit:
            examples.append(
                dict(
                    food=dict(keys)[code],
                    commodity=code,
                    country=hit[1],
                    place=hit[4],
                    period=hit[8],
                    mom=hit[10],
                    series=hit[0],
                    snapshot=ids[hit[1]],
                    unit=hit[5],
                    currency=hit[6],
                )
            )
    tmp = args.out / "index.tmp"
    tmp.write_text(json.dumps(dict(**summary, examples=examples, sha=sha, bytes=len(payload)), indent=2) + "\n")
    tmp.replace(args.out / "index.json")
    print(summary, len(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name, default in dict(
        data="data",
        out="apps/web/public/monitor",
        prices=PACKAGE / "globaldata/prices_release.json",
        context=PACKAGE / "context/context_release.json",
        revisions=None,
    ).items():
        parser.add_argument("--" + name, type=Path, default=default)
    build(parser.parse_args())
