"""Example extension: blend a seasonal forecast with no-change on the log scale."""

import argparse
import json
from pathlib import Path

import numpy as np

from market_almanac.benchmark.challenger import Declaration, run


def blend(prices, parameters, rng):
    latest, seasonal = prices.iloc[-1], prices.iloc[-11]
    if not np.isfinite([latest, seasonal]).all():
        return None
    weight = parameters["seasonal_weight"]
    return np.exp((1 - weight) * np.log(latest) + weight * np.log(seasonal))


CARD = Declaration(
    name="log_blend",
    inputs="monthly_price_with_gaps",
    cutoff="target_minus_two_months",
    target="nominal_local_price_per_kg",
    output="positive_point_or_none",
    features="Current cutoff and same month last year",
    resources="One local CPU, constant additional memory per prediction",
    seed=12,
    parameters={"seasonal_weight": 0.5},
)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--data", type=Path, default=Path("data"))
    cli.add_argument("--task", type=Path, default=Path("apps/web/public/benchmark/task.json"))
    cli.add_argument("--out", type=Path, default=Path("dist/log-blend.zip"))
    args = cli.parse_args()
    print(json.dumps(run(args.data, json.loads(args.task.read_text()), CARD, blend, args.out), indent=2))
