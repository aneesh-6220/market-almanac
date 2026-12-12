"""Offline, trusted user callbacks. The public task stays fixed when a model abstains."""

import numpy as np
import pandas as pd

from .population import MONTHS
from .statistics import weights


def weather(table, series_id, origin):
    """As-of monthly weather for external challengers, including revisions known by month end."""
    rows = table[table.series_id == series_id].copy()
    for key in ("month", "available"):
        rows[key] = pd.PeriodIndex(rows[key], freq="M")
    rows = rows[(rows.available <= origin) & (rows.month < origin)]
    if (rows.available <= rows.month).any() or rows.duplicated(["month", "available"]).any():
        raise ValueError("weather requires a unique vintage and at least one month of delay")
    if not rows.snapshot.str.fullmatch("[0-9a-f]{64}").fillna(False).all() or not rows.provider.eq("NASA POWER").all():
        raise ValueError("missing weather provenance")
    return rows.sort_values("available").drop_duplicates("month", keep="last").set_index("month").sort_index()


def challenge(model, panel, results, external=None):
    """Model receives a copy of the available price prefix and optional weather vintages."""
    test = results.loc[results.status == "scored", ["series_id", "country", "commodity", "target", "actual"]].copy()
    if test.empty or test.duplicated(["series_id", "target"]).any():
        raise ValueError("empty or duplicate keys")
    values: list[tuple[str, float | None]] = []
    for row in test.itertuples():
        u = MONTHS.get_loc(row.target)
        context = weather(external, row.series_id, MONTHS[u - 1]) if external is not None else None
        price = panel.loc[row.series_id, MONTHS[: u - 1]].copy()
        try:
            value = model(price, context)
            if value is None:
                values.append(("withheld", None))
            elif np.isfinite(value) and value > 0:
                values.append(("scored", float(value)))
            else:
                values.append(("failed", None))
        except (ArithmeticError, TypeError, ValueError, np.linalg.LinAlgError):
            values.append(("failed", None))
    test[["status", "prediction"]] = pd.DataFrame(values, index=test.index)
    if (test.status != "scored").any():
        return test, None
    return test, float(weights(test) @ np.abs(np.log(test.prediction / test.actual)))
