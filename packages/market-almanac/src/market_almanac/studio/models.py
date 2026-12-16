"""Explicit time support. Repeated market observations never increase the number of shocks."""

from itertools import combinations
from math import asin, cos, sin, sqrt

import numpy as np
import pandas as pd

from .panel import GROUP, Record


def fit(sample: pd.DataFrame, xs: list[str]) -> Record:
    if not xs or len(set(xs)) != len(xs):
        raise ValueError("Missing or duplicated regressors")
    if not sample.index.is_unique:
        raise ValueError("Repeated economic shocks. Collapse to one observation per month.")
    if len(sample) < max(36, 6 * (1 + len(xs))):
        raise ValueError("Insufficient complete months (need 36 and six per parameter)")
    X = sample[xs].to_numpy(float)
    y = sample.outcome.to_numpy(float)
    if not np.isfinite(X).all() or not np.isfinite(y).all():
        raise ValueError("Nonfinite design")
    scale = X.std(0)
    if min(scale) < 1e-8 or y.std() < 1e-8:
        raise ValueError("Insufficient variation or absorbed predictor")
    z = (X - X.mean(0)) / scale
    cond = float(np.linalg.cond(z))
    if not np.isfinite(cond) or cond > 1000:
        raise ValueError("Collinear lag design")
    vif = np.diag(np.linalg.inv(z.T @ z / len(y)))
    if max(vif) > 30:
        raise ValueError("Severe multicollinearity")
    A = np.column_stack([np.ones(len(y)), X])
    b, _, rank, _ = np.linalg.lstsq(A, y, rcond=None)
    if rank != A.shape[1] or not np.isfinite(b).all():
        raise ValueError("Unidentified design")
    resid = y - A @ b
    lever = (np.linalg.qr(A)[0] ** 2).sum(axis=1)
    if max(lever) >= 1 - 1e-9:
        raise ValueError("One month determines a coefficient")
    mse = resid @ resid / (len(y) - rank)
    cook = resid**2 * lever / (max(mse, 1e-30) * rank * (1 - lever) ** 2)
    e = pd.Series(resid, index=pd.PeriodIndex(sample.index, freq="M"))
    full = e.reindex(pd.period_range(e.index.min(), e.index.max(), freq="M"))
    adjacent = int((full.notna() & full.shift().notna()).sum())
    rho = full.autocorr() if adjacent > 2 and e.std() > 1e-12 else np.nan
    coeff = dict(zip(["intercept", *xs], b.tolist(), strict=True))
    return dict(
        n=len(sample),
        coefficients=coeff,
        cumulative=sum(coeff[k] for k in xs if k.startswith("lag_")),
        diagnostics=dict(
            condition=cond,
            max_vif=float(max(vif)),
            rank=int(rank),
            rmse=np.sqrt(np.mean(resid**2)),
            residual_ar1=rho if np.isfinite(rho) else None,
            adjacent_pairs=adjacent,
            half_rmse=[np.sqrt(np.mean(r**2)) for r in np.array_split(resid, 2)],
            max_cook=max(cook),
            influential_month=sample.index[cook.argmax()],
            max_leverage=max(lever),
            first=sample.index[0],
            last=sample.index[-1],
        ),
    )


def estimate(frame: pd.DataFrame, lags: list[str]) -> Record:
    sample = frame.dropna(subset=["outcome", *lags])
    result = fit(sample, lags)
    variants = {}
    mid = len(sample) // 2

    def check(name, rows, xs):
        try:
            v = fit(rows, xs)
            variants[name] = dict(n=v["n"], cumulative=v["cumulative"])
        except ValueError as exc:
            variants[name] = dict(withheld=str(exc))

    check("first_half", sample.iloc[:mid], lags)
    check("second_half", sample.iloc[mid:], lags)
    check("drop_influential", sample.drop(result["diagnostics"]["influential_month"]), lags)
    check("shortest_lag_only", sample, [min(lags, key=lambda k: int(k[4:]))])
    check("ten_markets", sample.loc[sample.changes >= 10], lags)
    check("mean_outcome", sample.assign(outcome=sample.mean_growth), lags)
    controls = [k for k in ["dlog_cpi", "dlog_fx"] if k in sample and not sample[k].equals(sample[lags[0]])]
    if controls:
        same = sample.dropna(subset=controls)
        check("matched_unadjusted", same, lags)
        check("with_" + "_".join(controls), same, [*lags, *controls])
    result["sensitivity"] = variants
    return result


def spatial(g):
    prices = g.pivot(index="month", columns="id", values="price")
    growth = np.log(prices).diff()
    meta = g.drop_duplicates("id").set_index("id")
    for a, b in combinations(prices.columns, 2):
        km = None
        coords = meta.loc[[a, b], ["lat", "lon"]].astype(float)
        if coords.notna().all().all():
            (x, y), (u, v) = np.radians(coords.to_numpy())
            km = 12742.0176 * asin(sqrt(min(1, sin((x - u) / 2) ** 2 + cos(x) * cos(u) * sin((y - v) / 2) ** 2)))
        gap = np.log(prices[a] / prices[b]).abs().dropna()
        aligned = growth[[a, b]].dropna()
        corr = aligned.corr().iloc[0, 1] if len(aligned) >= 12 else None
        yield dict(
            a=a,
            b=b,
            km=km,
            levels=len(gap),
            median_abs_log_gap=gap.median(),
            changes=len(aligned),
            correlation=corr,
            both_large=int((aligned.abs() >= 0.1).all(axis=1).sum()),
        )


def analyze(panel: pd.DataFrame, model: bool):
    if {*GROUP, "code"}.issubset(panel) and panel.duplicated([*GROUP, "code", "month"]).any():
        raise ValueError("Duplicate market weights")
    if panel.duplicated(["id", "month"]).any() or panel.commodity.nunique() != 1:
        raise ValueError("Repeated month or incompatible commodities")
    models = []
    withheld = []
    monthly = []
    pairs: list[Record] = []
    predictors = [k for k in panel if k.startswith(("lag_", "dlog_"))]
    lags = [k for k in predictors if k.startswith("lag_")]
    for key, g in panel.groupby(GROUP):
        group = " · ".join(key)
        by = g.groupby("month")
        if by[predictors].nunique(dropna=False).gt(1).any().any():
            raise ValueError("Conflicting country-month context")
        f = by.agg(
            reporters=("price", "count"),
            median=("price", "median"),
            changes=("dlog", "count"),
            growth=("dlog", "median"),
            mean_growth=("dlog", "mean"),
        )
        f["dispersion"] = np.log(by.price.quantile(0.75) / by.price.quantile(0.25)).where(f.reporters >= 3)
        f["outcome"] = f.growth.where(f.changes >= 5)
        f = f.join(by[predictors].first())
        f["group"] = group
        f["complete"] = f[["outcome", *lags]].notna().all(axis=1)
        monthly.append(f.reset_index())
        if g.id.nunique() <= 100 and len(pairs) + g.id.nunique() * (g.id.nunique() - 1) // 2 <= 10000:
            pairs.extend(dict(group=group, **p) for p in spatial(g))
        else:
            withheld.append(group + " · pair limit (100 markets per group, 10,000 total)")
        if model:
            try:
                models.append(dict(group=group, **estimate(f, lags)))
            except ValueError as exc:
                withheld.append(group + " · " + str(exc))
    return models, withheld, pd.concat(monthly, ignore_index=True), pd.DataFrame(pairs)
