# Monthly data release

A maintainer runs this locally from the repository root on a committed revision with `uv sync --frozen` and the existing HDX HAPI app identifier. No scheduler or publisher is enabled. CI already exercises the archived benchmark and rebuilds episodes. Live refresh needs provider access, a potentially long POWER run and review of revisions. Free Actions capacity for those extra jobs has not been established.

## Prepare and run

Use an existing verified live lake or install the two current pins into a fresh directory. Use local SQLite for all steps. These commands leave the production API, Neon and archives untouched.

```sh
export DATABASE_URL=sqlite:///:memory: MARKET_ALMANAC_MODE=live
export DATA_DIR="$PWD/dist/baseline"
.venv/bin/market-almanac global install-prices
.venv/bin/market-almanac context install
.venv/bin/python -m market_almanac.refresh verify --data "$DATA_DIR"

work=dist/2027-02  # example only. Choose a new, unique suffix per delivery
.venv/bin/python -m market_almanac.refresh refresh --data "$DATA_DIR" --work "$work"
.venv/bin/python -m market_almanac.refresh check --work "$work"
c=$work/candidate
.venv/bin/python scripts/build_monitor.py --data "$work/data" --revisions "$c/revisions.json" \
  --prices "$c/prices_release.json" --context "$c/context_release.json" --out "$work/monitor"
```

* For an offline rehearsal, replace the second `refresh` with `replay` and use a separate work directory. This repackages the baseline. Never publish rehearsal files.
* To include NASA POWER, start with a lake containing the previously supported cells and add `--weather` to the refresh command. The fresh two-archive install has no weather. This requests an overlap starting two months before each cell's latest month, preserves earlier history and writes new local snapshots as needed. Older weather revisions require a separate full retrieval. The two market archives exclude weather. Retain the existing research bundle and weather vintages on the public service until a separate research-data release is reviewed.
* HDX country histories and IMF and World Bank source files are retrieved afresh each cycle to detect backfills and withdrawals. Discovery uses HDX food availability. Market counts and coordinates come from the reported prices. The optional directory of listed markets, including non-reporters, is omitted from monthly refreshes. Only complete, validated country runs proceed. Existing episode rows are reused for unchanged country and method pins. No provider retrieval occurs during a web request.
* After interruption rerun the identical command from the same revision. Inspect `$work/data/global/live/runs` for failed countries. Completed countries and validated IMF responses are reused. Three country attempts exhaust that run. Start a fresh directory if the inputs changed, attempts are exhausted, the retrieval spans incompatible vintages or the provider schema changed. Use one process per directory.
* Only a successful clean archive installation, hash and identity checks, and a checked copy of the prospective ledger produce `candidate/`. Never upload the work directory. It contains raw responses, caches and local logs.

## Review and promote

1. Inspect `SUMMARY.md`, `revisions.json` and source manifests. New months follow a series' previous last source month. Earlier additions and newly covered series are backfills. Corrections, metadata and missing records are flagged separately per series-month. Confirm removals against the source and check changed definitions, quality flags and duplicates. A revision is evidence about a delivery, not a new price shock. Skip an unchanged delivery.
2. Compare the monitor's country and context pins to both descriptors. Test its links, bulletin and exports against the staged lake with both auto-install flags off. Check licenses and attributions in the archive manifests, run the real-data suites, and review the changed coverage and all hash files. `check` covers files listed in `candidate.json`. The separate monitor builder validates both pins and creates a content-addressed file and index. Trust checksums only from a trusted checkout or separately verified manifest.
3. Keep [Retail Benchmark 1.0](benchmark/README.md) on the original v2 releases. CI and the repository reproduction script use `benchmark/archives.json` to keep the original archive URL and SHA-256 pins from `2602dfd`. CI reuses the managed inputs only if both hashes match. Do not regenerate historical benchmark files against revised inputs. Follow the [pilot protocol](benchmark/prospective.md). The candidate appends scores only for an eligible newer vintage after the target month, preserving each first value and each subsequent check. Review and commit only new ledger entries and the updated public summary together. No reportable performance until 12 distinct mature months.
4. Publish only the reviewed archive and checksum pairs under the exact new tags and filenames in each descriptor. Verify both downloads independently. In one PR copy `context_release.json` into `packages/market-almanac/src/market_almanac/context/` and the price descriptor, `market_release.json`, registry and market index into its sibling `globaldata/`. Ship the new monitor binary and index together in `apps/web/public/monitor/`. Retain previous releases. The lock binds both descriptors, coverage files and catalog hashes. Environment URL/hash overrides are for isolated operator-managed deployments and require equivalent checks.
5. Follow [deployment verification](DEPLOYMENT.md) using a clean volume, both host SHAs, readiness, country and context snapshot IDs and a worked investigation. Test a saved view returning from the previous release. Old volumes can contain conflicting immutable files. Keep the previous volume and Git revision available for rollback. An incomplete installation or failed checksum requires a fresh verified install, never manual overwriting of a partition.

## Monitor definitions and extension points

Run `uv run python scripts/build_monitor.py` on the verified current lake to reproduce the initial edition. Use the explicit revision arguments above for later editions. The static gzip payload contains latest valid points and compact indicators. The client verifies SHA-256 before decoding. Serve it over HTTPS or localhost. No price history scans run on Render. The first release has no earlier comparison. Later workspace changes compare the two referenced releases, with withdrawn series identifiable by exact ID even when no current row remains.

The builder checks calendar returns against the catalog. Each is current price divided by the exact one- or twelve-month lag minus one. Three consecutive changes require four monthly observations. The annual historical screen uses only the existing shock-1 episode peak. Broad means at least two thirds move the same way among five or more valid monthly pairs sharing the latest month, country, commodity, unit, currency, price type and source flag. The row count excludes the focal market. These are descriptive rules. The Investigator uses its own documented peer window and eligibility. A stale label means a lag of three or more UTC calendar months.

Add countries through the registry and optional display regions in the builder. Add exact commodity mappings in `context/data/benchmark_mappings.json` after source review. In `apps/web/src/app/monitor`, country and commodity scopes calculate unweighted medians and ranges inside matched groups for the latest filtered month. They withhold groups under three or with duplicate market codes. There is no national price index. IMF and World Bank indicator dates vary. Use the investigation for event-aligned evidence. Its client-side bulletin uses the same pinned response as its preview. See `apps/web/src/app/investigate/bulletin.ts` and `apps/web/src/lib/workspace.ts` for the export schema and local storage limits. Keep JSON exports private when they contain research questions.
