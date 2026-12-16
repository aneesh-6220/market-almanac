"""Local marginal inference stress test. See docs/benchmark/stress-protocol.md."""

import json
import math
from time import perf_counter

import numpy as np
from scipy.stats import t

from .statistics import blocks

SCENARIOS: dict[str, dict] = {
    "independent": {},
    "shared": {"shared": 0.7},
    "serial": {"rho": 0.6},
    "persistent": {"intercept": 0.5},
    "heavy": {"heavy": True},
    "small": {"countries": 3},
    "short": {"months": 18},
    "overlap": {"overlap": True},
    "incomplete": {"missing": "random"},
    "selective": {"missing": "selective"},
    "shared_overlap_heavy": {"shared": 0.7, "overlap": True, "heavy": True},
    "combined": {"shared": 0.7, "overlap": True, "heavy": True, "rho": 0.6},
}


def contributions(values, keep):
    """Monthly contributions to the equally country-weighted mean."""
    mass = keep / keep.sum(axis=2, keepdims=True)
    return (values * mass).mean(axis=1) * values.shape[2]


def panel(rng, reps, countries=17, months=42, shared=0, rho=0, intercept=0, heavy=False, overlap=False, missing=""):
    draw = (lambda shape: rng.standard_t(3, size=shape)) if heavy else rng.standard_normal
    x = draw((reps, countries, months + 25))
    if shared:
        x += shared * draw((reps, 1, months + 25))
    if rho:
        for j in range(1, x.shape[-1]):
            x[:, :, j] += rho * x[:, :, j - 1]
    values = x[:, :, -months:]
    if overlap:
        values = (values + x[:, :, -months - 1 : -1]) / 2
    if intercept:
        values += intercept * draw((reps, countries, 1))
    keep = np.ones_like(values, dtype=bool)
    if missing == "random":
        keep = rng.random(values.shape) >= 0.3
    elif missing == "selective":
        keep = (values <= 0) | (rng.random(values.shape) >= 0.5)
    keep[:, :, 0] = True
    variance = (3 if heavy else 1) * (1 / countries + shared**2) / (1 - rho**2)
    if overlap:
        variance *= (1 + rho) / 2
    shift = 0.5 * math.sqrt(variance + intercept**2 / countries)
    return contributions(values, keep), contributions(values + shift, keep), shift


def student_width(x):
    n = x.shape[1]
    return t.ppf(0.975, n - 1) * x.std(axis=1, ddof=1) / math.sqrt(n)


def circular_width(x):
    n = x.shape[1]
    matrix = np.stack([np.bincount(i, minlength=n) for i in blocks(n, 6, 999, 901)]) / n
    errors = np.abs(x @ matrix.T - x.mean(axis=1, keepdims=True))
    # p <= .05 iff at most 49 resamples meet or exceed the observed magnitude.
    return np.partition(errors, -50, axis=1)[:, -50]


def rates(rejections):
    p = float(rejections.mean())
    return {"rate": p, "mcse": math.sqrt(p * (1 - p) / len(rejections))}


def run(reps=4000):
    rng = np.random.default_rng(12142026)
    results = []
    for scenario, config in SCENARIOS.items():
        null, alternative, shift = panel(rng, reps, **config)
        for name, width in (
            ("circular6", circular_width),
            ("monthly_t", student_width),
            ("group3_t", lambda x: student_width(x.reshape(reps, 3, -1).mean(axis=2))),
        ):
            start = perf_counter()
            reject = np.abs(null.mean(axis=1)) > width(null)
            alt = alternative.mean(axis=1)
            half = width(alternative)
            size = rates(reject)
            coverage = rates(np.abs(alt - shift) <= half)
            power = rates(np.abs(alt) > half)
            accepted = 0.03 <= size["rate"] <= 0.07 and 0.93 <= coverage["rate"] <= 0.97
            if scenario == "independent":
                accepted &= power["rate"] >= 0.5
            results.append(
                dict(
                    scenario=scenario,
                    method=name,
                    size=size,
                    power=power,
                    coverage=rates(~reject),
                    shifted_coverage=coverage,
                    seconds=perf_counter() - start,
                    meets_scenario=accepted,
                )
            )
    return {"version": 2, "replications": reps, "results": results}


if __name__ == "__main__":
    print(json.dumps(run(), allow_nan=False, indent=2))
