# Reconstruct the imported-rice study and inspect revisions

Run from the repository root in a source checkout with Python 3.12 and the locked environment. The tools read local files. The optional archive installation downloads the same pinned v2 releases used by Retail Benchmark 1.0. It leaves the archived benchmark unchanged.

## Recalculate from the original Parquet files

```sh
export DATABASE_URL=sqlite:///:memory:
uv sync --frozen
uv run python -c 'from pathlib import Path; from scripts.reproduce_food_benchmark import install; d=Path("dist/reference"); d.mkdir(parents=True,exist_ok=True); install(d)'
uv run python scripts/verify_studio.py --data dist/reference/data \
  --package apps/web/public/studio/study.zip --out dist/reference/studio-check.json
```

With verified v2 prices and context already in `data/`, skip the installation and use `--data data`. An extracted package directory also works as `--package`. Keep full numerical precision in exports. A mismatch causes a nonzero exit.

[The verifier](../scripts/verify_studio.py) imports no application code. It uses the [frozen file pins](../packages/market-almanac/src/market_almanac/benchmark/pins.json), accepting either known encoding of the same economic context snapshot. DuckDB reconstructs the selection and all 117 calendar months from January 2017 through September 2026. It pairs local prices by an exact date join, computes natural logarithms of ratios and lags the Thai 5% benchmark on a dense monthly calendar. There is no pre-window warmup. The primary checks cover every series-month key, missing value and reported value in price, local log change, world level, headline CPI, monthly average domestic currency per USD and the four benchmark change terms.

The [study specification](research/specs/transmission.json) describes the population. At least 90 valid monthly observations and 80% coverage imply 94 or more valid months in this window. Each country-month needs five or more market changes for the median. The regression uses one row per complete month, with an intercept and current through third-lag benchmark log changes. Statsmodels solves the rectangular least-squares system by QR. The script checks model presence, sample size, coefficients, slope sum, RMSE, peak Cook's distance and leverage, the influential month, and eight sensitivity designs or their withholding. The absolute tolerance is 1e-10. The sample rule requires 36 months and six observations per fitted parameter, including the intercept.

| Country | Eligible series | Complete months | Independently recalculated slope sum |
| --- | ---: | ---: | ---: |
| Benin | 4 | 0 | Withheld |
| Burkina Faso | 12 | 113 | 0.018196 |
| Mali | 44 | 110 | 0.054256 |
| Niger | 52 | 113 | 0.244191 |

The spatial audit reconstructs all 2,344 unordered pairs within countries and all 468 country-months, including sparse Benin. It converts coordinates to 3D unit vectors and uses the chord length to recover the central angle. Multiplication by the mean Earth radius of 6,371.0088 km gives spherical separation. The verifier checks matched level and change counts, median absolute log price gaps, aligned change correlations, simultaneous large changes and monthly dispersion. Dispersion is the log ratio of continuous 75th and 25th percentiles with at least three reporters. Proximity alone says nothing about trade routes.

This AI-assisted second implementation checks selected numerical outputs. It cannot establish causality, validate the benchmark as a landed import cost or provide independent human review. The common monthly label may describe different reporting intervals. Country models share global shocks. The script does not validate arbitrary studies, publication rights, every diagnostic or historical information availability.

## Compare country editions

```sh
uv run python -m market_almanac.vintages --demo
uv run python -m market_almanac.vintages --data data --country NER
```

The first command creates a synthetic, in-memory example. A price revision from 100 to 125 changes February growth from zero to 25%, then changes the following month's growth and the next February's annual growth to −20%. The second command lists locally available partition manifests. The original public v2 release contains a single edition per country. Use separate installations or a staging lake containing both snapshots for a historical comparison.

```sh
uv run python -m market_almanac.vintages --country AFG --data data \
  --new-data dist/studio-20261214/data \
  --old 20261118T015248_986651 --new 20261214T221558_6e6516
```

This last command requires the maintainer's staged retrieval below. Substitute available IDs and paths for your own editions. Omit `--new-data` when both exist in the same lake. Use trusted manifests. The comparison verifies both Parquet hashes, country and series identity, archive creation order and row counts. The inventory alone reads manifest metadata. Archive creation, retrieval and known publication dates are separate. Unknown publication dates remain missing. These are Market Almanac deliveries, which can contain revised history.

- `source_changes` uses the [refresh comparison](../packages/market-almanac/src/market_almanac/refresh.py). A later month for an existing series is new reporting. Earlier additions and newly covered series are backfills. Removals merit source review. A changed price multiset is a correction in this accounting, including duplicate changes. Metadata changes can coincide with corrections. Retrieval time alone never counts.
- `changed_calculations` compares each series with itself. Growth in percent equals 100 times the current price divided by the price one or twelve calendar months earlier, minus 100. Both endpoints must be finite, positive, unique and free of invalid-price or conflict flags. Missing endpoints yield null. The output includes affected later months even if their source prices stayed fixed.
- `impact_summary` separates gained, lost and shared pairs. Strict sign reversals require two nonzero observations of opposite signs on shared support. Identities include market, product, unit, currency, type and source flag. Changed identities are tracked separately, with no inferred crosswalk. Use the [refresh workflow](REFRESH.md) for cross-country context changes, definition review and candidate publication.

## Staging evidence on 14 December 2026

These selected SHA-verified HDX HAPI country comparisons describe the local staging run. Their scope includes all series in each price partition. They do not change the published study or establish that the entire new delivery is ready. A correction can reflect an incomplete initial reporting interval. For example, one November-labelled Afghan observation described a reference period ending 14 December.

| Country | Earlier snapshot | Staged snapshot | Measured change |
| --- | --- | --- | --- |
| Afghanistan | `20261118T015248_986651` | `20261214T221558_6e6516` | 202 November 2026 price revisions. Among 37,851 shared monthly pairs, 202 returns changed and 23 reversed sign. |
| Burkina Faso | `20261118T015402_b70341` | `20261214T221708_5b79d6` | 389 newly reported October 2026 observations and 387 newly usable monthly pairs. No changes to 42,914 shared monthly pairs. |
| DR Congo | `20261118T015523_30d60c` | `20261214T221808_e359ea` | 3,231 series-month metadata changes, including location fields. All 53,416 shared monthly returns stayed unchanged. Recheck geographic analyses. |

The corresponding staged Parquet SHA-256 values are recorded here for local review.

```text
c15e108da5a47670037f0de4b2c0736a19709dada3513eb21a8bb861ff07c89a  AFG
94dec5801dd56daa67119a4694dfd7d4b30cebb92af7ca0080cd0060680ee8af  BFA
8c4151f5f9243b72de49efc0786b6101aecdddc4bda8879c8f27e0d6c3f1c9e5  COD
```
