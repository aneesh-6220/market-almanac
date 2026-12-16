"""Write a portable research package without starting an application or database."""

import hashlib
import json
import platform
from html import escape
from importlib.metadata import version
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from market_almanac.experiments.runner import code_provenance
from market_almanac.workbench.spec import ResearchSpec

from .models import analyze
from .panel import ROOT, Record, build, discover

DEFINITIONS = {
    "month": "WFP label month YYYY-MM. Source intervals may straddle calendar months",
    "id": "WFP series ID within country snapshot",
    "country": "ISO3",
    "market": "Market label",
    "code": "Market code",
    "type": "Price type",
    "currency": "Local price currency",
    "flag": "Source aggregation flag",
    "unit": "Local reporting unit",
    "lat": "Latitude degrees",
    "lon": "Longitude degrees",
    "commodity": "Exact WFP product",
    "price": "Reported local price per unit",
    "reason": "Reason price is absent",
    "log_price": "Natural log of price",
    "dlog": "Current minus previous calendar log price",
    "pct": "100 times monthly price ratio minus 100",
    "yoy": "100 times 12-month price ratio minus 100",
    "ma3": "Three consecutive prices averaged through t",
    "sd12": "Sample SD of twelve consecutive monthly log changes",
    "index100": "100 times price divided by first observed in-window price",
    "relative": "dlog minus dlog_cpi. Observed relative change only",
    "cpi": "IMF national headline CPI index",
    "food": "IMF food and non-alcoholic beverage CPI index",
    "fx": "IMF average domestic currency per USD",
    "world": "Pink Sheet quotation USD per metric ton, see mapping",
}


def definition(k: str) -> str:
    if k.startswith("lag_"):
        return f"Exposure log change {k[4:]} calendar months earlier (dataset.exposure)"
    if k.startswith("dlog_"):
        return f"Monthly log change in {k[5:]}, missing across base breaks"
    return DEFINITIONS[k]


def write(path: Path, data) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False, ensure_ascii=False) + "\n")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def figure(f: pd.DataFrame) -> str:
    """Common scale small multiples. A missing month leaves a gap."""
    groups = f.groupby("group")
    title = "Median monthly log change by reporting group"
    m = max(0.01, float(f.growth.abs().max()))
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {80 + 150 * len(groups)}" role="img">',
        f'<title>{title}</title><rect width="100%" height="100%" fill="white"/>',
        '<g font-family="sans-serif" fill="#16353d" font-size="14">',
        f'<text x="20" y="27" font-size="20">{title}</text>',
        '<text x="20" y="50">Available reporters · local nominal prices · blanks indicate missing changes</text>',
    ]
    for i, (name, g) in enumerate(groups):
        y = 150 + 150 * i
        svg.extend(
            [
                f'<text x="20" y="{y - 66}">{escape(str(name))} · {g.month.iloc[0]} to {g.month.iloc[-1]}</text>',
                f'<path stroke="#809998" d="M90 {y}h780"/>',
                f'<text x="20" y="{y - 45}">{m:.3f}</text><text x="20" y="{y + 50}">−{m:.3f}</text>',
            ]
        )
        for j, value in enumerate(g.growth):
            if pd.notna(value):
                x = 90 + (j + 0.5) * 780 / len(g)
                svg.append(f'<path stroke="#06756b" stroke-width="3" d="M{x:.2f} {y}v{-50 * value / m:.3f}"/>')
    return "".join(svg) + "</g></svg>"


def report(result: Record) -> str:
    spec = result["spec"]
    d = spec["dataset"]
    summary = result["summary"]
    lines = [
        f"# {escape(spec['title'])}",
        "",
        escape(spec["question"]),
        "",
        escape(spec["estimand"]),
        "",
        f"{d['commodity']} · {d['start']} to {d['end']} · edition {d['release']}.",
        f"{summary['series']} eligible series, {summary['observed']} observed prices in {summary['rows']} slots.",
        "",
        "![Monthly changes](growth.svg)",
        "",
        "Exploratory only. Price intervals may straddle label months. Gaps remain missing. "
        "The latest period can be partial. Series weights and reporting composition can change. "
        "Cross-market dependence and common shocks preclude treating rows as independent.",
        "",
        "See selection.csv for decisions and monthly.csv for denominators. "
        "Pairs use great-circle separation in km, with no trade-route interpretation. "
        "Inspect all comparisons together. No inference, causal interpretation or national index.",
        "",
    ]
    if result["models"]:
        lines.extend(
            [
                f"OLS on monthly median market log changes versus {d['exposure']} log changes. "
                "One row per month with at least five changes. Intercept included. "
                "World quotes differ in grade, stage, currency and geography. "
                "Coefficient sums describe a fitted lag profile only. See result.json for diagnostics.",
                "",
                "| Group | Months | Sum of slopes | Largest Cook distance month |",
                "|---|---:|---:|---|",
            ]
        )
        for m in result["models"]:
            lines.append(
                f"| {m['group']} | {m['n']} | {m['cumulative']:.6f} | {m['diagnostics']['influential_month']} |"
            )
    lines.extend(
        [
            "",
            *["Withheld · " + x for x in result["withheld"]],
            "",
            "Use the recorded Git revision, uv.lock and reproduce.py. Read sources.json for citations and terms. "
            "AI-assisted software and report. No independent human review claimed.",
        ]
    )
    return "\n".join(lines) + "\n"


