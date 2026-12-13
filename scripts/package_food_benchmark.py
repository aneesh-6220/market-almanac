"""Assemble a deterministic archive from an allowlist of tracked research files."""

import hashlib
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

PUBLIC = Path("apps/web/public/benchmark")
paths = [
    "LICENSE",
    "README.md",
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "packages/market-almanac/src",
    "apps/api/src",
    "docs/benchmark",
    "docs/RELEASE_v1.4.md",
    "docs/DATA_SOURCES.md",
    "docs/PRICE_SHOCK_INVESTIGATOR.md",
    "exercises/retail",
    "scripts/reproduce_food_benchmark.py",
    "scripts/verify_food_benchmark.py",
    "scripts/food_paper.py",
    "tests/test_benchmark_anomaly.py",
    "tests/test_food_benchmark.py",
    "tests/test_prospective.py",
    str(PUBLIC),
]
files = subprocess.check_output(["git", "ls-files", "--", *paths], text=True).splitlines()
out = PUBLIC / "study.zip"
with ZipFile(out, "w") as archive:
    for path in sorted(files):
        if Path(path) in (out, Path("docs/benchmark/ledger.md")):
            continue
        archive.writestr(ZipInfo(path), Path(path).read_bytes(), compress_type=ZIP_DEFLATED)
print(hashlib.sha256(out.read_bytes()).hexdigest(), out)
