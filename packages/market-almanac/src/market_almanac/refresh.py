"""Offline, maintainer-triggered monthly release candidate. Never writes to its input or publishes."""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from market_almanac.benchmark import prospective
from market_almanac.config import Settings
from market_almanac.context import release as contexts
from market_almanac.context.refresh import refresh
from market_almanac.context.store import ContextSnapshot, ContextStore
from market_almanac.data.public_bundle import _git_commit, _sha256, build_prices_bundle
from market_almanac.globaldata import discovery, global_dir, ingest, registry, shocks
from market_almanac.globaldata import release as prices
from market_almanac.globaldata.partitions import PartitionStore
from market_almanac.globaldata.prices import GLOBAL_CATALOG_MANIFEST, GlobalPrices, build_global_catalog
from market_almanac.providers import http_from_settings

Record = dict[str, Any]


def local(root: Path) -> Settings:
    return Settings(
        MARKET_ALMANAC_MODE="live",
        data_dir=root,
        cache_dir=root / "cache",
        database_url="sqlite:///:memory:",
        global_prices_auto_install=False,
        context_auto_install=False,
    )  # type: ignore[call-arg,arg-type]


def write(path: Path, obj: Any) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(obj, sort_keys=True, indent=1, allow_nan=False))
    temp.replace(path)


def snapshot_ids(settings: Settings) -> dict[str, str]:
    return {k: v.snapshot_id for k, v in GlobalPrices(settings).sources()[0].items()}


def verify(settings: Settings, price: Record, context: Record, coverage: Path | None = None) -> Record:
    """Cross-check ALL identities and native hashes, whether locally built or installed from the archives."""
    gp = GlobalPrices(settings)
    catalog = json.loads((gp.public_dir / GLOBAL_CATALOG_MANIFEST).read_text())
    shock = shocks.load_manifest(gp.public_dir) or {}
    ids = snapshot_ids(settings)
    if not ids or ids != price["snapshots"] or not prices.is_installed(settings):
        raise ValueError("installed prices or episodes do not match the expected country snapshots")
    if set(catalog["countries"]) != set(ids) or shock.get("method_version") != shocks.METHOD_VERSION:
        raise ValueError("wrong catalog coverage or shock method")
    catalog_sha = _sha256(gp.catalog_path())
    if (
        price.get("catalog_sha256", catalog_sha) != catalog_sha
        or price.get("shock_sha256", shock["file_sha256"]) != shock["file_sha256"]
    ):
        raise ValueError("unexpected catalog hashes")
    if _sha256(gp.public_dir / shocks.SHOCK_CATALOG) != shock["file_sha256"]:
        raise ValueError("shock table SHA-256 mismatch")
    total = 0
    for iso, src in gp.sources()[0].items():
        pin = catalog["countries"][iso]
        if (
            _sha256(src.path) != pin["file_sha256"]
            or src.manifest["file_sha256"] != pin["file_sha256"]
            or src.manifest["observation_hash"] != pin["observation_hash"]
            or src.manifest["country_iso3"] != iso
            or not src.manifest["qc"].get("validated")
        ):
            raise ValueError(f"invalid price partition for {iso}")
        total += src.manifest["row_count"]
    if price["observations"] != total:
        raise ValueError("wrong observation count")
    if coverage:
        reg = json.loads(coverage.read_text())
        if {r["country_iso3"]: r["snapshot"]["snapshot_id"] for r in reg["countries"] if r["snapshot"]} != ids:
            raise ValueError("stale coverage registry")
    store = ContextStore.for_settings(settings)
    sid = context["snapshot_id"]
    m = store.manifest(sid)
    if (
        store.latest_id(with_data=True) != sid
        or store.verify(sid)
        or m["snapshot_id"] != sid
        or m["data_included"] != "full"
        or m["observation_hash"] != context["observation_hash"]
    ):
        raise ValueError("context data or identity mismatch")
    return dict(
        countries=len(ids),
        observations=total,
        context=sid,
        shock_sha256=shock["file_sha256"],
        catalog_sha256=catalog_sha,
        method=shock["method_version"],
    )


