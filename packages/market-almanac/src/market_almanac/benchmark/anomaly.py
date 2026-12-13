"""Offline anomaly comparison, using only history up to the month being screened."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from market_almanac.analytics import shocks

SNAPSHOT = "20261118T020240_33e3d9"
SHA256 = "97194793ca4b1f032b1980ffa473c9345600b51b0325cd37c459d2aa36364e46"
EXAMPLE = "ps_f0d5ea3ff6ef122d"
SEED = 231017
TRIALS = 500
METHODS = [
    {
        "id": "mad",
        "label": "Annual MAD",
        "definition": "Investigator monthly trigger. Compare annual log growth with its earlier median and scaled MAD.",
    },
    {
        "id": "growth",
        "label": "Compound growth",
        "definition": "FAO-inspired adaptation. Blend same-month standardized 3- and 12-month compound growth (40/60).",
    },
    {
        "id": "seasonal",
        "label": "Seasonal residual",
        "definition": "WFP-inspired adaptation. Compare price with a linear trend plus month effects in residual SDs.",
    },
]


def _annual(log_p: np.ndarray, month: int) -> float:
    # Evaluate only the last point of shock-1, with the same calendar-year and recent coverage rules.
    if len(log_p) < 13 or not np.isfinite(log_p[-13]):
        return np.nan
    changes = log_p[12:] - log_p[:-12]
    valid = np.flatnonzero(np.isfinite(changes[:-1]))
    years = (month - 1 + valid - (len(changes) - 1)) // 12
    if (
        len(valid) < shocks.MIN_REFERENCE
        or len(np.unique(years)) < shocks.MIN_REFERENCE_YEARS
        or np.isfinite(log_p[-shocks.COVERAGE_WINDOW :]).sum() < shocks.COVERAGE_WINDOW * shocks.MIN_RECENT_COVERAGE
    ):
        return np.nan
    reference = changes[valid]
    center = np.median(reference)
    scale = 1.4826 * np.median(abs(reference - center))
    return float((changes[-1] - center) / scale) if scale >= shocks.SCALE_FLOOR else np.nan


def _growth(log_p: np.ndarray) -> float:
    """Nominal, equal-weight prior years within month. No annual SDG classification."""
    if len(log_p) < 61:
        return np.nan
    value = 0.0
    for k, weight in ((3, 0.4), (12, 0.6)):
        growth = np.expm1((log_p[k:] - log_p[:-k])[::-12] / k)
        ref = growth[1:][np.isfinite(growth[1:])]
        if len(ref) < 4 or not np.isfinite(growth[0]):
            return np.nan
        sd = np.std(ref, ddof=1)
        if sd < 1e-12:
            return np.nan
        value += weight * (growth[0] - np.mean(ref)) / sd
    return float(value)


def _seasonal(p: np.ndarray) -> float:
    """Estimate a trend and 12 month intercepts on strictly prior data."""
    prior = p[-121:-1]
    valid = np.isfinite(prior)
    if len(prior) < 36 or valid.mean() <= 0.7 or valid[-36:].mean() <= 0.7:
        return np.nan
    # With time relative to t, month index zero is the month under assessment.
    t = np.arange(-len(prior), 0)[valid]
    design = np.column_stack([np.eye(12)[t % 12], t / 12])
    beta, _, rank, _ = np.linalg.lstsq(design, prior[valid], rcond=None)
    if rank < 13:
        return np.nan
    sd = np.linalg.norm(prior[valid] - design @ beta) / np.sqrt(valid.sum() - rank)
    if sd <= 1e-12 * np.mean(prior[valid]):
        return np.nan
    return float((p[-1] - beta[0]) / sd)


def scores(prices: np.ndarray, month: int) -> np.ndarray:
    """Monthly prices ending at the assessment month (1..12), NaN at gaps. NaN score means withheld."""
    p = np.asarray(prices, dtype=float)
    if p.ndim != 1 or not len(p) or not 1 <= month <= 12:
        raise ValueError("Expected a nonempty monthly vector and a calendar month")
    if not np.isfinite(p[-1]) or p[-1] <= 0:
        return np.full(3, np.nan)
    p = np.where(np.isfinite(p) & (p > 0), p, np.nan)
    lp = np.log(p)
    return np.array([_annual(lp, month), _growth(lp), _seasonal(p)])


def synthetic(trials: int = TRIALS) -> list[dict]:
    """Paired paths with and without a three-month level shift. Delays use a separate balanced panel."""
    if trials < 1:
        raise ValueError("Positive trial count required")
    rng = np.random.default_rng(SEED)
    t = np.arange(123)
    rows = []
    for regime in ("Stable", "Seasonal", "Volatile", "Inflation", "Sparse", "Prior break"):
        paths = rng.normal(0, 0.16 if regime == "Volatile" else 0.035, (trials, len(t)))
        if regime == "Seasonal":
            paths += 0.25 * np.sin(2 * np.pi * t / 12)
        elif regime == "Inflation":
            paths += 0.02 * t
        elif regime == "Sparse":
            paths[rng.random(paths.shape) < 0.22] = np.nan
        elif regime == "Prior break":
            paths[:, 114:] += np.log(1.4)
        baseline, injected = [], []
        for p in 100 * np.exp(paths):
            baseline.append(scores(p[:121], 1))
            p[120:] *= 1.30
            injected.append([scores(p[: 121 + lag], lag + 1) for lag in range(3)])
        null, shift = np.array(baseline), np.array(injected)
        available = np.isfinite(null) & np.isfinite(shift[:, 0])
        matched = available.all(axis=1)
        balanced = matched & np.isfinite(shift).all(axis=(1, 2))
        for j, method in enumerate(METHODS):
            hit = shift[balanced, :, j] >= shocks.Z_TRIGGER
            delays = np.argmax(hit[hit.any(axis=1)], axis=1)
            rows.append(
                {
                    "regime": regime,
                    "method": method["id"],
                    "common": int(matched.sum()),
                    "withheld": int((~available[:, j]).sum()),
                    "detected": int((shift[matched, 0, j] >= shocks.Z_TRIGGER).sum()),
                    "false_alarms": int((null[matched, j] >= shocks.Z_TRIGGER).sum()),
                    "balanced": int(balanced.sum()),
                    "first_detection_by_lag": np.bincount(delays, minlength=3).tolist(),
                }
            )
    return rows


def _agreement(values: np.ndarray) -> dict:
    common = np.isfinite(values).all(axis=1)
    flags = values[common] >= shocks.Z_TRIGGER
    return {
        "months": len(values),
        "common": int(common.sum()),
        "unanimous": int((flags.all(axis=1) | ~flags.any(axis=1)).sum()),
        "all_flag": int(flags.all(axis=1).sum()),
        "methods": [
            {"method": m["id"], "flags": int(flags[:, j].sum()), "withheld": int((~np.isfinite(values[:, j])).sum())}
            for j, m in enumerate(METHODS)
        ],
    }


def historical(lake: Path) -> dict:
    """All Niger retail imported rice series (XOF/kg). Never infer accuracy from agreement."""
    path = lake / "partitions" / "prices" / "NER" / SNAPSHOT / "data.parquet"
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Niger partition SHA-256 mismatch")
    data = pd.read_parquet(
        path,
        filters=[
            ("commodity_name", "=", "Rice (imported)"),
            ("currency", "=", "XOF"),
            ("price_type", "=", "Retail"),
            ("unit", "=", "KG"),
        ],
    )
    months = pd.date_range("2022-06", "2025-06", freq="MS")
    panel = {}
    for sid, group in data.groupby("series_id"):
        valid = group[group.quality_flags.fillna("") == ""].sort_values("period")
        price = shocks.clean_monthly(valid.set_index("period").price)
        p = price.reindex(pd.date_range("2017-01", months[-1], freq="MS")).to_numpy()
        panel[sid] = np.array([scores(p[: i + 1], date.month) for i, date in enumerate(months, len(p) - len(months))])
    return {
        "source": "WFP Global Food Prices Database via HDX HAPI, CC BY-IGO. Adapted without endorsement.",
        "source_id": "hdx:67cde873-1e30-4f24-a4f2-77e753e99f29",
        "warning": "Descriptive agreement only. Maradi was selected in earlier work using an alert.",
        "label": "Maradi Commune, Niger · imported rice, retail (XOF/kg)",
        "series_id": EXAMPLE,
        "snapshot": SNAPSHOT,
        "sha256": SHA256,
        "start": "2022-06",
        "end": "2025-06",
        **_agreement(panel[EXAMPLE]),
        "niger_panel": {"series": len(panel), **_agreement(np.vstack(list(panel.values())))},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lake", type=Path, help="Add the historical comparison from the local pinned lake")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = {
        "version": "screen-1",
        "methods": METHODS,
        "scope": "Monthly nominal screens. Neither official FAO/WFP indicators nor estimates of humanitarian risk.",
        "intervention": "Multiply months 121 to 123 by 1.30. Control flags concern absence of this specific change.",
        "denominators": "Use common for onset detection and control flags, balanced for delays, trials for withheld.",
        "threshold": shocks.Z_TRIGGER,
        "seed": SEED,
        "trials": TRIALS,
        "synthetic": synthetic(),
        "historical": historical(args.lake) if args.lake else None,
    }
    payload = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.parent.mkdir(exist_ok=True, parents=True)
        args.out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
