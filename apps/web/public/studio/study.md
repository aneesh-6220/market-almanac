# Does imported rice move with Thai export quotations?

**Exploratory study · December 2026 · AI-assisted implementation and analysis**

Across 52 eligible Niger markets, a large common retail movement in August 2023 coincided with a large increase in the Thai quotation. That one month matters to the result. Dropping it reduces the estimated sum of slopes from 0.244 to 0.119. We found little basis for a stable transmission coefficient across countries or periods.

## Which observations count?

We screened the November 2026 WFP via HDX archive for long histories, matched product definitions and a common currency. The strongest long-history groups for actual retail imported rice included Niger (53 series with at least 60 observations, median 115) and Mali (69, median 100). We also included Benin and Burkina Faso for comparison in the same reporting currency. These four countries are a purposive sample. We did not require observations of imports from Thailand, which are unavailable here. Generic maize had a weaker product match to US yellow maize. The population and sensitivities are exploratory, chosen during software development.

Use January 2017 through September 2026 to cover 117 monthly labels and avoid the last two potentially incomplete months. Restrict to WFP product 64, Rice (imported), actual retail XOF/kg. Of 289 candidate retail series, 168 had fewer than 90 usable prices and another nine fell below 80% coverage. The resulting 112 series contain 12,240 prices, 864 empty slots and 11,688 adjacent changes. Unresolved conflicts, duplicate months, nonpositive and invalid prices cannot enter. Nothing is interpolated. Reporting gaps can be informative and a full-window coverage rule selects for continuity.

For market i, take ln(price at t / price at t−1) only on consecutive label months. In each country take the median of those changes, with one vote per reporting market. Require five changes. Regress this median on a constant and the current through third previous monthly log changes in Pink Sheet Thai 5% broken white milled rice (USD per metric ton, FOB Bangkok). Use equal weight per complete month and no pre-window history. The earliest possible estimation month is May 2017. Source labels may span mid-month to mid-month, so even lag zero has timing ambiguity.

| Country | Series | Months | Current | Lag 1 | Lag 2 | Lag 3 | Sum | Residual lag-1 r |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Benin | 4 | 0 | — | — | — | — | withheld | — |
| Burkina Faso | 12 | 113 | .0044 | −.0114 | .0155 | .0097 | .0182 | −.193 |
| Mali | 44 | 110 | .0666 | .0103 | −.0257 | .0030 | .0543 | −.291 |
| Niger | 52 | 113 | .0805 | .0547 | .0630 | .0460 | .2442 | .156 |

A 0.01 log point larger quotation change corresponds in Niger's fitted model to about 0.00244 log points of summed median growth over four months with other quotation changes held fixed. The sum of medians does not track any fixed consumer basket. This association cannot identify a supply response, causal pass-through or equilibrium elasticity. Grade, sourcing, local harvests, margins, tariffs and freight are unobserved. We do not infer integration from co-movement.

## Does the result survive changes in specification?

| Slope or sum | Burkina Faso | Mali | Niger |
|---|---:|---:|---:|
| Current change alone, same months | .0002 | .0718 | .0754 |
| First half of complete months | withheld | .0214 | .0008 |
| Second half | .0305 | .0769 | .4367 |
| Exclude maximum Cook distance month | −.0083 | .0159 | .1187 |
| Require ten market changes | .0095 | −.0009 | .2442 |
| Mean in place of median | .0433 | .0904 | .3275 |
| Add headline CPI and FX changes | .0201 | .0522 | .1922 |

IMF headline inflation and period-average XOF per USD enter as contemporaneous log changes on identical support. The currency direction matters. A higher dollar cost can move local prices even when the dollar benchmark is flat. The official rate may differ from effective conversion rates. We never multiply quotations into estimated landed costs. Headline CPI itself includes food, so controlling for it can remove part of the relationship.

The first Burkina Faso half has insufficient outcome variation. Its root mean squared residual grows from .00144 to .01003 between halves of the full fit. Niger's rises from .00640 to .02663. These splits probe instability without estimating break dates. The largest Cook distances occur in January 2025 for Burkina Faso (.518), January 2023 for Mali (.194) and August 2023 for Niger (1.316). In the latter month 46 Niger changes gave a median of .17767 alongside a .14918 benchmark change. The other three country medians were zero. No specific event attribution follows. Mali's result is also sensitive to a stricter reporting threshold.

All primary designs have rank five, standardized condition numbers below 1.4 and maximum variance inflation factors below 1.09. These checks address numerical identification only. Full period effects would absorb the common quotation. National series repeated across markets contribute one observation per month. Serial dependence, shared shocks across borders, possible breaks, changing market composition, multiple examined specifications and selective reporting remain. We withhold p-values and intervals.

## Spatial companion

Among 1,326 Niger pairs, the median correlation of aligned monthly changes is .220 for 107 pairs at most 100 km apart, .187 for 364 pairs over 100 through 300 km, and .146 for 855 more distant pairs. The median numbers of overlapping changes are 104, 103 and 104. Median pair-specific median absolute log price gaps are .0792, .0790 and .0891 respectively. These exploratory bins share markets and months. Different overlap, common shocks and coordinate errors can change the comparison. Great-circle distances are neither observed trade routes nor transport costs. The median across 117 months of ln(Q75/Q25) for reporting Niger markets is .1054. See pairs.csv and monthly.csv for the full comparisons, including other countries.

## Reproduce

Use [Market Almanac revision 6cf01d7](https://github.com/aneesh-6220/market-almanac/tree/6cf01d770c7b19cf2b7717f688910be8c3154f22) with Python 3.12. Run the following from the repository root. Output directories must be new.

```sh
uv sync --frozen
uv run python -m market_almanac.studio docs/research/specs/transmission.json --out dist/replica
```

The accompanying study.zip includes the processed panel, decision log, controls, diagnostics, verification output and source notices. Open result.json in Research Studio. For a separate DuckDB reconstruction and statsmodels QR check from the original Parquet releases, follow the [audit instructions](https://github.com/aneesh-6220/market-almanac/blob/6cf01d770c7b19cf2b7717f688910be8c3154f22/docs/studio-audit.md). The numerical check uses separate implementations, without independent human review.

Adapted from WFP Global Food Prices via HDX HAPI (CC BY-IGO), IMF CPI and ER, and World Bank Pink Sheet with the third-party sources named in its workbook. Attribution, release identities and terms in sources.json. No endorsement implied.
