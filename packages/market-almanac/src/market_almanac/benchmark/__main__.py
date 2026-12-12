"""Run a fixed-support retrospective task without loading the application."""

import argparse
import gzip
import json
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

from .models import CORE, METHODS, forecast, peer_signal
from .population import FIRST, HERE, MONTHS, WORLD, digest, load
from .statistics import simulation, summarize


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False, default=lambda x: x.item()) + "\n")


def validate(spec, meta):
    full = dict(
        version="1.0",
        countries=sorted(meta.country.unique()),
        commodities=sorted(meta.commodity.unique()),
        start=str(MONTHS[FIRST]),
        end=str(MONTHS[-1]),
        methods=list(METHODS),
    )
    if spec is None:
        return full
    if not isinstance(spec, dict) or set(spec) != set(full) or spec["version"] != "1.0":
        raise ValueError("expected v1.0 task")
    for key in ("countries", "commodities", "methods"):
        vals = spec[key]
        if (
            not isinstance(vals, list)
            or not vals
            or not all(isinstance(v, str) for v in vals)
            or len(set(vals)) != len(vals)
            or set(vals) - set(full[key])
        ):
            raise ValueError(f"invalid {key}")
    selected = meta[meta.country.isin(spec["countries"]) & meta.commodity.isin(spec["commodities"])]
    if set(selected.country) != set(spec["countries"]) or set(selected.commodity) != set(spec["commodities"]):
        raise ValueError("empty population cell selection")
    if (
        not CORE.issubset(spec["methods"])
        or not all(spec[k] in list(map(str, MONTHS[FIRST:])) for k in ("start", "end"))
        or spec["start"] > spec["end"]
    ):
        raise ValueError("invalid comparison or evaluation window")
    return spec


def generate(meta, panel, economic, spec):
    peers = peer_signal(panel, meta)
    months = list(map(str, MONTHS))
    indices = range(months.index(spec["start"]), months.index(spec["end"]) + 1)
    for sid, s in meta.iterrows():
        if s.country not in spec["countries"] or s.commodity not in spec["commodities"]:
            continue
        price = panel.loc[sid].to_numpy(float)
        cpi = economic[f"imf.cpi_headline.{s.country}"]
        world = economic[WORLD[s.commodity]]
        m, count = peers[sid]
        try:
            with np.errstate(over="raise", divide="raise", invalid="raise"):
                predictions = forecast(price, cpi, world, m)
        except (FloatingPointError, np.linalg.LinAlgError):
            predictions = {}
        for u in indices:
            data = {k: v[u] for k, v in predictions.items()}
            if not data or any(np.isinf(data[k]) or data[k] <= 0 for k in METHODS):
                status, reason = "failed", "numerical"
            elif not np.isfinite(price[u]):
                status, reason = "missing", "unavailable_target"
            elif not np.isfinite([price[u - i] for i in (2, 3, 5, 12, 14)]).all():
                status, reason = "withheld", "local_gap"
            elif not np.isfinite([cpi[u - 3], world[u - 2], cpi[u - 15]]).all():
                status, reason = "withheld", "external_gap"
            elif any(data["n_" + k] < 18 for k in ("history", "economic", "world", "combined", "peers", "placebo")):
                status, reason = "withheld", "insufficient_fit"
            elif not np.isfinite([data[k] for k in METHODS]).all():
                status, reason = "failed", "nonfinite_prediction"
            else:
                status, reason = "scored", "matched"
            for key in ("world", "combined", "peers", "placebo"):
                data.pop("n_" + key, None)
            yield dict(
                series_id=sid,
                country=s.country,
                commodity=s.commodity,
                market_code=s.market_code,
                currency=s.currency,
                target=months[u],
                origin=months[u - 1],
                cutoff=months[u - 2],
                cpi_cutoff=months[u - 3],
                status=status,
                reason=reason,
                actual=price[u],
                cpi=cpi[u - 3],
                world_change=world[u - 2],
                peer_change=m[u - 2],
                peer_count=count[u - 2],
                growth3=np.log(price[u - 2] / price[u - 5]),
                **data,
            )


