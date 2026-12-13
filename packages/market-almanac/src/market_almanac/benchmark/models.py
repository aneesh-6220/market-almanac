"""Vectorized prefix fits. Each target u uses only labels through u−2."""

import warnings

import numpy as np

from .population import FIRST

METHODS = (
    "no_change",
    "seasonal",
    "drift",
    "median",
    "smoothing",
    "history",
    "economic",
    "world",
    "peers",
    "combined",
    "placebo",
)
CORE = {"no_change", "history", "economic"}
PENALTIES = (100, 10, 1)


def lag(x, n):
    y = np.full_like(x, np.nan, dtype=float)
    y[n:] = x[:-n]
    return y


def scaled(x):
    return np.clip(x, -0.3, 0.3) / 0.1


def features(price, cpi, world, peers):
    p = np.log(price)
    angle = np.arange(len(p)) % 12 * (2 * np.pi / 12)
    h = np.column_stack(
        (np.ones(len(p)), scaled(lag(p, 2) - lag(p, 3)), scaled(lag(p, 2) - lag(p, 5)), np.sin(angle), np.cos(angle))
    )
    c, w, m = scaled(lag(cpi, 3)), scaled(lag(world, 2)), scaled(lag(peers, 2))
    return {
        "history": h,
        "economic": np.column_stack((h, c)),
        "world": np.column_stack((h, w)),
        "peers": np.column_stack((h, m)),
        "combined": np.column_stack((h, c, w, m)),
        "placebo": np.column_stack((h, lag(c, 12))),
        "late": np.column_stack((h, lag(c, 1))),
    }


def ridge(x, y, alpha):
    """Batched expanding cross-products, intercept also shrunk towards the random walk."""
    keep = np.isfinite(x).all(axis=1) & np.isfinite(y)
    z = np.where(keep[:, None], x, 0.0)
    xx = lag(np.cumsum(z[:, :, None] * z[:, None, :], axis=0), 2)
    xy = lag(np.cumsum(z * np.where(keep, np.clip(y, -0.3, 0.3), 0)[:, None], axis=0), 2)
    n = lag(np.cumsum(keep), 2)
    beta = np.linalg.solve(xx[2:] + alpha[2:, None, None] * np.eye(x.shape[1]), xy[2:, :, None])
    pred = np.r_[np.nan, np.nan, (beta[:, :, 0] * x[2:]).sum(axis=1)]
    return np.where(n >= 18, np.clip(pred, -0.3, 0.3), np.nan), n


def tune(y, grid):
    errors = np.abs(np.stack(grid, axis=1) - y[:, None])
    valid = np.isfinite(errors).all(axis=1)
    chosen = np.full(len(y), 10)
    for u in range(FIRST, len(y)):
        val = errors[: u - 1][valid[: u - 1]][-8:]
        if len(val) >= 4:
            chosen[u] = PENALTIES[np.argmin(val.mean(axis=0))]
    return chosen


def peer_signal(panel, meta):
    """Each market has one vote. Remove all series sharing the focal market."""
    growth = np.diff(np.log(panel.to_numpy()), axis=1, prepend=np.nan)
    signals = {}
    for _, group in meta.groupby(["country", "commodity", "currency"]):
        markets = group.market_code
        g = growth[panel.index.get_indexer(group.index)]
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="All-NaN slice encountered")
            medians = {key: np.nanmedian(g[markets == key], axis=0) for key in markets.unique()}
            for sid, market in markets.items():
                other = np.array([v for k, v in medians.items() if k != market] + [np.full(g.shape[1], np.nan)])
                signals[sid] = (np.nan_to_num(np.nanmedian(other, axis=0)), np.isfinite(other).sum(axis=0))
    return signals


def forecast(price, cpi, world, peers):
    x = features(price, cpi, world, peers)
    anchor = lag(price, 2)
    y = np.log(price / anchor)
    result = {"no_change": anchor, "seasonal": lag(price, 12), "drift": anchor * (anchor / lag(price, 14)) ** (1 / 6)}
    for name in ("median", "smoothing", "base_rate"):
        result[name] = np.full(len(y), np.nan)
    for u in range(FIRST, len(y)):
        past = price[: u - 1]
        past = past[np.isfinite(past)]
        if len(past) < 12:
            continue
        result["median"][u] = np.median(past[-3:])
        smooth = np.log(past[-12])
        for value in np.log(past[-11:]):
            smooth = 0.3 * value + 0.7 * smooth
        result["smoothing"][u] = np.exp(smooth)
        available = y[: u - 1]
        result["base_rate"][u] = ((available > np.log(1.1)).sum() + 1) / (np.isfinite(available).sum() + 2)
    grid = []
    for penalty in PENALTIES:
        for arm in ("history", "economic"):
            pred, _ = ridge(x[arm], y, np.full(len(y), penalty))
            result[f"{arm}_{penalty}"] = anchor * np.exp(pred)
            if arm == "history":
                grid.append(pred)
    alpha = tune(y, grid)
    result["alpha"] = alpha
    x["matched_history"] = np.where(np.isfinite(x["economic"][:, -1:]), x["history"], np.nan)
    for arm, design in x.items():
        prediction, n = ridge(design, y, alpha)
        result[arm] = anchor * np.exp(prediction)
        if arm in METHODS:
            result[f"n_{arm}"] = n
    return result