def revisions(old: pd.DataFrame, new: pd.DataFrame, key: str = "series_id", value: str = "price") -> Record:
    """Compare source records, including duplicate reports, once per series-month. No interpolation."""
    keys = [key, "period"]

    def grouped(frame: pd.DataFrame) -> pd.DataFrame:
        # Compare multisets so duplicate rows never cause a many-to-many join or depend on source order.
        meta = sorted(set(frame) - {*keys, value, "retrieved_at"})
        data = frame[keys].copy()
        data["values"] = pd.util.hash_pandas_object(frame[[value]], index=False)
        data["metadata"] = pd.util.hash_pandas_object(frame[meta], index=False) if meta else 0
        # Most keys occur once. Only group true duplicates to keep full release comparisons tractable.
        dup = data.duplicated(keys, keep=False)
        singles = data.loc[~dup].set_index(keys)
        if not dup.any():
            return singles
        multis = data.loc[dup].sort_values(["values", "metadata"]).groupby(keys).agg(tuple)
        return pd.concat([singles.astype(object), multis])

    a, b = grouped(old), grouped(new)
    cutoff = old.groupby(key)["period"].max().to_dict()
    common = a.index.intersection(b.index)
    result: Record = {}

    def add(sid: str, month: pd.Timestamp, what: str) -> None:
        result.setdefault(sid, {}).setdefault(what, []).append(month.strftime("%Y-%m"))

    for sid, month in b.index.difference(a.index):
        # No history for a newly covered series. Do not claim its entire history is new reporting.
        add(sid, month, "new" if sid in cutoff and month > cutoff[sid] else "backfill")
    for sid, month in a.index.difference(b.index):
        add(sid, month, "removed")
    for field, label in (("values", "corrected"), ("metadata", "metadata")):
        changed = a.loc[common, field] != b.loc[common, field]
        for sid, month in common[changed]:
            add(sid, month, label)
    return result


def changes(settings: Settings, previous: Record, old_context: str, sid: str) -> Record:
    store = PartitionStore(settings.lake_dir, "live")
    current = snapshot_ids(settings)
    series: Record = {}
    definitions: list[str] = []
    for iso, now in current.items():
        old = previous.get(iso)
        if old == now:
            continue
        b = store.read("prices", iso, now, verify=True)
        a = store.read("prices", iso, old, verify=True) if old else b.iloc[:0]
        series.update(revisions(a, b))
        if old and store.get("prices", iso, old).schema_version != store.get("prices", iso, now).schema_version:
            definitions.append(iso)
    ctx = ContextStore.for_settings(settings)
    a_snap, b_snap = (ContextSnapshot(ctx.path(s)) for s in (old_context, sid))
    context_changes = {}
    if sid != old_context:
        context_changes = revisions(a_snap.observations(), b_snap.observations(), "series_key", "value")
        if a_snap.definitions() != b_snap.definitions():
            definitions.append("World Bank commodity definitions")
        fields = ["series_key", "unit", "base_period", "base_breaks", "release_lag_months", "label"]
        if not a_snap.series_table()[fields].equals(b_snap.series_table()[fields]):
            definitions.append("Context series population, labels, bases, units or release lags")
        if [s.get("structure") for s in a_snap.manifest["sources"]] != [
            s.get("structure") for s in b_snap.manifest["sources"]
        ]:
            definitions.append("Provider structures")
    return dict(
        previous=previous,
        current=current,
        series=series,
        context=context_changes,
        previous_context=old_context,
        current_context=sid,
        definitions=definitions,
    )


