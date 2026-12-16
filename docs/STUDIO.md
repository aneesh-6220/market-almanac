# Research Studio v1

[Build a panel](https://market-almanac-app.vercel.app/workbench/studio) · [Read the imported rice study](../apps/web/public/studio/study.md) · [Study ZIP](../apps/web/public/studio/study.zip) · [Independent audit and vintages](studio-audit.md) · [Forecast extension](benchmark/extensions.md)

## From question to replication

Start from a matching Monitor, Explorer or Investigator view or select **Imported rice transmission**. Edit the population, history, question and method. Inspect the number of eligible series, missing prices, overlapping months, exact series exclusions and compatible market groups. Save the configuration in Workspace. URLs carry filters. The private question is in local storage and exported files. The live builder always uses the stated November 2026 archive, including on a demo installation. An imported result is a separate, unverified record and cannot execute code.

Download spec.json and the panel and metadata for immediate use. For Parquet, all spatial pairs, regressions and a hashed research ZIP, use a fresh directory from a repository checkout. The ZIP contains a Python reproduction launcher for that checkout. Do not run code from an untrusted archive. Open result.json from your own extracted package under **Transmission study & saved results**. Read the CSV as UTF-8, identifiers as strings, blanks as missing. No web server, account or database is needed. With cached dependencies the example runs offline.

```sh
export DATABASE_URL=sqlite:///:memory:
uv sync --frozen --python 3.12
uv run python -m market_almanac.studio docs/research/specs/transmission.json --out dist/rice
# Or substitute the browser download
uv run python -m market_almanac.studio spec.json --out dist/my-study
```

The public Python interface uses the existing Workbench parser and canonical hash. Use the Studio executor for specs with a dataset block. Original Workbench methods and freezes retain their old hashes. This is the equivalent notebook workflow.

```python
from pathlib import Path
from market_almanac.workbench.spec import load_spec
from market_almanac.studio.panel import discover, country, build
from market_almanac.studio.models import analyze
from market_almanac.studio.export import export

edition = discover()
print(edition["countries"]["NER"], country("NER")["series"][0]["id"])
spec = load_spec("docs/research/specs/transmission.json")
panel, decisions, lineage = build(spec)
models, withheld, months, pairs = analyze(panel, model=True)
print(models[0]["diagnostics"], withheld)
export(spec, Path("dist/notebook"))
```

For a synthetic offline exercise run `uv run pytest tests/scientific/test_studio.py -k 'calendar or time_support'`. For forecast registration see the [executable challenger](../scripts/retail_challenger.py). No new publication to PyPI. The user may study custom models on the exported panel, outside the validated method set.

## Method and capability matrix

| Capability | Unit and rule | Scope of validation |
|---|---|---|
| Descriptive panel | Exact WFP series by calendar label month, no filling. Single series, aligned unbalanced or complete price histories. Slice a month for a cross-section | Pinned input checks, calendar and rebase fixtures, four-country dual implementation |
| Context and predictive features | National IMF CPI, food CPI and period-average domestic currency per USD, or one Pink Sheet USD/t quotation. Explicit end-of-month cutoff and common assumed delay of 2–6 months | Cutoff applies before feature selection. Current edition unavailable before December 2026. No historical as-issued vintages or new forecasts |
| Spatial comparisons | Within one country, commodity, price type, source flag, currency and unit. One reporting market per code | Coordinate, pairing, dispersion and overlap checks. No routes, equilibrium or causal inference |
| Association | Intercept and one selected exposure's distributed lags of monthly log changes. One slope sum per compatible group | OLS point estimates only. Independent QR refit of all study models. No long-run, structural or causal interpretation |
| Benchmark | Matched one-step retrospective forecasts with explicit missing predictions | Descriptive errors. Exact monthly t reference only under iid Gaussian monthly contributions. No empirical inference qualified. January 2027 pilot pending |

**Selection.** Version 1 under ma-research-spec/1 requires a single product (exact imported rice or maize) and one price type. This edition covers 3,437 catalog series across 42 countries, January 2017 through November 2026 with varying support. Region is a country picker. A list of IDs restricts membership and the empty list allows all. The first failed criterion in selection.csv identifies the exclusion. Use positive finite reported prices, remove invalid or conflicting prices and all duplicated series-months. Require specified counts (at least 24), observed share of the full requested grid and optional coordinates. Balanced means complete prices. Context gaps remain visible and can still reduce estimation support. Identify observations by country snapshot, series ID and month, or context snapshot, series key and month. Source publication information where present describes a vintage, not each price. WFP reporting periods can cross month boundaries and the latest can be partial. Recorded retrieval, revision, publication, reference labels, assumed delay and cutoff have different meanings.

**Transformations.** All differences operate on a dense in-window grid without warm-up. A log change is ln(x[t]) − ln(x[t−1]). A k-month lag shifts that change k calendar slots. Missing endpoints and documented context discontinuities suppress changes. Percentage changes use 100(x[t]/x[t−h]−1), h = 1 or 12. The index divides by the first valid in-window price and multiplies by 100. ma3 averages three consecutive levels. sd12 uses sample SD over twelve consecutive changes. Relative change subtracts national headline CPI log change. This is an observed relative movement. Never convert prices using an assumed market FX rate. The rice proxy is Thai 5% broken, maize is US yellow no. 2. Grades, sourcing, stage, policy and geography differ. See the mappings and source notices in sources.json. Other variants and currency conversion are excluded.

**Descriptive outputs.** Use linear sample quantiles, within-series distributions and month-of-year change summaries. Monthly reporting-group dispersion is ln(Q75/Q25) when at least three prices exist. A pair has median absolute log price ratio over common levels and Pearson correlation on at least twelve varying paired changes. Both-large counts aligned changes each of magnitude at least 0.10 in log units. Distance is 2R asin(√a), with R = 6371.0088 km and a = sin²(Δlatitude/2) + cos(latitude₁)cos(latitude₂)sin²(Δlongitude/2) in radians. Missing coordinates imply missing distance. Compare full sets of pairs, report denominators, and consider that pairwise complete samples need not agree. No pairwise p-values or network ranking.

**Model.** For each group-month use median market log change with five or more observed changes, matched to every requested exposure change lag (0–12). OLS minimizes squared monthly errors, equal month weights. No national index. The coefficient sum measures a fitted dynamic association. Full period indicators would absorb the common regressor and are rejected as unsupported. Fail on fewer than max(36, six months per parameter), SD below 1e−8, rank failure, standardized condition number above 1000, VIF above 30 or leverage within 1e−9 of one. These conservative screens cannot establish identification or stationarity.

Inspect residual RMSE, residual correlation at exact adjacent months, half-sample RMSE, maximum leverage h and Cook distance e²h/[p MSE (1−h)²], where p includes the intercept and MSE divides residual sum of squares by n−p. Sensitivities include temporal halves of the complete months, deleting the maximum Cook month, shortest lag alone, ten-market support, mean outcome and optional current CPI and FX changes with matched-support baseline. Consult result.json for withheld variants. A split is a stability check without a test for a break. Do not count repeated national observations as independent, or equate an observed association with a causal shock response. [Simulation results and restrictions](benchmark/extensions.md) address serial and cross-sectional dependence, shared effects, reporting bias and the limitations of inference.

## Design sources

- [FAO market integration review](https://www.fao.org/4/y5117e/y5117e06.htm) and [Local Food Prices and International Price Transmission](https://doi.org/10.1016/j.worlddev.2017.03.008) motivate product-specific transmission comparisons and the distinction between co-movement and integration. A geographic gradient alone cannot identify transaction costs. Monthly price pairs lack direct trade, route and quantity observations.
- [Distributed lags](https://otexts.com/fpp3/regression.html) and [time-series validation](https://otexts.com/fpp3/tscv.html) support calendar ordering. The [plm manual](https://cran.r-project.org/web/packages/plm/plm.pdf) illustrates linear dependence after within transforms. Given this short panel, shared time paths and lack of exogenous shocks, we omit [local projections](https://doi.org/10.1257/0002828053828518), cointegration claims and estimated [multiple break dates](https://ideas.repec.org/a/ecm/emetrp/v66y1998i1p47-78.html).
- [Bootstrap inference under cross-sectional dependence](https://doi.org/10.3982/QE1626) deals with a specific regression setting. It does not validate a time-block bootstrap on short panels of forecast loss differences. The new comparison uses a predeclared scenario grid.
- [Shiny](https://shiny.posit.co/py/get-started/what-is-shiny.html) illustrates reactive research controls. Here the data shard and spec drive browser calculations with no new compute service. [Data Package](https://datapackage.org/standard/data-resource/) provides simple relative resource paths. The export uses this layout with separate hashes and provenance, without claiming [RO-Crate](https://www.researchobject.org/ro-crate/) conformance. The [AEA policy](https://www.aeaweb.org/journals/data/data-code-policy) and [JOSS criteria](https://joss.readthedocs.io/en/latest/review_criteria.html) informed the source, environment, extension and replay documentation. No certification or original methodological discovery is claimed.

## Maintenance

The Studio is frozen independently of future live updates. It adds no model endpoint, paid service or scheduled work. Browser controls allow four countries and 50,000 panel rows. The CLI allows 420,000 rows and rejects packages above 350 MB uncompressed. Pair tables use at most 100 markets per group and 10,000 pairs total locally. The local executor is intended for a single researcher running trusted code. Verify hashes against a trusted checkout before reuse. See [source rights](DATA_SOURCES.md) before redistribution.

Rebuild into an empty directory using `uv run python scripts/build_studio.py --data data --out dist/shards` on the verified v2 lake. Compare all country JSON files and index to the committed edition. On a later release retain the old pins, issue a separate version and revalidate the exact commodity and FX definitions, source licences, calendar boundaries, missingness and browser limits. Follow [refresh](REFRESH.md) and [deployment](DEPLOYMENT.md). Human maintainers can independently inspect source intervals, check the chosen grades with market specialists, reproduce from original files, review the assumptions and test keyboard and screen-reader navigation. This software, analysis and audit were AI-assisted. No human validation, adoption or peer review is implied.
