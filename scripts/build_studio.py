"""Build a narrow country-sharded view of the verified public releases."""

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd
from build_monitor import REGIONS, identity

from market_almanac.context import release as contexts
from market_almanac.context.reference import benchmark_mapping
from market_almanac.globaldata import registry, release
from market_almanac.globaldata.prices import GlobalPrices
from market_almanac.refresh import local, verify

FOODS = ["Rice (imported)", "Maize"]


def encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def observations(df):
    months = df.period.dt.strftime("%Y-%m")
    if months.duplicated().any() or not df.value.between(0, float("inf"), inclusive="neither").all():
        raise ValueError("Duplicate or invalid context")
    return dict(zip(months, df.value, strict=True))


def shard(src, iso, catalog, context):
    df = pd.read_parquet(src.path, filters=[("commodity_name", "in", FOODS)])
    df["month"] = df.period.dt.strftime("%Y-%m")
    series = []
    for sid, g in df.groupby("series_id"):
        if sid not in catalog.index:
            continue
        c = catalog.loc[sid]
        if any(
            not g[key].eq(c[key]).all()
            for key in ["commodity_name", "unit", "price_type", "currency", "market_code", "price_flag"]
        ):
            raise ValueError(f"Unstable definition {sid}")
        bad = g.quality_flags.fillna("").str.contains("invalid_price|duplicate_conflict")
        dup = g.month.duplicated(keep=False)
        valid = ~(bad | dup) & g.price.between(0, float("inf"), inclusive="neither")
        good = g[valid]
        coords = bool(c.has_coordinates) and -90 <= c.lat <= 90 and -180 <= c.lon <= 180 and (c.lat, c.lon) != (0, 0)
        series.append(
            dict(
                id=sid,
                market=c.market_name,
                code=str(c.market_code),
                commodity=c.commodity_name,
                type=c.price_type,
                unit=c.unit,
                currency=c.currency,
                flag=c.price_flag,
                lat=c.lat if coords else None,
                lon=c.lon if coords else None,
                refs=sorted(g.source_ref.dropna().unique()),
                prices=dict(zip(good.month, good.price, strict=True)),
                excluded={
                    r.month: "duplicate" if dup.loc[i] else r.quality_flags or "invalid price"
                    for i, r in g[~valid].iterrows()
                },
            )
        )
    return dict(series=series, context={k: v for (country, k), v in context.items() if country in ("*", iso)})


def build(data, out):
    settings = local(data)
    price, ctx = release.pinned_release(), contexts.pinned_release()
    verify(settings, price, ctx, registry.PACKAGED_REGISTRY)
    gp = GlobalPrices(settings)
    catalog = pd.read_parquet(gp.catalog_path(), filters=[("commodity_name", "in", FOODS)]).set_index("series_id")
    root = data / "context/live" / ctx["snapshot_id"]
    obs = pd.read_parquet(root / "observations.parquet")
    meta = pd.read_parquet(root / "series.parquet")
    context = {}
    for r in meta.fillna({"base_breaks": ""}).itertuples():
        key = {"cpi_headline": "cpi", "cpi_food": "food", "fx_period_avg": "fx"}.get(r.concept)
        iso = r.country_iso3
        if r.benchmark_id in ("maize", "rice_thai_5"):
            key, iso = ("world_maize" if r.benchmark_id == "maize" else "world_rice"), "*"
        if not key:
            continue
        expected = "USD per metric ton" if iso == "*" else "domestic currency per USD" if key == "fx" else "index"
        if r.unit != expected or (iso, key) in context:
            raise ValueError(f"Ambiguous series {r.series_key}")
        vals = observations(obs.loc[obs.series_key == r.series_key])
        if vals:
            context[iso, key] = dict(
                key=r.series_key,
                unit=r.unit,
                breaks=[x[:7] for x in (r.base_breaks or "").split(",") if x],
                values=vals,
                source=r.source_ref,
            )
    manifest = json.loads((root / "manifest.json").read_bytes())
    index = dict(
        release=identity(price["snapshots"], ctx["snapshot_id"]),
        context=ctx["snapshot_id"],
        countries={},
        prices=price["sha256"],
        economic_context=ctx["sha256"],
        mappings={name: benchmark_mapping(name) for name in FOODS},
        sources=[
            {k: s[k] for k in ("provider", "concept", "licence", "publication_date", "retrieved_at")}
            for s in manifest["sources"]
        ],
        attribution="Adapted WFP Global Food Prices via HDX HAPI (CC BY-IGO). "
        "No WFP, OCHA or HDX endorsement. IMF and World Bank levels selected without rescaling. "
        "Derived changes and models by Market Almanac.",
    )
    names = {r["country_iso3"]: r["name"] for r in json.loads(registry.PACKAGED_REGISTRY.read_bytes())["countries"]}
    regions = {iso: k for k, g in REGIONS.items() for iso in g.split()}
    out.mkdir(exist_ok=True, parents=True)
    for iso, src in sorted(gp.sources()[0].items()):
        if iso not in catalog.country_iso3.values:
            continue
        result = shard(src, iso, catalog, context)
        b = encode(result)
        index["countries"][iso] = dict(
            name=names[iso],
            region=regions.get(iso, "Other"),
            snapshot=src.snapshot_id,
            retrieved=src.manifest["retrieved_at_max"],
            bytes=len(b),
            sha256=hashlib.sha256(b).hexdigest(),
            commodities=sorted({s["commodity"] for s in result["series"]}),
        )
        (out / f"{iso}.json").write_bytes(b)
    (out / "index.json").write_bytes(encode(index))
    print(len(index["countries"]), len(catalog), hashlib.sha256(encode(index)).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data"))
    cli.add_argument("--out", type=Path, default=Path("apps/web/public/studio"))
    args = cli.parse_args()
    build(args.data, args.out)