async def get_prices(settings: Settings, previous: Record) -> None:
    root = global_dir(settings)
    log = ingest.RunLog(root)
    disc = discovery.latest_discovery(root)
    if disc is None:
        disc = await discovery.discover_hdx(settings, market_directory=False)
        discovery.save_discovery(root, disc)
    codes = sorted(disc["countries"])
    if not set(previous) <= set(codes):
        raise ValueError("HDX discovery dropped a country; check for partial availability before proceeding")
    state = log.load(log.list()[-1]) if log.list() else ingest.new_run(codes)
    store = PartitionStore(settings.lake_dir, "live")
    await ingest.execute_run(state, store, log, ingest.hdx_price_fetcher(settings))
    failed = [c for c, item in state.countries.items() if item.status not in ingest.TERMINAL_OK or not item.rows]
    if failed:
        raise ValueError(f"price retrieval incomplete for {failed}; check {log.dir}")
    if snapshot_ids(settings) != {c: item.snapshot_id for c, item in state.countries.items()}:
        raise ValueError("installed snapshots differ from the completed HDX run")


async def update_weather(settings: Settings) -> Record:
    """Refresh previously supported POWER cells only. Request overlap for recent provider revisions."""
    from market_almanac.data.store import DatasetStore
    from market_almanac.providers import build_providers

    power = build_providers(settings)["nasa_power"]
    store = PartitionStore(settings.lake_dir, "live")
    ds = DatasetStore(settings.lake_dir, "live")
    table = "weather_monthly"
    pins = {}
    for iso in [*store.countries(table), "legacy"]:
        if iso == "legacy" and not ds.latest(table):
            continue
        before = ds.read(table) if iso == "legacy" else store.read(table, iso, verify=True)
        frames = []
        for loc, rows in before.groupby("location_id"):
            start = (rows["period"].max() - pd.DateOffset(months=2)).date()
            res = await power.fetch(table, lat=rows.lat.iloc[0], lon=rows.lon.iloc[0], start=start)
            if res.frame.empty or set(res.frame.location_id) != {loc}:
                raise ValueError(f"invalid POWER cell {loc}")
            frames.append(res.frame)
        merged = pd.concat([before, *frames]).drop_duplicates(["location_id", "period"], keep="last")
        if iso == "legacy":
            m = ds.write(table, merged, providers=["nasa_power"], merge_with_latest=False)
            pins[iso] = m.snapshot_id
        else:
            pins[iso] = store.write(table, iso, merged, provider="nasa_power").manifest.snapshot_id
    if not pins:
        raise ValueError("weather requested but no stored POWER cells in baseline")
    return pins


def score(settings: Settings, target: Path) -> Record:
    """Build an append-only *copy* from the published head. The original is never a scoring destination."""
    source = Path("docs/benchmark/ledger")
    anchor = json.loads(Path("apps/web/public/benchmark/prospective.json").read_text())["head"]
    batches = prospective.read(source, anchor)
    if batches[-1]["sha256"] != anchor:
        raise ValueError("published prospective head differs from ledger")
    shutil.copytree(source, target)
    sources = GlobalPrices(settings).sources()[0]
    for iso in sorted({b["source"]["country"] for b in batches if b["action"] == "issue"}):
        src = sources[iso]
        stamp = datetime.fromisoformat(src.manifest["retrieved_at_max"]).astimezone(UTC)
        if any(
            b["action"] == "score"
            and b["source"]["country"] == iso
            and datetime.fromisoformat(b["source"]["retrieved_at"]) >= stamp
            for b in batches
        ):
            continue
        if any(
            f["target"] < stamp.strftime("%Y-%m")
            for b in batches
            if b["action"] == "issue" and b["source"]["country"] == iso
            for f in b["records"]
        ):
            prospective.update(target, src.path.parent, src.manifest["file_sha256"], anchor=anchor)
    return prospective.summary(target, anchor)


