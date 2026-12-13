# Market Almanac release ledger

AI-assisted implementation. Baseline main 2602dfd74b3cfdb9b6884bc403c9df87e5ee682d, feature codex/market-monitor.

- M0 complete. Vercel and Render matched main. Ready, live, worker high water 381 MiB. All 95 global-prices-v2 IDs matched, economic-context-v2 20261120T134942_14798b present, six benchmark downloads byte-identical. Keep benchmark frozen. Local SQLite Chromium baseline 1366 / 390 px in dist/baseline.log. Niger discovery led to January 2025 rather than latest October 2026. Worked example brief and benchmark spec downloaded. No local watchlist.
- M1 candidate complete. Verified 95 country hashes and revision-aware context install, archive replay, interrupted synthetic retrieval, frozen pilot. The data release is unchanged. Monitor ac992af3b73508e1 has 112,061 food series, latest 2026-11. No prior release diff or automatic publication. POWER optional, local only.
- M2–5 changes committed. `267ee89` refresh and managed installs, `41ea85e` food-only discovery and fixed benchmark archives, `3a2d911` integrated monitor, workspace, reports and research. Live HDX directory returned HTTP 500. Food availability returned all 95 countries. A direct Niger comparison matched all 29,361 records through October 2026. The other 94 countries were not re-fetched. This is a product release using v2, not a new data vintage.
- M6 local validation complete. Next verify remote checks and current main before merging. Verify both deployment SHAs, readiness, price and context identities, browser workflows and public research downloads on the merge. Use [the runbook](docs/REFRESH.md) for later releases.

## Product decision

Prioritize applied analysts who must defend a local price comparison. [FAO FPMA](https://www.fao.org/giews/food-prices/price-tool/en/) compares periods, markets and seasons. [WFP Economic Explorer](https://dataviz.vam.wfp.org/GuineaBissau/economic/how-it-works) and [ALPS](https://vamresources.manuals.wfp.org/food-price-forecasting-and-alert-for-price-spikes) support screening and follow-up. Separate reporting lag, ordinary magnitude and historical flags here. [FEWS NET Explorer](https://fews.net/about-data-explorer) offers geographic and date filters, visualization, sharing and downloads. Its [market analysis](https://fews.net/topics/markets-and-trade) draws on [trade data](https://fews.net/data/markets-and-trade) beyond our observations. Name missing trade and access evidence explicitly. [World Bank monthly estimates](https://datacatalog.worldbank.org/search/dataset/0060166/monthly-food-price-estimates-by-product-and-market) use imputation. Preserve gaps here. Follow the open [Grapher](https://github.com/owid/owid-grapher) principle of inspectable data with charts. Connect one saved query to dated evidence and a reproducible bulletin without an account.

## Chromium lab and pilot

SQLite, local production web builds, 1366 / 390 px. Single automated runs, no network throttling or think time. No independent human testing. Warm cache and route prefetch vary. Times are elapsed milliseconds, not performance scores.

| Task | Baseline desktop / phone | Release candidate desktop / phone |
| --- | --- | --- |
| Niger | First unusual rise via discovery 1629 / 853 including 500 ms settling, 3 / 4 actions, Jan 2025 | Monitor from home 317 / 275, country filter 49 / 47, imported rice 32 / 31, first investigation 253 / 170, 4 actions, Oct 2026 |
| Evidence | Worked example and 34,971-byte brief via direct discovery 922 / 211 | From monitor result to peers 253 / 170, then preview and JSON 117 / 129, 3 actions in all. Prices CSV, context CSV and Markdown checked |
| Student | Existing worked example offered fixed brief | Home example then report and JSON 217 / 225, 3 actions. Pinned June 2024, print output generated |
| Returning user | No account-free watchlist | Save 46 / 44, open workspace from saved report 77 / 77. Export, remove, import and private-question recovery passed. No real prior diff |
| Research | Benchmark, register and spec 172 / 155 | Same 3 actions 164 / 146. Downloaded Niger YAML independently validated. CI handles the archived refit |

Different evidence and start points preclude general speedup claims. Monitoring and filters made zero API calls. One investigation request, zero more for preview or JSON. No horizontal overflow or axe WCAG A/AA rule violations in sampled monitor, report and workspace views. No accessibility certification. Python suite 499 passed before the last discovery edits. Real-data selection 33 passed, focused regressions and 91 web tests passed. Build, lint, static types and two monitor browser regressions passed. High-water memory during an isolated local price and context installation was 193 MiB, then 294 MiB on same-process restart. These exclude the full research bundle.

### Independent pilot script

Give an analyst, a student and a researcher the public home URL and one task each. Ask them to find a recent Niger staple movement, distinguish breadth from rarity and explain the peer denominator. Have them compare imported rice with CPI and an international quotation, then reproduce a sourced bulletin on a second device. Ask them to save a market and return after the next approved data release to identify corrections. Ask a researcher to download a benchmark task and reproduce it offline. Record time, clicks, unassisted completion, date or unit errors and missing evidence. Check the stored snapshot, report and denominators against the source before revealing the expected answer. Record no private notes or identifying details without consent.
