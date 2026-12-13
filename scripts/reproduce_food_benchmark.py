"""Rebuild the reference task from bounded, verified public release files."""

import argparse
import json
import math
import resource
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd

from market_almanac.benchmark.population import HERE, digest
from market_almanac.data.public_bundle import install_bundle

PUBLIC = Path("apps/web/public/benchmark")


def current_is_reference():
    from market_almanac.context import release as context
    from market_almanac.globaldata import release as prices

    archives = json.loads((HERE / "archives.json").read_text())
    return all(
        (module.pinned_release() or {}).get("sha256") == archives[name]["sha256"]
        for name, module in (("prices", prices), ("context", context))
    )


def install(folder):
    # A monitoring release must never change the input vintage of this published experiment.
    for name, pin in json.loads((HERE / "archives.json").read_text()).items():
        path = folder / f"{name}.tar.gz"
        if not path.exists():
            with urlopen(pin["url"], timeout=90) as f:
                data = f.read(pin["bytes"] + 1)
            if len(data) != pin["bytes"]:
                raise ValueError("unexpected archive length")
            path.write_bytes(data)
        print(install_bundle(str(path), folder / "data", pin["sha256"]))


def compare(a, b):
    if isinstance(b, dict) and isinstance(a, dict) and a.keys() == b.keys():
        for key in b:
            compare(a[key], b[key])
    elif isinstance(b, list) and isinstance(a, list):
        for x, y in zip(a, b, strict=True):
            compare(x, y)
    elif isinstance(b, float) and math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-9):
        return
    elif a != b:
        raise ValueError(f"replication disagreement: {str(a)[:100]} vs {str(b)[:100]}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("dist/rebuild"))
    folder = parser.parse_args().folder
    folder.mkdir(exist_ok=True, parents=True)
    out = folder / "results"
    data = folder / "data"
    start = time.monotonic()
    for name, expected in json.loads((PUBLIC / "manifest.json").read_text())["outputs"].items():
        if digest(PUBLIC / name) != expected:
            raise ValueError(f"corrupt reference {name}")
    install(folder)
    python = sys.executable
    subprocess.run([python, "-m", "market_almanac.benchmark", "run", "--data", data, "--out", out], check=True)
    forecast_seconds = time.monotonic() - start
    subprocess.run(
        [python, "-m", "market_almanac.benchmark.anomaly", "--lake", data / "lake/live", "--out", out / "anomaly.json"],
        check=True,
    )
    register = subprocess.check_output(
        [
            python,
            "-m",
            "market_almanac.benchmark.prospective",
            "summary",
            "docs/benchmark/ledger",
            "--anchor",
            json.loads((PUBLIC / "prospective.json").read_text())["head"],
        ]
    )
    compare(json.loads(register), json.loads((PUBLIC / "prospective.json").read_text()))
    for name in ("summary.json", "task.json", "simulation.json", "anomaly.json"):
        compare(json.loads((out / name).read_text()), json.loads((PUBLIC / name).read_text()))
    for name in ("eligibility.csv", "roster.csv", "predictions.csv.gz"):
        pd.testing.assert_frame_equal(pd.read_csv(out / name), pd.read_csv(PUBLIC / name), rtol=1e-9, atol=1e-10)
    subprocess.run([python, "scripts/verify_food_benchmark.py", "--data", data, "--out", out], check=True)
    print(
        json.dumps(
            dict(
                total_seconds=time.monotonic() - start,
                install_and_forecast_seconds=forecast_seconds,
                peak_child_rss_native=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                platform=sys.platform,
                byte_matches={
                    p.name: digest(p) == digest(PUBLIC / p.name)
                    for p in sorted(out.iterdir())
                    if (PUBLIC / p.name).is_file()
                },
                numpy=np.__version__,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
