# Extending Retail locally

This AI-assisted example registers a separate exploratory challenger against Retail 1.0. It leaves the fixed results, ledgers and original replication ZIP untouched. Use a fresh checkout and the versioned inputs in the [reproduction guide](README.md). Keep the previous edition for pilot replay.

```sh
uv sync --frozen --python 3.12
export DATABASE_URL=sqlite:///:memory:
# After the reference reproduction installed the two frozen releases
.venv/bin/python scripts/retail_challenger.py --data dist/rebuild/data --out dist/blend.zip
.venv/bin/python scripts/check_retail_blend.py dist/blend.zip
.venv/bin/python -m market_almanac.benchmark.stress > dist/stress.json
.venv/bin/python -m market_almanac.benchmark.pilot_audit --data dist/rebuild/data \
  --anchor 75e802f84aeec00ddf1b4018c38df74a154bbe40b75fd5fa4f826938a4babe64
.venv/bin/pytest tests/test_retail_extensions.py tests/test_prospective.py
```

## Register one method per local run

Copy [the example](../../scripts/retail_challenger.py) to your own file. Edit the function and declaration. Pass a JSON task from Workbench → Benchmark via `--task`. Choose a new output path. The public Python entry point is `market_almanac.benchmark.challenger.run(data, task, card, method, out)`. The validated task selects eligible countries, exact products and an inclusive range of monthly targets. Baselines are required. The SDK authenticates archived inputs and recreates the original schedule before calling the extension once per series and target.

For target month u the callback receives a fresh monthly price Series from January 2017 through u−2 inclusive, a dictionary of parameters and a NumPy generator seeded by the declared seed, series and target. The issue month is u−1. Keep missing months in place. These are retrospective revised values with a release assumption. No realtime data claim is possible. Return one finite positive nominal local price per kg, or None for abstention. A missing prediction, invalid result or exception appears in the schedule even when the target itself is unavailable. A reference fit failure aborts execution. Resources are declared, not enforced. Only run trusted stateless local functions without outside data, side effects or hidden globals. The archive includes function source as text, which can contain private material. Preserve the defining Python file and its imports separately. No Python upload or execution service exists.

The ZIP contains the configuration, task, function text, full schedule, scores, source URLs and hashes, environment and code hashes. Check notices before sharing. `common_support` recalculates each comparison on identical observed keys. `full_reference` is withheld if any reference key lacks a prediction. A subset score may depend on abstention. For log errors e = log(forecast) − log(actual), report weighted mean absolute e, signed mean e and root mean squared e. Average over months per series, then series per commodity within country, commodities per country and countries. Give equal weight at each level. Counts distinguish forecasts made, forecasts with outcomes, baseline support and intersection. No intervals or ranking claims.

In the full archived example the equal log blend of no-change and last year's same-month forecast made 12,469 predictions over 16,002 scheduled keys. It covered all 10,289 reference keys. Its log MAE was 0.092027 versus 0.070683 for no-change and 0.070108 for history. Combining these forecasts worsened this descriptive error. The [standard library check](../../scripts/check_retail_blend.py) verified the geometric mean and nested absolute-error mean from the exported table. It assumes the reference predictions and key set.

## When to withhold inference

The [design](stress-protocol.md) preceded this comparison. The [complete output](stress-results.json) records 4,000 simulations for each of 12 scenarios. Reproduction gave identical rates excluding timing on Python 3.12.14, NumPy 2.5.5 and SciPy 1.18.1. One local simulation replay excluding imports took 1.79 s. Each cell below gives false positives / null coverage / power in percent. Combined means shared shocks, overlapping horizons, heavy tails and serial persistence.

| Scenario | Circular six-month blocks | Monthly t | Three-group t |
| --- | --- | --- | --- |
| Independent | 9.80 / 90.20 / 91.33 | 4.90 / 95.10 / 87.73 | 4.73 / 95.28 / 42.25 |
| Combined | 19.33 / 80.68 / 58.43 | 40.28 / 59.73 / 78.23 | 5.03 / 94.98 / 18.33 |
| Random country intercept | 60.78 / 39.23 / 77.35 | 55.88 / 44.13 / 74.05 | 32.95 / 67.05 / 52.93 |

Power refers to a shift of half a monthly standard deviation. Monte Carlo SE is √[p(1−p)/4000], conditional on common resampling draws. At 19.325% it is 0.624 percentage points. Boundary estimates such as 4,000 of 4,000 rejections under selective reporting have zero plug-in SE but remain uncertain. The JSON also gives shifted coverage. High power alongside excess rejection does not validate a test.

Even independent observations expose a finite-sample problem. In a T-month iid series of variance σ² each length-L circular block sum has unconditional variance Lσ². Its conditional bootstrap expectation given the sample is L times the sample mean, with variance L²σ²/T. Subtracting that term and averaging T/L independent resampled block sums gives expected bootstrap mean variance (1−L/T)σ²/T. At T=42 and L=6 this retains just 6/7 of the target variance. At T=18 only 2/3 remains. Serial dependence across block boundaries can further reduce information. Overlap alone raises monthly t rejection to 17.775%. Time resampling cannot recover between-country uncertainty from an intercept shared across the full history. Outcome-dependent reporting biases the observed mean away from the population target. No standard-error correction fixes that selection.

Monthly Student inference has an exact reference distribution for independent identically distributed Gaussian monthly contributions. The three-group test uses sample SD across the three means divided by √3 and requires independent normal group means with equal variance for the exact t reference. Neighboring time blocks need not satisfy this. No procedure met every gate. Keep empirical inference withheld. This comparison covers marginal tests on simplified loss differentials and leaves the frozen percentile ranges and multiplicity analysis unchanged.

## Verify issuance and later checks

The read-only [pilot replay](../../packages/market-almanac/src/market_almanac/benchmark/pilot_audit.py) authenticates the anchor and source partitions and independently recomputes training cutoffs, point forecasts, score eligibility, first and subsequent records, and absolute log errors. It shares the ledger reader and identity algorithm. The example anchor verified all three Niger January 2027 forecasts with zero score events. Use a separately retained published digest and every archived partition as the ledger grows. Local hashes cannot prove public timestamping. Follow the [pilot protocol](prospective.md) for actual append-only scoring and the twelve-month reporting floor.
