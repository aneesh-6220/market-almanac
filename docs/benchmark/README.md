# Retail food-price benchmark 1.0

[Draft paper](paper.md) · [Design checkpoint](protocol.md) · [Anomaly screens](anomaly.md) · [Prospective pilot](prospective.md) · [Walkthrough](learning.md) · [Readiness and contribution record](readiness.md)

One focal question asks whether delayed headline CPI helps predict maize and imported rice.
Across 10,289 matched historical forecasts, it slightly worsened error relative to history.
The marginal block test over-rejects in simulation. Treat its ranges as descriptive.
The [January 2027 register](ledger/00000001.json) is a separate three-series pilot.

## Rebuild from the repository root or extracted study.zip

Use uv and Python 3.12 on macOS or Linux. No service, provider account, database or web build
is required. The lock covers the shared Python package including legacy app dependencies.
The ZIP contains research sources, the Python package, tests for this task, release
descriptors, outputs and source notices. Original inputs stay in two public versioned releases.

```sh
uv sync --frozen --python 3.12
export DATABASE_URL=sqlite:///./dist/reproduction.db
uv run --frozen python scripts/reproduce_food_benchmark.py
uv run --frozen python scripts/food_paper.py
MARKET_ALMANAC_REAL_DATA_DIR=dist/rebuild/data uv run --frozen pytest tests/test_food_benchmark.py tests/test_prospective.py tests/test_benchmark_anomaly.py
```

The master script retrieves at most 29,489,666 and 860,620 archive bytes plus a one-byte
overflow check per file, verifies SHA-256, installs into dist/rebuild/data without overwriting
conflicting snapshots, rebuilds all archived forecast rows and screening counts, checks the
register and compares results before independently refitting primary models. For offline use
place the exact releases in dist/rebuild/prices.tar.gz and context.tar.gz first. Existing
older snapshots elsewhere are ignored. Use a fresh --folder if a previous bundle conflicts.
The reference run on Apple Silicon with cached archives took about 18 s and peak child RSS
was 304,087,040 bytes. This work belongs offline. Production serves precomputed static files.
The FastAPI health check adds revision and worker peak memory headers on Render. Startup and query logic are unchanged.