def package(settings: Settings, out: Path, delta: Record, weather: Record, tag: str) -> None:
    """Round-trip both artifacts in a clean directory. Only a validated directory is renamed candidate."""
    p = build_prices_bundle(settings.data_dir, "live", out)
    c = contexts.build_context_bundle(settings.data_dir, "live", out)
    if c["data_included"] != "full":
        raise ValueError("source permissions prevent a complete public context release")
    for name, bundle in (("global-prices", p), ("economic-context", c)):
        file = Path(bundle.pop("archive"))
        bundle["release"] = f"{name}-{tag}"
        bundle["url"] = (
            f"https://github.com/aneesh-6220/market-almanac/releases/download/{bundle['release']}/{file.name}"
        )
        bundle["created_at"] = datetime.now(UTC).isoformat()
    p["snapshots"] = delta["current"]
    m = ContextStore.for_settings(settings).manifest(c["snapshot_id"])
    c.update(observation_hash=m["observation_hash"], series=m["counts"]["series"], format=m["format"])
    reg = registry.registry_path(settings)
    for name in ("coverage_registry.json", "coverage_markets.json"):
        shutil.copyfile(reg.with_name(name), out / name)
    checked = verify(settings, p, c, reg)
    with tempfile.TemporaryDirectory() as tmp:
        clean = local(Path(tmp))
        for descriptor, install in ((p, prices.install_prices), (c, contexts.install_context)):
            install(clean, str(out / descriptor["url"].split("/")[-1]), descriptor["sha256"])
        if verify(clean, p, c, out / "coverage_registry.json") != checked:
            raise ValueError("clean install diverged")
    write(out / "prices_release.json", p | checked)
    write(out / "context_release.json", c)
    write(out / "market_release.json", prices.release_lock(out, checked["catalog_sha256"], checked["shock_sha256"]))
    write(out / "revisions.json", delta)
    write(out / "prospective.json", score(settings, out / "ledger"))
    lines = [
        f"# Candidate {tag}",
        "",
        f"Reference data include {p['observations']:,} WFP rows from {p['countries']} countries.",
        f"Context {delta['previous_context']} → {delta['current_context']}.",
        "",
        "Counts refer to source series-months. A metadata change may coincide with a correction.",
        "Backfills include all observations for newly covered series. Removals require source review.",
        "",
    ]
    for name in ("series", "context"):
        counts: Counter[str] = Counter()
        for row in delta[name].values():
            counts.update({k: len(v) for k, v in row.items()})
        lines.append(
            f"- {name} ({len(delta[name])} affected) "
            + ", ".join(f"{counts[k]} {k}" for k in ("new", "backfill", "corrected", "removed", "metadata"))
        )
    lines += [
        "",
        "Definition changes flagged for review",
        ", ".join(delta["definitions"]) or "None detected.",
        "",
        "POWER updated locally" if weather else "POWER refresh skipped. Existing weather vintages retained.",
    ]
    (out / "SUMMARY.md").write_text("\n".join(lines) + "\n")
    files = {str(path.relative_to(out)): _sha256(path) for path in out.rglob("*") if path.is_file()}
    write(out / "candidate.json", dict(status="candidate", code=_git_commit(), weather=weather, files=files))


def check_candidate(root: Path) -> None:
    record = json.loads((root / "candidate.json").read_text())
    required = {
        "market_release.json",
        "prices_release.json",
        "context_release.json",
        "coverage_registry.json",
        "coverage_markets.json",
        "revisions.json",
        "prospective.json",
        "SUMMARY.md",
    }
    if record["status"] != "candidate" or not required <= record["files"].keys():
        raise ValueError("incomplete candidate")
    for path, digest in record["files"].items():
        if Path(path).is_absolute() or ".." in Path(path).parts or _sha256(root / path) != digest:
            raise ValueError(f"candidate file mismatch {path}")


