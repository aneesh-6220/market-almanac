"""Build a bounded local Study from pinned public Studio partitions."""

import argparse
from pathlib import Path

from market_almanac.workbench.spec import load_spec

from .export import export
from .panel import ROOT


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("spec", type=Path)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--root", type=Path, default=ROOT)
    args = cli.parse_args()
    try:
        if args.spec.stat().st_size > 256_000:
            raise ValueError("Specification too large")
        result = export(load_spec(args.spec), args.out, args.root)
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
    print(result["summary"], result["withheld"], args.out / "study.zip")


if __name__ == "__main__":
    main()
