"""Input authentication and pre-outcome census of every archived series."""

import hashlib
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).parent
MONTHS = pd.period_range("2017-01", "2026-06", freq="M")
FIRST = MONTHS.get_loc("2023-01")
CUT = FIRST - 2  # last observable price in December 2022
WORLD = {"Maize": "wb.pink.maize", "Rice (imported)": "wb.pink.rice_thai_5"}


def digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


# Exporting the full economic bundle re-encoded all 138,977 identical records.
LOCAL_ENCODING = "9843f66bad693688d405e9c1840aab80e1684e6b67d9ce108e0237be3a065d12"
PUBLIC_ENCODING = "0cb72f88321ecf9dd7ebeefbe063790cd389777c21ec27a2772319f1335ea825"


def inputs(root: Path):
    files = []
    for name, expected in json.loads((HERE / "pins.json").read_text()).items():
        path = root / name
        accepted = {expected, LOCAL_ENCODING} if expected == PUBLIC_ENCODING else {expected}
        if digest(path) not in accepted:
            raise ValueError(f"snapshot mismatch: {path}")
        files.append(str(path))
    return files[:-1], files[-1]


def changes(table: pd.DataFrame, key: str) -> np.ndarray:
    """Three-month changes across four consecutive observations on a common base."""
    rows = table.loc[table.series_key == key].set_index("month").reindex(MONTHS)
    v = rows.value.where(lambda x: (x > 0) & np.isfinite(x))
    valid = v.rolling(4).count() == 4
    if key.startswith("imf.cpi_headline."):
        base = rows.reference_period.replace("", np.nan)
        for lag in (1, 2, 3):
            valid &= base.eq(base.shift(lag)) & base.notna()
    elif key not in WORLD.values():
        raise ValueError("unsupported definition")
    return np.log(v / v.shift(3)).where(valid).to_numpy(float)


def load(root: Path, *, census=False):
    prices, context = inputs(root)
    with duckdb.connect(config={"threads": 2, "memory_limit": "320MB"}) as db:
        db.execute("set timezone='UTC'")
        db.read_parquet(prices).create_view("p")
        inventory = db.sql("""select country_iso3 as country,count(*) as observations,
             count(distinct series_id) as series, count(distinct market_code) as markets,
             count(*) filter(where price_flag!='actual') as non_actual,
             count(*) filter(where price<=0 or not isfinite(price)) as invalid_price
             from p group by all order by 1""").df()
        end = "2022-11-01" if census else "2026-06-01"
        rows = db.execute(
            """select country_iso3 as country,series_id,commodity_name as commodity,
            market_code,market_name,currency,lat,lon,period,price,
            price_flag='actual' and quality_flags='' and isfinite(price) and price>0
            and reference_period_end < period+interval 2 month as ok
            from p where commodity_name in ('Maize','Rice (imported)') and price_type='Retail'
            and unit='KG' and period<=? order by series_id, period""",
            [end],
        ).df()
        macro = db.execute(
            """select series_key,period,value,reference_period from read_parquet(?)
            where (series_key like 'imf.cpi_headline.%' or series_key in ('wb.pink.rice_thai_5','wb.pink.maize'))
            and period<=?""",
            [context, "2022-10-01" if census else end],
        ).df()
    macro["month"] = macro.period.dt.to_period("M")
    economic = {k: changes(macro, k) for k in macro.series_key.unique()}
    rows["month"] = rows.period.dt.to_period("M")
    identity = ["country", "commodity", "currency", "market_code", "market_name", "lat", "lon"]
    first = rows.drop_duplicates("series_id").set_index("series_id")[identity]
    stable = rows[identity].eq(first.reindex(rows.series_id).set_axis(rows.index)).all(axis=1)
    rows["valid"] = stable & rows.ok.fillna(False) & ~rows.duplicated(["series_id", "month"], keep=False)
    prices_by_id = rows[rows.valid].pivot(index="series_id", columns="month", values="price")
    panel = prices_by_id.reindex(index=first.index, columns=MONTHS)
    before = rows[rows.month <= MONTHS[CUT]]
    meta = first.loc[before.series_id.unique()].copy()
    meta["months"] = panel.loc[meta.index].iloc[:, : CUT + 1].count(axis=1)
    meta["cpi_changes"] = [
        np.isfinite(economic.get(f"imf.cpi_headline.{c}", np.array([]))[:CUT]).sum() for c in meta.country
    ]
    meta["reason"] = np.select(
        [
            meta.currency.isin(["SLL", "SLE", "SLS"]) | ((meta.country == "MWI") & (meta.currency != "MWK")),
            meta.index.isin(rows.loc[(rows.month <= MONTHS[CUT]) & ~stable, "series_id"]),
            meta.months < 48,
            meta.cpi_changes < 48,
        ],
        ["currency_review", "identity_review", "short_or_gappy", "insufficient_cpi"],
        default="eligible",
    )
    for reason in ["eligible", "currency_review", "identity_review", "short_or_gappy", "insufficient_cpi"]:
        inventory[reason] = (
            inventory.country.map(meta[meta.reason == reason].country.value_counts()).fillna(0).astype(int)
        )
    inventory["outside_scope_or_late"] = inventory.series - inventory.country.map(meta.country.value_counts()).fillna(
        0
    ).astype(int)
    return inventory, meta, panel, economic