def run(base: Settings, work: Path, tag: str, *, replay: bool = False, weather: bool = False) -> None:
    import re

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,50}", tag):
        raise ValueError("invalid candidate tag")
    if work.resolve().is_relative_to(base.data_dir.resolve()) or base.data_dir.resolve().is_relative_to(work.resolve()):
        raise ValueError("use a separate work directory outside the input data")
    price, context = prices.pinned_release() or {}, contexts.pinned_release() or {}
    verified = verify(base, price, context, registry.PACKAGED_REGISTRY)
    prices.check_release_lock(verified["catalog_sha256"], verified["shock_sha256"])
    params = dict(
        previous=[price["sha256"], context["sha256"]],
        code=_git_commit(),
        weather=weather,
        replay=replay,
        tag=tag,
        base=str(base.data_dir.resolve()),
    )
    data, candidate = work / "data", work / "candidate"
    if not work.exists():
        work.mkdir(parents=True)
        write(work / "plan.json", params)
    if json.loads((work / "plan.json").read_text()) != params:
        raise ValueError("different inputs or code; choose a new work directory")
    if candidate.exists():
        check_candidate(candidate)
        return
    if not data.exists():
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            seed = Path(tmp) / "data"
            for sub in ("lake/live", "context/live", "public/live"):
                shutil.copytree(base.data_dir / sub, seed / sub)
            seed.rename(data)
    s = local(data)
    if not replay:
        asyncio.run(get_prices(s, price["snapshots"]))
        if not (work / "context.json").exists():
            out = asyncio.run(refresh(ContextStore.for_settings(s), http_from_settings(s), data / "context/work"))
            write(work / "context.json", out.snapshot_id)
        if weather and not (work / "weather.json").exists():
            write(work / "weather.json", asyncio.run(update_weather(s)))
    weather_ids = json.loads((work / "weather.json").read_text()) if weather else {}
    sid = context["snapshot_id"] if replay else json.loads((work / "context.json").read_text())
    delta = changes(s, price["snapshots"], context["snapshot_id"], sid)
    if delta["current"] != delta["previous"] and not prices.is_installed(s):
        build_global_catalog(s)
        shocks.build_shock_catalog(s, reuse=GlobalPrices(base).public_dir)
    inputs = registry.collect_inputs(s) if not replay else {}
    inputs["evaluations"] = {
        r["country_iso3"]: r["evaluations"] for r in json.loads(registry.PACKAGED_REGISTRY.read_text())["countries"]
    }
    if not replay:
        # Minimal clean installs do not contain the research lake. Keep its archived metadata.
        for row in json.loads(registry.PACKAGED_REGISTRY.read_text())["countries"]:
            iso = row["country_iso3"]
            if row["agriculture_ingested"]:
                inputs["agriculture_countries"].add(iso)
            if row["macro_ingested"]:
                inputs["macro_countries"].add(iso)
            inputs["weather_countries"].setdefault(iso, row["environment"]["nasa_power_cells_stored"])
        registry.write_registry(registry.build_registry(**inputs), registry.registry_path(s))
        registry.write_registry(
            registry.build_market_index(s), registry.registry_path(s).with_name("coverage_markets.json"), compact=True
        )
    else:
        for file in (registry.PACKAGED_REGISTRY, registry.PACKAGED_MARKETS):
            shutil.copyfile(file, registry.registry_path(s).with_name(file.name))
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp) / "staged"
        package(s, stage, delta, weather_ids, tag)
        check_candidate(stage)
        stage.rename(candidate)


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["verify", "refresh", "replay", "check"])
    cli.add_argument("--data", type=Path, default=Path("data"))
    cli.add_argument("--work", type=Path)
    cli.add_argument("--weather", action="store_true")
    args = cli.parse_args()
    s = local(args.data)
    if args.action == "verify":
        verified = verify(s, prices.pinned_release() or {}, contexts.pinned_release() or {}, registry.PACKAGED_REGISTRY)
        prices.check_release_lock(verified["catalog_sha256"], verified["shock_sha256"])
        print(verified)
        return
    if not args.work or (args.weather and args.action != "refresh"):
        cli.error("--work required; --weather only applies to refresh")
    if args.action == "check":
        check_candidate(args.work / "candidate")
    else:
        run(s, args.work, args.work.name, replay=args.action == "replay", weather=args.weather)
    print("Verified local candidate only:", args.work / "candidate")


if __name__ == "__main__":
    main()
