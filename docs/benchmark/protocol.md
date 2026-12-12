# Retail benchmark 1.0 • exploratory design, 12 December 2026

**Maintainer review requested.** Review the time conventions, controls, loss weights and
pilot eligibility before any future confirmatory registration. No approval, preregistration,
untouched holdout or claim of causal identification. The archive includes dates already
explored in Atlas, investigations and audits. This design checkpoint precedes our comparative
backtest. Future confirmatory use requires a new approved, tagged, clean revision, a new
unseen cohort and prospective timestamp evidence.

## Choice and feasibility

[FAO FPMA](https://www.fao.org/giews/food-prices/en/) monitors unusual prices.
[World Bank RTP](https://microdata.worldbank.org/index.php/catalog/4503/study-description)
uses measured and imputed prices. [WFP](https://vamresources.manuals.wfp.org/food-price-forecasting-and-alert-for-price-spikes)
already forecasts. [West African millet modelling](https://www.sciencedirect.com/science/article/abs/pii/S0306919214001420)
and [maize market integration](https://ageconsearch.umn.edu/record/335809/) precede us.
[Monash](https://datasets-benchmarks-proceedings.neurips.cc/paper/2021/hash/eddea82ad2755b24c4e168c5fc2ebd40-Abstract-round2.html)
benchmarks diverse time series. Our contribution is a matched public task with an explicit
missing forecast denominator, delayed external signals, shared calendar shocks, and a separate
issuance ledger. No priority claim.

[Transmission evidence](https://doi.org/10.1016/j.worlddev.2017.03.008) motivates testing a common
price signal. [State dependence](https://www.imf.org/en/publications/wp/issues/2016/12/31/non-linear-exchange-rate-pass-through-in-emerging-markets-43539)
and unresolved parallel rates discourage interpreting official USD conversions. We omit FX
(including union and pegged rates) and food CPI (thin coverage, potential component overlap).
Headline CPI can also include staples. US yellow maize and Thai 5% rice in USD are proxies,
without verified origin, grade, tariffs or local currency conversion. No geographic extrapolation.
Weather remains a separate Atlas task because common archived local vintages are unavailable.

Use global-prices-v2 and economic-context-v2, exact files in pins.json. Of 125,202 series
in 95 countries, 1,877 had retail KG Maize or Rice (imported) before December 2022.
Sequentially exclude 35 currency review (Sierra Leone redenomination, SLS, Malawi non-MWK),
10 unstable or missing identities, 1,428 with fewer than 48 valid months since Jan 2017 and
23 with fewer than 48 complete headline changes through Oct 2022. Freeze 381 series across
17 countries. Include only actual, positive, unflagged, unique series-months with stable
country, currency, market code/name/location and commodity and reference end before the
second following month. Later violations become gaps. No interpolation. Silent redefinitions,
unmarked breaks, extreme inflation and location errors remain possible. Census uses archive
counts but no evaluation errors. See eligibility.csv and roster.csv. No targeting by outcomes.

## Locked comparison

Predict Jan 2023–Jun 2026 targets u at end u−1. Latest local price and world index u−2,
headline CPI u−3, on revised data. These are assumed monthly lags. Predict log change
from u−2. Train expanding on all complete cases through u−2, at least 18. Earlier test labels
enter later fits only on maturity. Ridge uses intercept, last one and three month log changes,
annual sine and cosine for target month. Add trailing three-month headline log change for
economic. Require continuous same-base CPI. Secondary additions are three-month USD world change,
median one-month change of other eligible same-country, currency and commodity markets
(zero if unavailable, record count), all three, or CPI delayed 12 extra months as weak placebo.
Peers selected at initial origin only. No outcome-driven refiltering.

Divide change inputs by 0.10 after clipping at ±0.30. Clip training responses and forecast
changes at ±0.30, never realized errors. Penalize all coefficients. Select penalty 1, 10 or 100
by history absolute log error on last eight mature expanding validation forecasts (18 prior
examples, two-month separation), ties prefer larger, default 10 if fewer than four.
Share selection across arms. Compare last price, actual u−12, two months of drift over
last twelve-month span, latest three available price median and fixed 0.3 log-level exponential
smoothing over latest twelve available months. Freeze common support of all methods even for
subset exports. Record missing targets, unavailable inputs, insufficient fits and numerical
failures. Abort publication on failures. No event or interval claim for these point predictions.

Primary family compares economic against history and no change. Mean absolute log loss,
equal country → commodity → series → scored month weights, conditional on availability.
Secondary log RMSE, signed bias, relative MAE skill, smoothed historical probability of
a >10% two-month price increase and Brier score. Synchronized circular blocks of six target
months on weighted monthly contributions, 4,000 draws, 95% percentile ranges. Also check
3 and 12, leave-one-country/month, worst individual contribution, capped loss at 0.2,
equal observations, fixed penalties, extra month CPI delay, strong vs weak recent price growth.
Simulate null and shifted AR panels with common shocks and heavy tails. Report two-sided
centered bootstrap p diagnostics with Holm across both contrasts only, no inferential
declaration given overlap, limited independent time information and exploratory reuse.
No method selection by these diagnostics. Keep extreme cases in primary results.
