"""Paired summaries and shared-calendar block diagnostics."""

import numpy as np
import pandas as pd


def weights(rows):
    # Equal mass at each observed level, independent of reporting frequency.
    per_series = rows.groupby("series_id").target.transform("size")
    per_cell = rows.groupby(["country", "commodity"]).series_id.transform("nunique")
    per_country = rows.groupby("country").commodity.transform("nunique")
    return 1 / (per_series * per_cell * per_country * rows.country.nunique())


def holm(p):
    order = np.argsort(p)
    return np.minimum(1, np.maximum.accumulate(np.array(p)[order] * np.arange(len(p), 0, -1)))[np.argsort(order)]


def blocks(n, length, draws, seed):
    starts = np.random.default_rng(seed).integers(n, size=(draws, (n + length - 1) // length))
    return ((starts[:, :, None] + np.arange(length)) % n).reshape(draws, -1)[:, :n]


def inference(monthly, length=6):
    base = monthly.mean(axis=0)
    boot = monthly[blocks(len(monthly), length, 4000, 138)].mean(axis=1)
    lo, hi = np.quantile(boot, [0.025, 0.975], axis=0)
    p = (1 + (np.abs(boot - base) >= np.abs(base)).sum(axis=0)) / 4001
    return [
        dict(baseline=name, delta=base[j], low=lo[j], high=hi[j], holm=adj)
        for j, (name, adj) in enumerate(zip(("history", "no_change"), holm(p), strict=True))
    ]


def simulation():
    """Paired loss differential with shared month, country dynamics and overlapping innovations."""
    rng = np.random.default_rng(945)
    out = []
    n = 42
    ids = blocks(n, 6, 999, 901)
    matrix = np.stack([np.bincount(i, minlength=n) for i in ids]) / n
    for rho in (0, 0.6):
        shocks = rng.standard_t(3, size=(1000, 17, n + 25)) + 0.7 * rng.standard_t(3, size=(1000, 1, n + 25))
        for t in range(1, n + 25):
            shocks[:, :, t] += rho * shocks[:, :, t - 1]
        panel = (shocks[:, :, -n:] + shocks[:, :, -n - 1 : -1]).mean(axis=1) / 2
        panel /= panel.std()
        mean = panel.mean(axis=1)
        residuals = matrix @ panel.T - mean
        for effect in (0, 0.25, 0.5):
            rate = float(((1 + (np.abs(residuals) >= np.abs(mean + effect)).sum(axis=0)) / 1000 <= 0.05).mean())
            out.append(dict(rho=rho, shift_sd=effect, rejection_rate=rate))
    return out


def summarize(rows, methods, months, *, reference=False):
    if rows.duplicated(["series_id", "target"]).any():
        raise ValueError("duplicate forecast keys")
    if (rows.status == "failed").any():
        raise ValueError("model failure, inspect predictions before publishing")
    r = rows[rows.status == "scored"].copy()
    if r.empty:
        raise ValueError("no matched observations")
    w = weights(r)
    errors = np.log(r[methods].div(r.actual, axis=0))
    if not np.isfinite(errors).all().all():
        raise ValueError("invalid matched sample")
    loss = errors.abs()
    mae = w @ loss
    scores = [
        dict(
            name=k,
            mae=mae[k],
            rmse=np.sqrt(w @ errors[k] ** 2),
            bias=w @ errors[k],
            skill=1 - mae[k] / mae.no_change if mae.no_change else None,
        )
        for k in methods
    ]
    groups = []
    for (iso, food), g in rows.groupby(["country", "commodity"]):
        z = g[g.status == "scored"]
        values = {k: None for k in ("history", "economic", "no_change")}
        if len(z):
            values.update((weights(z) @ loss.loc[z.index]).to_dict())
        groups.append(
            dict(
                country=iso,
                commodity=food,
                series=g.series_id.nunique(),
                n=len(z),
                scored_months=sorted(z.target.unique().tolist()),
                **{k: values[k] for k in ("history", "economic", "no_change")},
            )
        )
    d = loss.economic - loss.history
    pair = pd.DataFrame(dict(history=d, no_change=loss.economic - loss.no_change))
    monthly = pair.mul(w, axis=0).groupby(r.target).sum().reindex(months, fill_value=0).to_numpy() * len(months)

    def compare(a, b):
        change = np.abs(np.log(r[a] / r.actual)) - np.abs(np.log(r[b] / r.actual))
        z = r[change.notna()]
        return dict(n=len(z), delta=weights(z) @ change.loc[z.index] if len(z) else None)

    def omit(key):
        result = {}
        for value in r[key].unique():
            z = r[r[key] != value]
            if len(z):
                result[value] = weights(z) @ d.loc[z.index]
        return result

    impact = (d * w).abs().idxmax()
    growth = np.abs(r.growth3) >= 0.10
    robust = dict(
        omit_country=omit("country"),
        omit_month=omit("target"),
        equal_rows=d.mean(),
        largest=dict(series_id=r.series_id[impact], target=r.target[impact], contribution=d[impact] * w[impact]),
        capped=w @ (loss.economic.clip(upper=0.2) - loss.history.clip(upper=0.2)),
        penalties={k: compare(f"economic_{k}", f"history_{k}") for k in (1, 10, 100)},
        later_cpi=compare("late", "history"),
        matched_training=compare("economic", "matched_history"),
        regimes={
            k: dict(n=len(z), delta=weights(z) @ d.loc[z.index] if len(z) else None)
            for k, z in [("large", r[growth]), ("small", r[~growth])]
        },
    )
    # Never extrapolate the reference resampling design to a Workbench subset.
    if reference and len(months) == 42:
        robust["blocks"] = {k: inference(monthly, k) for k in (3, 12)}
        contrasts = inference(monthly)
    else:
        contrasts = [dict(baseline=name, delta=w @ pair[name]) for name in pair.columns]
    return dict(
        methods=scores,
        contrasts=contrasts,
        groups=groups,
        robustness=robust,
        scored_series=r.series_id.nunique(),
        scored_countries=r.country.nunique(),
        brier=w @ (r.base_rate - (r.actual > 1.1 * r.no_change).astype(float)) ** 2,
    )