def run(root, out, spec=None, census=False):
    out.mkdir(parents=True, exist_ok=True)
    inventory, roster, panel, economic = load(root, census=census)
    meta = roster[roster.reason == "eligible"]
    task = validate(spec, meta)
    inventory.to_csv(out / "eligibility.csv", index=False)
    roster.to_csv(out / "roster.csv")
    write(out / "task.json", task)
    if census:
        return
    rows = pd.DataFrame(generate(meta, panel, economic, task))
    months = sorted(rows.target.unique())
    expected = meta[meta.country.isin(task["countries"]) & meta.commodity.isin(task["commodities"])]
    if len(rows) != len(expected) * len(pd.period_range(task["start"], task["end"], freq="M")):
        raise ValueError("incomplete schedule")
    (out / "predictions.csv.gz").write_bytes(gzip.compress(rows.to_csv(index=False).encode(), mtime=0))
    counts = rows.status.value_counts()
    results = summarize(rows, task["methods"], months)
    summary = dict(
        version="1.0",
        observations=inventory.observations.sum(),
        series=inventory.series.sum(),
        eligible=len(expected),
        eligible_countries=expected.country.nunique(),
        start=months[0],
        end=months[-1],
        scheduled=len(rows),
        inventory=inventory.to_dict("records"),
        reasons=rows.reason.value_counts().to_dict(),
        **{k: int(counts.get(k, 0)) for k in ("scored", "withheld", "failed", "missing")},
        **results,
    )
    if spec is not None and months != list(map(str, MONTHS[FIRST:])):
        # The reference simulation and resampling design cover only the 42-month calendar.
        summary["contrasts"] = [dict(baseline=c["baseline"], delta=c["delta"]) for c in summary["contrasts"]]
        summary["robustness"].pop("blocks")
    write(out / "summary.json", summary)
    write(out / "simulation.json", simulation())
    manifest = dict(
        version="1.0",
        status="exploratory; revised archives",
        task=task,
        population="roster.csv, reason=eligible intersect task filters; stable actual retail KG",
        frequency="monthly",
        horizon=1,
        first_training_month="2017-01",
        validation="last eight mature expanding origins",
        target="nominal local price per KG",
        lags_from_origin=dict(prices=1, world=1, headline_cpi=2),
        loss="absolute log error; equal country, commodity, series, scored month",
        missing="no fill; all arms share scored keys; absent peers neutral with count=0",
        limitations="No historical vintages, causal identification, or calibrated test size. See protocol.md.",
        licences="NOTICE.txt; WFP via HDX CC BY-IGO, IMF terms, World Bank Pink Sheet including third parties",
        sources=[
            json.loads((HERE.parent / folder / file).read_text())
            for folder, file in [("globaldata", "prices_release.json"), ("context", "context_release.json")]
        ],
        files={name: digest(root / name) for name in json.loads((HERE / "pins.json").read_text())},
        python=platform.python_version(),
        dependencies={k: version(k) for k in ("numpy", "pandas", "duckdb", "pyarrow")},
        outputs={
            k: digest(out / k)
            for k in (
                "predictions.csv.gz",
                "summary.json",
                "task.json",
                "roster.csv",
                "eligibility.csv",
                "simulation.json",
            )
        },
    )
    write(out / "manifest.json", manifest)
    print(summary["reasons"], results["contrasts"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["run", "census"])
    cli.add_argument("--data", type=Path, default=Path("data"))
    cli.add_argument("--spec", type=Path)
    cli.add_argument("--out", type=Path, default=Path("dist/benchmark"))
    args = cli.parse_args()
    run(args.data, args.out, json.loads(args.spec.read_text()) if args.spec else None, args.action == "census")
