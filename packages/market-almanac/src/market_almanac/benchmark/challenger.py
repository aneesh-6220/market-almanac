"""Trusted local price-only challenger on the fixed Retail 1.0 task or a validated subset."""

import hashlib
import inspect
import json
import math
import platform
from collections.abc import Callable
from importlib.metadata import version
from numbers import Real
from pathlib import Path
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from .__main__ import generate, validate
from .population import HERE, MONTHS, digest, load
from .statistics import weights


class Declaration(BaseModel):
    """User declares resources and assumptions. Execute only trusted Python on your own machine."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,50}$")
    inputs: Literal["monthly_price_with_gaps"]
    cutoff: Literal["target_minus_two_months"]
    target: Literal["nominal_local_price_per_kg"]
    output: Literal["positive_point_or_none"]
    features: str = Field(min_length=3, max_length=500)
    resources: str = Field(min_length=3, max_length=500)
    seed: int = Field(ge=0, le=2**32 - 1)
    parameters: dict[str, int | float | str | bool]


Method = Callable[[pd.Series, dict, np.random.Generator], float | None]


def _scores(frame):
    """Weight within support, never mix supports in one comparison."""
    if frame.empty:
        return None
    w = weights(frame)
    if not np.isclose(w.sum(), 1):
        raise ValueError("invalid task weights")
    scores = {}
    for key in ("challenger", "no_change", "history", "economic"):
        error = np.log(frame[key]) - np.log(frame.actual)
        if not np.isfinite(error).all():
            raise ValueError("invalid matched prediction")
        scores[key] = dict(mae=float(w @ error.abs()), bias=float(w @ error), rmse=math.sqrt(w @ error**2))
    return scores


def _evaluate(card: Declaration, method: Method, rows, panel):
    if rows.empty or rows.duplicated(["series_id", "target"]).any() or rows.status.eq("failed").any():
        raise ValueError("empty, duplicate or failed reference task")
    values = []
    for record in rows.itertuples():
        u = MONTHS.get_loc(record.target)
        if u < 2 or record.cutoff != str(MONTHS[u - 2]) or record.origin != str(MONTHS[u - 1]):
            raise ValueError("invalid forecast origin or cutoff")
        prefix = panel.loc[record.series_id, MONTHS[: u - 1]].copy()
        key = f"{card.seed}:{record.series_id}:{record.target}".encode()
        rng = np.random.default_rng(int.from_bytes(hashlib.sha256(key).digest(), "big"))
        try:
            value = method(prefix, card.parameters.copy(), rng)
            if value is None:
                values.append(("withheld", None))
            elif isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
                values.append(("predicted", float(value)))
            else:
                values.append(("invalid", None))
        except Exception as exc:
            # Keep failures in the denominator. Do not serialize arbitrary exception messages.
            values.append(("failed:" + type(exc).__name__, None))
    result = rows.copy()
    result[["decision", "challenger"]] = pd.DataFrame(values, index=result.index)
    reference = result.status.eq("scored")
    available = result.challenger.notna()
    common = result[reference & available]
    scores = _scores(common)
    counts = dict(
        scheduled=len(rows),
        reference=int(reference.sum()),
        common=len(common),
        predicted=int(available.sum()),
        predicted_with_actual=int((available & rows.actual.notna()).sum()),
    )
    return result, dict(
        **counts,
        decisions=result.decision.value_counts().to_dict(),
        reference_reasons=result.reason.value_counts().to_dict(),
        common_support=scores,
        full_reference=scores if len(common) == counts["reference"] else None,
    )


def run(data: Path, task: dict, card: Declaration, method: Method, out: Path) -> dict:
    """Register one stateless function for this run. Its source goes into the local archive."""
    source = inspect.getsource(method)
    _, roster, panel, economic = load(data)
    meta = roster[roster.reason == "eligible"]
    task = validate(task, meta)
    rows = pd.DataFrame(generate(meta, panel, economic, task))
    population = meta[meta.country.isin(task["countries"]) & meta.commodity.isin(task["commodities"])]
    if len(rows) != len(population) * len(pd.period_range(task["start"], task["end"], freq="M")):
        raise ValueError("incomplete forecast schedule")
    result, scores = _evaluate(card, method, rows, panel)

    def encode(obj):
        return (json.dumps(obj, allow_nan=False, indent=2, sort_keys=True) + "\n").encode()

    payload = {
        "predictions.csv": result.to_csv(index=False).encode(),
        "task.json": encode(task),
        "method.json": encode(card.model_dump()),
        "callback.txt": source.encode(),
        "scores.json": encode(scores),
        "archives.json": (HERE / "archives.json").read_bytes(),
    }
    manifest = dict(
        schema="ma-retail-challenger/1",
        interpretation="Exploratory only. Revised retrospective data with assumed delay. No inference.",
        weighting="Equal countries, then commodities, series and matched months. Errors in log price.",
        notice="WFP via HDX CC BY-IGO adaptation without endorsement. IMF and World Bank terms. "
        "See apps/web/public/benchmark/NOTICE.txt before distributing any files.",
        inputs={path: digest(data / path) for path in json.loads((HERE / "pins.json").read_text())},
        code={
            file: digest(HERE / file)
            for file in ("__main__.py", "challenger.py", "models.py", "population.py", "statistics.py")
        },
        python=platform.python_version(),
        software={k: version(k) for k in ("numpy", "pandas", "duckdb", "pyarrow", "pydantic")},
        files={name: hashlib.sha256(contents).hexdigest() for name, contents in payload.items()},
    )
    out.parent.mkdir(exist_ok=True, parents=True)
    with ZipFile(out, "x", compression=ZIP_DEFLATED) as archive:
        for name, contents in payload.items():
            archive.writestr(name, contents)
        archive.writestr("manifest.json", encode(manifest))
    return scores