* [WFP via HDX HAPI, global-prices-v2](https://github.com/aneesh-6220/market-almanac/releases/tag/global-prices-v2), CC BY-IGO. Adaptation without endorsement. SHA-256 `e736b0279b3a0b983e079448c9bfd0bdeedf9e28294f9dc05e2e3b9b650f7540`.
* [IMF and World Bank, economic-context-v2](https://github.com/aneesh-6220/market-almanac/releases/tag/economic-context-v2), SHA-256 `2cc2eac8e49f67682854026c9a6cf8f5e47b4892a978162f957475c4fd1b8820`. See [existing operator attestation](../RELEASE_v1.4.md), [source restrictions](../DATA_SOURCES.md) and [notices](../../apps/web/public/benchmark/NOTICE.txt). These inputs retain provider-specific conditions and third-party notices. Code is MIT. The data are provider-derived archives, not pristine survey returns.
* [Manifest](../../apps/web/public/benchmark/manifest.json) pins each input and generated table.
  The pre-bundle context file has SHA-256 9843f66bad693688d405e9c1840aab80e1684e6b67d9ce108e0237be3a065d12.
  We checked equality of all 138,977 rows across five fields after ordering by key and month.
  The public encoding is the canonical reproduction input. No other encodings are accepted.

## Run a subset or add a method

For the default CLI paths, install the pinned files at data/ with the two commands below.
Alternatively pass `--data dist/rebuild/data` to both benchmark commands after the master run.
Keep local database isolation even if a development environment file exists.

```sh
export MARKET_ALMANAC_MODE=live DATABASE_URL=sqlite:///./dist/reproduction.db
uv run --frozen market-almanac global install-prices
uv run --frozen market-almanac context install
uv run --frozen python -m market_almanac.benchmark census --out dist/census
uv run --frozen python -m market_almanac.benchmark run --spec study.json --out dist/custom
```

Export study.json from /workbench/benchmark or copy [task.json](../../apps/web/public/benchmark/task.json).
Choose unique arrays of country codes, exact commodities and reported methods. Retain
no_change, history and economic. Start and end are inclusive target months. All arms still run to
retain common support. Only the exact reference task reports bootstrap ranges. The simulation always describes
the reference calendar. Subsets are exploratory. Use an empty output folder per run.

For a minimal synthetic example after installing dependencies, run
`uv run --frozen python -m market_almanac.benchmark.anomaly`. A forecast example follows.

```python
import numpy as np
from market_almanac.benchmark.models import forecast

prices = 100 * np.exp(0.01 * np.arange(114))
zeros = np.zeros_like(prices)
assert forecast(prices, zeros, zeros, zeros)["no_change"][72] == prices[70]
```

For a challenger use a trusted Python callback. It sees the local monthly series through u−2
and optional weather through u−2 available by u−1. A callback must avoid access to other
sources outside that information set. The evaluation harness does not sandbox Python.

```python
from pathlib import Path
import pandas as pd
from market_almanac.benchmark.population import load
from market_almanac.benchmark.extensions import challenge

_, _, panel, _ = load(Path("dist/rebuild/data"))
rows = pd.read_csv("dist/rebuild/results/predictions.csv.gz")
predictions, mae = challenge(lambda prefix, weather: prefix.iloc[-1], panel, rows)
print(mae)
```

A missing prediction or exception handled by the adapter blocks the aggregate. Other exceptions
abort. An optional external DataFrame supplies series_id, month and available (YYYY-MM),
provider (NASA POWER), snapshot (SHA-256), and measured variables. The adapter selects the last
known vintage per calendar month. Users must authenticate the source file and mapping before
use. No common weather panel is claimed. See Atlas for previous weather work.

## Public data dictionary and audit scope

Use GET /benchmark/ followed by these filenames, or read apps/web/public/benchmark directly.
Read the manifest before consuming files. Index by series_id and target, never join on market name.

| File | Interpretation |
|---|---|
| eligibility.csv | Country census, including outside scope or first reported too late, quality and mutually exclusive screening reasons |
| roster.csv | Candidate identifiers, exact commodity, currency, location, valid months, CPI changes and first disqualification |
| predictions.csv.gz | Scheduled rows, target/issue/cutoff months, status, first blocking reason, actual and method predictions in nominal local currency/kg. Empty means unavailable. Never score unpaired rows. |
| task.json | Version, population, windows and methods |
| summary.json | Scored counts, log-scale MAE/RMSE/bias, fractional skill, intervals, diagnostics and country by commodity means. Null if no common observations. |
| simulation.json | Persistence, standardized shift, marginal rejection rate |
| anomaly.json | Synthetic paired hit, control flag, delay and withholding counts and Niger agreement |
| prospective.json | Register view and first-observation summary with minimum maturity rule |

In predictions, cpi and world_change are trailing three-month log changes at the respective
cutoffs. growth3 uses the local cutoff. peer_change is one month with peer_count distinct
other markets. alpha is the common penalty, n_history and n_economic are mature pairs,
numeric suffixes are fixed-penalty fits, late adds one month CPI delay, matched_history
uses CPI-supported training, and base_rate is (past increases above 10% + 1)/(mature pairs + 2).
Chronological screening status is assigned after any numerical failure, then target availability,
local inputs, external inputs, and fit sufficiency. Missing prices never become zero.

The independent [script](../../scripts/verify_food_benchmark.py) uses Python dictionaries,
PyArrow and augmented least squares. It recalculates source observations, cutoffs, eligibility
counts within the selected roster, matched keys, features, tuning, primary fits, errors and
both weighted deltas. It assumes the roster and complete world coverage. It does not rederive
source ingestion, roster selection, secondary methods, uncertainty or the pilot. Platform
tolerances are 1e-10 absolute and 1e-9 relative. Code separation is distinct from human review.

Edit paper.md.in, then regenerate paper.md and loss.svg with scripts/food_paper.py.
The version-specific narrative needs review if any result changes.