def export(spec: ResearchSpec, out: Path, root: Path = ROOT) -> Record:
    panel, decisions, lineage = build(spec, root)
    models, withheld, monthly, pairs = analyze(panel, spec.study_type == "associational")
    summary = dict(
        rows=len(panel),
        series=int(panel.id.nunique()),
        observed=int(panel.price.count()),
        candidates=len(decisions),
        missing=panel.isna().sum().to_dict(),
        pairs=len(pairs),
    )
    raw = spec.model_dump(mode="json", exclude_unset=True)
    raw.update(
        spec_version=spec.spec_version,
        dataset=spec.dataset.model_dump(mode="json") if spec.dataset else None,
        population=spec.population.model_dump(
            include={"countries", "price_types", "min_observations", "min_coverage", "require_coordinates"}
        ),
    )
    result = dict(
        spec=raw,
        spec_hash=spec.spec_hash(),
        summary=summary,
        models=models,
        withheld=withheld,
        status="exploratory · inference withheld",
    )
    out.mkdir(parents=True, exist_ok=False)
    write(out / "spec.json", raw)
    write(out / "result.json", result)
    write(out / "dictionary.json", {k: definition(k) for k in panel})
    write(out / "sources.json", dict(index=discover(root), series=lineage))
    write(
        out / "environment.json",
        dict(
            python=platform.python_version(),
            code=code_provenance(),
            packages={k: version(k) for k in ("pandas", "numpy", "pyarrow", "pydantic", "scipy", "statsmodels")},
        ),
    )
    for name, table in [("panel", panel), ("selection", decisions), ("monthly", monthly), ("pairs", pairs)]:
        if len(table):
            table.to_csv(out / (name + ".csv"), index=False)
    panel.to_parquet(out / "panel.parquet", index=False)
    panel.groupby("id").agg(
        observed=("price", "count"),
        changes=("dlog", "count"),
        median=("dlog", "median"),
        sd=("dlog", "std"),
        p10=("dlog", lambda x: x.quantile(0.1)),
        p90=("dlog", lambda x: x.quantile(0.9)),
    ).to_csv(out / "distribution.csv")
    panel.groupby(["id", panel.month.str[-2:]]).dlog.agg(["count", "median"]).to_csv(out / "seasonal.csv")
    (out / "growth.svg").write_text(figure(monthly))
    (out / "report.md").write_text(report(result))
    (out / "reproduce.py").write_text('''"""Run from the recorded repository checkout after uv sync --frozen."""
import subprocess
import sys
from pathlib import Path

subprocess.run([sys.executable, "-m", "market_almanac.studio", str(Path(__file__).with_name("spec.json")),
                "--out", "reproduced"], check=True)
''')
    write(
        out / "datapackage.json",
        dict(
            name=spec.id,
            resources=[
                dict(name=f.stem + "-" + f.suffix[1:], path=f.name, format=f.suffix[1:], bytes=f.stat().st_size)
                for f in sorted(out.iterdir())
                if f.suffix in (".csv", ".parquet")
            ],
        ),
    )
    files = sorted(out.iterdir())
    if sum(f.stat().st_size for f in files) > 350_000_000:
        raise ValueError("Package size exceeds local limit")
    write(out / "manifest.json", dict(sha256={f.name: digest(f) for f in files}, spec_hash=spec.spec_hash()))
    with ZipFile(out / "study.zip", "x", compression=ZIP_DEFLATED) as z:
        for f in [*files, out / "manifest.json"]:
            z.write(f, f.name)
    return result
