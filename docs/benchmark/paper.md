# Does delayed inflation information improve monthly staple forecasts?

**Exploratory working draft • Market Almanac retail benchmark 1.0 • no author attribution pending review**

## Abstract

We compare local retail price forecasts for maize and imported rice under explicit assumptions about release delays. Of 16,002 scheduled series-months, 10,289 support all methods in 13 countries. Adding headline inflation changes mean absolute log error by +0.000162 versus a price-history regression and -0.000412 versus carrying forward the last observation. Both descriptive ranges cross zero. Simulations show substantial over-rejection under the nominal test. The study gives no reliable evidence of improvement from adding headline inflation. Data coverage and the distinction between a hindcast and an issued forecast are central to this interpretation.

## Question and prior work

Would a researcher who already knows seasonal patterns and recent local changes benefit from national CPI releases? A national index may contain common input-cost, demand or monetary information. If prices in the index adjust after the market or include the staple itself, a delayed national signal may simply repeat old information. A world quotation may diverge from the landed cost owing to currency markets, transport, quality, fiscal policy and sourcing.

[Local Food Prices and International Price Transmission](https://doi.org/10.1016/j.worlddev.2017.03.008) studies the relationship between world and local prices. [Caselli and Roitman](https://www.imf.org/en/publications/wp/issues/2016/12/31/non-linear-exchange-rate-pass-through-in-emerging-markets-43539) study nonlinear exchange-rate effects. Local forecasting has precedents in [West African millet modelling](https://www.sciencedirect.com/science/article/abs/pii/S0306919214001420) and [maize market integration](https://ageconsearch.umn.edu/record/335809/). The [World Bank's real-time estimates](https://microdata.worldbank.org/index.php/catalog/4503/study-description) explicitly include imputation. [FAO](https://www.fao.org/giews/food-prices/en/) and [WFP](https://vamresources.manuals.wfp.org/food-price-forecasting-and-alert-for-price-spikes) provide monitoring and early warning. We do not benchmark their operational systems.

The [Monash archive](https://datasets-benchmarks-proceedings.neurips.cc/paper/2021/hash/eddea82ad2755b24c4e168c5fc2ebd40-Abstract-round2.html) illustrates the value of shared tasks. Following the evaluation concerns of [Hewamalage et al.](https://doi.org/10.1007/s10618-022-00894-5) and the [forecaster's toolbox](https://otexts.com/fpp3/toolbox.html), we contribute an auditable monthly calendar, delayed economic ablations, an explicit register of unavailable forecasts and paired loss calculations. The contribution is an empirical comparison and reusable task. We make no claim to invent the models or establish priority over every existing benchmark.

## Data and coverage

WFP via HDX HAPI supplies 3,801,021 records across 125,202 series in 95 countries. The retail KG scope, identity, currency and minimum-history screens in the [design checkpoint](protocol.md) leave 381 series in 17 countries before comparing forecasts. We use IMF headline CPI and World Bank Pink Sheet quotations. We require a consistent CPI reference base over each change. Monetary unions share shocks, and official rates can remain fixed or diverge from transaction prices. We leave exchange rates out, including for pegged currencies. The Thai 5% and US yellow maize proxies measure USD changes. We have no verified match to source countries or local grades.

Monthly targets span January 2023 through June 2026. 2,606 eligible slots lack a usable outcome. Another 3,107 have insufficient information or fitting history, and 0 fail numerically. Only 358 series contribute to the estimand. The [full roster](../../apps/web/public/benchmark/roster.csv) retains the exclusions. Malawi, Rwanda, Somalia and Togo have eligible series but no common scores. Such attrition can select more stable systems. Equivalent weighting of represented countries gives considerable influence to countries with little reporting.

## Forecast design and estimand

For target month u, issue at the end of u−1. Denote log local price by p. Predict yᵤ = pᵤ − pᵤ₋₂, since the latest assumed observable month is u−2. January 2017 is the first possible input. Historical data are revised archives, with assumed delays and overlapping two-step price changes. Neither the historical release sequence nor contemporaneous access is observed. Earlier labels enter expanding refits only when their reference month is at most u−2.

Let C clip to [−0.30, 0.30]. Include a constant, C of one- and three-month local log changes divided by 0.10, and sine and cosine of target calendar angle. The incremental regressor is C of the three-month log change in CPI ending u−3 divided by 0.10. Use all mature complete pairs, at least 18. Minimize the sum of squared residuals for C(y) plus λ times squared coefficient norm, including the intercept. Forecast exp(pᵤ₋₂ + C(xᵀβ)). Select λ from 100, 10, 1 by minimum historical absolute log error on the latest eight mature history-only validation predictions with the same embargo. Prefer larger on ties, use 10 below four validations and share that choice across arms. Fixed scale, positive shrinkage and bounded predictions address prior ridge instability. Evaluation losses remain uncapped.

Controls include last observation, target month last year, drift, recent median, log smoothing, world change, other-market median change and a combined arm. Peer absence means a neutral change, with its count recorded. The delayed control shifts inflation another year and may retain genuine seasonal information. See the protocol for definitions. All arms share the same evaluation keys, even when a simpler method alone could have scored.

For series i in commodity j and country c, let Nᵢ count scored months, S꜀ⱼ scored series, J꜀ represented commodities and K represented countries. Each matched row receives weight 1/(K J꜀ S꜀ⱼ Nᵢ). The estimand is the weighted mean difference of absolute log errors, CPI model minus baseline, conditional on this support. Negative favors CPI. Bias uses forecast minus actual log price. RMSE takes the root after weighted averaging. Skill is one minus the MAE ratio to no change. Logs eliminate the unit scale without dividing by a potentially zero in-sample variation. These are nominal forecast losses, with no welfare interpretation.

## Results

| Model | MAE | RMSE | Bias | Skill |
| --- | --- | --- | --- | --- |
| no_change | 0.070683 | 0.130773 | -0.003255 | 0.00% |
| seasonal | 0.135375 | 0.197035 | -0.026370 | -91.52% |
| drift | 0.081958 | 0.139902 | 0.002389 | -15.95% |
| median | 0.081723 | 0.145486 | -0.005040 | -15.62% |
| smoothing | 0.084252 | 0.136432 | -0.008196 | -19.20% |
| history | 0.070108 | 0.121058 | 0.002874 | 0.81% |
| economic | 0.070271 | 0.121219 | 0.002790 | 0.58% |
| world | 0.071361 | 0.122314 | 0.002037 | -0.96% |
| peers | 0.069975 | 0.120991 | 0.002718 | 1.00% |
| combined | 0.071526 | 0.122554 | 0.001863 | -1.19% |
| placebo | 0.070546 | 0.121749 | 0.003185 | 0.19% |

| Comparator | Difference | Lower 2.5% | Upper 97.5% |
| --- | --- | --- | --- |
| history | +0.000162 | -0.000114 | +0.000432 |
| no_change | -0.000412 | -0.002954 | +0.001922 |

![Absolute log errors on shared observations](loss.svg)

The CPI arm performs slightly worse than history and slightly better than no change. Peer information looks competitive descriptively. The combined arm trails no change. Secondary rankings are exploratory and sensitive to common support. A Laplace-smoothed historical frequency for a price increase above 10% over the two-month span gives weighted Brier score 0.10732. This single comparator cannot establish event discrimination or calibration.

## Dependence, uncertainty and power

Multiply each month's sum of weighted loss differences by 42 so its temporal mean recovers the estimate. Jointly resample these calendar contributions with replacement in circular blocks of six consecutive months, truncate to 42 and use percentile endpoints over 4,000 draws. The weights stay fixed. This retains shared within-month shocks and some serial dependence. There are only seven block lengths in the series. The adjusted diagnostics in the JSON use two-sided centered draws with a plus-one correction and Holm over the two primary contrasts. Neither adjustment nor large row counts repair a miscalibrated resampling distribution.

In 1,000 simulated panels per persistence setting, drive 17 country processes by independent Student t innovations with three degrees of freedom plus 0.7 times a common t innovation. Apply AR persistence ρ, average adjacent months to induce overlap, then average countries. Keep 42 months after initialization and standardize by the pooled simulation SD. Shift the mean by the stated number of SDs. Use 999 resamples per panel for the marginal nominal 5% test, reusing draw indices. This is a diagnostic for loss differences under plausible dependence, without modelling selection or matching the full fitted panel.

| Persistence | Shift (SD) | Rejection frequency |
| --- | --- | --- |
| 0 | 0 | 10.3% |
| 0 | 0.25 | 37.9% |
| 0 | 0.5 | 81.2% |
| 0.6 | 0 | 20.6% |
| 0.6 | 0.25 | 32.7% |
| 0.6 | 0.5 | 62.0% |

Even without AR persistence the size is excessive. A quarter-SD shift often goes undetected despite that excess. The power figures reflect a liberal test. No significance conclusion follows. The reported ranges show resampling dispersion only. Future validation needs more independent calendar periods and a re-evaluated procedure.

## Robustness and influence

| Check | CPI minus history MAE |
| --- | --- |
| equal_rows | +0.0002672 |
| capped | +0.0001480 |
| omit_country | +0.0000788 to +0.0001935 |
| omit_month | +0.0000954 to +0.0002181 |
| later_cpi | +0.0003703 |
| matched_training | +0.0001022 |
| penalties 1 | +0.0004437 |
| penalties 10 | +0.0000134 |
| penalties 100 | +0.0000088 |
| regimes large | +0.0000026 |
| regimes small | +0.0000776 |

Largest absolute weighted contribution came from ps_2e51af8d3fc4bab5 in 2023-07 (+0.0000373). The large-change group has absolute prior three-month log growth of at least 0.10. The capped comparison limits each absolute error to 0.20. The three- and twelve-month block ranges in summary.json also cross zero for both contrasts.

The extra matched-training check was added during implementation when a difference in admissible training months was identified. It conditions the history fit on available CPI, retaining the shared history-selected penalty. The direction survives that change. Omitting influential observations from the primary task would change its target. The archived prior Gaza bread case is outside this commodity scope. This exercise tests safeguards against that kind of leverage and leaves the original findings unchanged.

## Discussion, limitations and conclusion

Timely common information may already be reflected in local changes. Measurement delays and grade mismatch could also obscure usable signals. We cannot distinguish these mechanisms here. CPI itself can incorporate retail food, so even a forecasting gain would give no identified causal effect. Country-specific results have small and uneven denominators. We cannot infer effects in unrepresented markets, guarantee identity across silent breaks, or claim untouched data after prior Atlas and product work. The primary exercise does not establish a gain from headline CPI. The [separate prospective register](prospective.md) tests operational record keeping with simpler predictors and cannot confirm this CPI hypothesis.

## Availability, disclosure and status

The [reproduction guide](README.md) links pinned releases, source conditions, code, tests, independent calculations and machine-readable outputs. Historical forecasts are retrospective pseudo-real-time reconstructions. This draft has no peer review, prospective validation or human authorship certification. OpenAI Codex (GPT-6) and its agents designed and implemented this comparison, conducted searches and analyses, generated the text and ran the separate numerical implementation. The maintainer set the research mandate. No personal validation, approval or authorship by the maintainer is inferred. References are linked where used.
