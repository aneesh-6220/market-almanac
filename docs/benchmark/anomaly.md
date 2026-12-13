# Screen 1 · What does a price flag detect?

A rising price can look ordinary relative to a volatile history. A price high relative to a seasonal trend can persist through months with no new increase. This exploratory benchmark compares three monthly screens against identical nominal prices. A flag indicates a reason to inspect the data. It supplies no estimate of shortage, hardship or crisis probability.

## Reproduce

From the repository root, with the locked Python environment, the first command requires no data or network. The second adds the archived panel from the installed [global-prices-v2 release](https://github.com/aneesh-6220/market-almanac/releases/tag/global-prices-v2).

```sh
uv run --frozen python -m market_almanac.benchmark.anomaly
uv run --frozen python -m market_almanac.benchmark.anomaly --lake data/lake/live --out /tmp/screen.json
cmp /tmp/screen.json apps/web/public/benchmark/anomaly.json
uv run --frozen pytest tests/test_benchmark_anomaly.py
```

The [public export](../../apps/web/public/benchmark/anomaly.json) includes the seed, denominators, decision threshold and partition hash. Use `scores(prices, month)` for a single monthly series ending in calendar month 1 through 12. Keep missing months as NaN. Score once on each growing prefix. Preserve one unit, currency, market, price type and commodity throughout.

## Three observation-time screens

Score only a current finite positive price. Use only earlier months for the reference distribution. The one-sided screening threshold is 3 on each statistic. These scores have different distributions. A common cutoff gives an explicit operating point without assuming equal false-alarm rates. There is no conversion to probabilities.

* **Annual MAD** reproduces the [Investigator monthly trigger](../PRICE_SHOCK_INVESTIGATOR.md) before episode grouping. Center annual log growth on its expanding median and divide by 1.4826 times its median absolute deviation. Require at least 36 previous changes across at least four calendar years, at least 12 observations in the latest 24 months including the current month, and scaled deviation at least 0.01.
* **Compound growth** adapts equations 1–3 in the [FAO indicator metadata, sections 4a–4f](https://unstats.un.org/sdgs/metadata/files/Metadata-02-0c-01.pdf). For k of 3 and 12 months compute `(P[t]/P[t-k])^(1/k) − 1`. Standardize each against earlier endpoint pairs for that calendar month using equal weights and sample SD. Require four prior pairs per horizon and SD at least 10⁻¹². Combine with weights 0.4 and 0.6. The [official SDG series](https://www.fao.org/sustainable-development-goals-data-portal/data/indicators/2c1---indicator-of-%28food%29-price-anomalies/en) uses an annual aggregation, historical weighting and real-price considerations. Here prices are nominal, gaps remain, only valid pairs enter, and decisions are monthly. These choices preclude an official IFPA replication.
* **Seasonal residual** adapts the comparison with seasonal price levels described by [WFP](https://dataviz.vam.wfp.org/GuineaBissau/economic/how-it-works) and its [bulletin methodology, item 6](https://cdn.wfp.org/wfp.org/publications/pmfs_bulletin_5_2016_01_en.pdf#page=6). The [linked technical attachment](https://vamresources.manuals.wfp.org/food-price-forecasting-and-alert-for-price-spikes) could not be retrieved for this review. Our explicit alternative fits ordinary least squares to price levels with 12 month intercepts and linear time over up to 120 prior months. Require at least 36 calendar months with over 70% coverage in both the estimation span and last 36 prior months. Divide the current residual by root residual sum of squares over residual degrees of freedom, i.e. √(RSS/(n−13)). Withhold rank-deficient fits and residual SD at or below 10⁻¹² times the mean price. This choice of trend, scale and variability filter is local to this benchmark. No operational ALPS classification is reproduced.

## Paired synthetic intervention

NumPy default generator seed 231017 drives 500 trajectories per regime. For zero-based month t, start at January with `100 exp(ε[t])` and independent Gaussian log noise of SD 0.035. Regimes separately add sinusoidal log seasonality with amplitude 0.25 and period 12, raise SD to 0.16, add log inflation 0.02t, independently remove 22% of observations, or multiply levels by 1.4 from t = 114. The stable regime has no modification.

Multiply t = 120 through 122 by 1.30 in the intervention copy. At t = 120, divide `detected` and `false_alarms` by `common`, the trials where all methods assess both copies. The control count measures flags without this new injection. It includes genuine persistence from an earlier break. Divide each method's `withheld` by all trials. Delay counts at lags 0, 1 and 2 use the smaller `balanced` subset assessable by all methods throughout the injected window and at control onset. The remaining balanced trials had no detection by lag 2.

In the [generated counts](../../apps/web/public/benchmark/anomaly.json) annual MAD fired on 494 of 500 stable injections and 17 of 500 volatile injections. The seasonal residual fired on 132 of 500 inflation controls. A linear trend in levels can undershoot exponential growth. Annual MAD flagged every prior-break control, so its perfect injection hit count there provides no separation. Sparse coverage left 160 matched onsets and only 27 balanced paths. Sampling error and the chosen simulation matter. Even zero flags in 500 trials allows a one-sided 95% binomial upper rate of about 0.6% under independent identical trials, from `1 − 0.05^(1/500)`. Real markets may differ in persistence, timing, reporting and tail behavior.

## Archived comparison

WFP Global Food Prices Database via HDX HAPI, [CC BY-IGO, source notes](../DATA_SOURCES.md). Adapted without WFP, HDX or OCHA endorsement. The archived Niger partition is pinned at `20261118T020240_33e3d9` and verified before reading. Retain all 68 series for imported rice, retail XOF/kg, including series with no reports in the window. Use first valid positive unflagged prices from January 2017. Assess June 2022 through June 2025, matching the existing [Maradi illustration](../PRICE_SHOCK_INVESTIGATOR.md#worked-example). That illustration was originally selected using an alert. These are revised historical observations, with no independent event labels or historical availability reconstruction.

Of 2,516 series-month slots, 653 supported all three screens. They agreed on 529 decisions, including only 60 unanimous flags. The rest of the agreement consists of unanimous non-flags. The complete-case subset overrepresents better-observed markets. Counts weight each common slot once, and dependence across markets and months prevents an independent-trial interpretation. No historical accuracy, ranking or causal conclusion follows.
