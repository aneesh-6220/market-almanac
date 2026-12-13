# Prospective pilot v1

This is a small exercise in issuing auditable monthly forecasts. It does not test the flagship economic model. The pilot deliberately uses transparent methods that require only a local copy of a single WFP country partition. No hosted compute, API requests or database connections occur during issuance, scoring or export.

## Rule fixed before scoring

For origin month $m$ in UTC, issue once per selected series for month $m+1$. The last eligible monthly price is $p_{m-2}$, so the forecast is **one month ahead of the issue month and three steps from the last usable price**. The distinction matters because WFP reference periods may extend into the following month. Only positive finite, unflagged retail actuals retrieved after their reference period ended and by issue time qualify. Published dates, where present, must precede or equal retrieval. Twelve consecutive months through the cutoff must each have exactly one record. The series key, market and commodity names and coordinates must remain stable. Any ineligible series aborts the entire requested issuance. Never trim a failed batch to improve reported performance. A snapshot already containing a target or later month for a requested series is refused.

| Point forecast | Rule |
| --- | --- |
| median3 | Median of prices for months $m-4,m-3,m-2$ |
| no_change | Price in month $m-2$ |
| seasonal | Price in month $m-11$, the target month a year earlier |

No intervals or probabilities are asserted. The primary descriptive loss is $|\log(\hat p)-\log(p)|$ using the first qualifying value **we observe** in the ordered scoring snapshots. We cannot recover unobserved earlier provider vintages. Compute a mean across scored series within each target month and then a mean across those months. All three methods share the same observations. No aggregate performance is exported until at least twelve distinct target months have qualifying observations. This administrative minimum covers a seasonal cycle, without establishing power, independence or generalizability. The ledger contains the raw arithmetic for audit throughout.

The [December 2026 issuance](ledger/00000001.json) in commit b8b7f1c took the first three series IDs in lexical order among 53 Niger imported-rice retail histories with twelve consecutive clean actuals from November 2025 through October 2026 in the [global-prices-v2 snapshot](https://github.com/aneesh-6220/market-almanac/releases/tag/global-prices-v2). This convenience cohort is deliberately small. It cannot represent Niger or global markets. Retain these IDs for subsequent monthly issues. If the cohort cannot be issued in full, record a skipped origin in the maintenance log. Never reconstruct a missed forecast. Future changes to the pilot require a separately versioned design.

## Issuing and anchoring

Use a Git checkout with `uv sync --frozen` and committed algorithm files. From the repository root, the following command is specific to **December 2026**. It uses real UTC time, with no date override. If a batch already exists, inspect it with `summary` instead of rerunning issuance.

```sh
export DATABASE_URL=sqlite:///./data/pilot.db
P=market_almanac.benchmark.prospective
L=docs/benchmark/ledger
.venv/bin/python -m "$P" issue "$L" data/lake/live/partitions/prices/NER/20261118T020240_33e3d9 \
  --sha256 97194793ca4b1f032b1980ffa473c9345600b51b0325cd37c459d2aa36364e46 \
  --series ps_05bdfeee283ba9db ps_084e86b566aa424a ps_0e83e22c363f3768
.venv/bin/python -m "$P" summary "$L" > apps/web/public/benchmark/prospective.json
```

Commit and publish the ledger and summary immediately, before the target month. Retain independent evidence of receipt time and the published head digest. A local timestamp and hash chain alone cannot prove when forecasts existed or detect complete replacement. Only call a forecast publicly time-anchored after verifying the external record. Supply the last independently recorded head via `--anchor` on later commands to detect deleted or replaced history. A missing ledger without an anchor yields an empty summary.

Each eight-digit JSON file is a batch. Shared fields give the UTC timestamp, configuration, code revision, source snapshot ID, retrieval timestamp, hashes of the exact source Parquet and manifest, previous digest and version. Each issue record identifies the series, horizon, cutoff and point forecasts. The ID is the SHA-256 of the encoded array `["pilot-v1",series_id,target]`. The batch digest covers the object without its own `sha256` field. Encoding uses Python JSON defaults with sorted keys, no separator whitespace, finite numbers only and one final newline. Publishing uses a local filesystem hard link that fails if the sequence number exists. Commit the complete ledger. Do not edit existing files.

## Monthly refresh and scoring

With an authorized HDX app identifier and provider quota, make one country refresh using the existing local ingestion tool. Keep the environment above, set `DATA_DIR` to a dedicated local directory and preserve every scoring partition. Confirm successful retrieval in the run log. An unchanged snapshot does not create a new scoring vintage.

```sh
export DATA_DIR=./data/pilot
.venv/bin/market-almanac global ingest --mode live --countries NER --concurrency 1
```

After reviewing the new partition manifest, set `SNAPSHOT` to its directory name, `PIN` to the verified Parquet SHA-256 and `HEAD_DIGEST` to the previous published digest. For later issuance, substitute this same new partition and hash in the issue command and pass the latest anchor. The score command is appropriate only after a target month ends and a newer vintage exists.

```sh
.venv/bin/python -m "$P" score "$L" "$DATA_DIR/lake/live/partitions/prices/NER/$SNAPSHOT" \
  --sha256 "$PIN" --anchor "$HEAD_DIGEST"
.venv/bin/python -m "$P" summary "$L" --anchor "$HEAD_DIGEST" > apps/web/public/benchmark/prospective.json
```

Every scoring pass checks all due forecasts in the source country. An absent, duplicate, incompatible, invalid or unavailable observation yields an explicit null with a reason. First and subsequent observed values, including revisions, stay separate. Later withdrawals remain visible in the ledger. Summary counts use the first valid observation throughout. Pending means never checked, missing means checked without any valid observation, and revised is a subset of matured. A late first observation can change the historical average. Preserve and republish the new ledger head and summary together. This workflow is maintainer-triggered. No scheduler is installed.

Source attribution is WFP via HDX HAPI under CC BY-IGO. These forecasts and scores are adaptations without endorsement by WFP, HDX or OCHA. See [source and redistribution notes](../DATA_SOURCES.md). Keep provider credentials out of manifests and commits.

Run `.venv/bin/pytest tests/test_prospective.py` for a complete offline synthetic cycle including delayed observations, revised values, twelve target months, tampering and forecast duplication.
