"use client";

import { useMemo, useState, useRef } from "react";
import Link from "next/link";
import index from "../../../../public/studio/index.json";
import { Chart, usePalette, baseOption, type ChartHandle } from "@/components/chart";
import { inputClass, Note, Panel, Stat } from "@/components/ui";
import { download } from "@/lib/format";
import { labels, contextKey, type Design, type Source, type Panel as Data, type Sample } from "./dataset";
import { summarize, correlation, quantile, groupKey, csv } from "./analysis";
import { action } from "./evidence";

const attribution = [index.attribution, ...new Set(index.sources.map((s) => s.licence.attribution))];
const definition = {
  month: "Reference month, YYYY-MM. No observations before the chosen window enter transformations.",
  id: "Source price series. Market code, name, coordinates in degrees, source flag, price type, currency and unit travel with each row.",
  price:
    "Positive nominal observation, local currency per stated unit. Missing and excluded prices remain blank, with reason.",
  log_price: "Natural logarithm of price.",
  dlog: "ln(price / previous calendar price), unscaled. dlog_ columns apply this to each context level. Recorded base breaks suppress the crossing change.",
  pct: "100 × (price / previous month − 1).",
  yoy: "100 × (price / price 12 months earlier − 1). Exact endpoints only.",
  index100: "100 × price / first valid price in window for each series. Different base months can impede comparison.",
  ma3: "Mean price, trailing three months through current month, complete windows.",
  sd12: "Sample standard deviation of twelve consecutive monthly log changes through current month.",
  relative: "Local log change less headline CPI log change. Observed relative movement only.",
  lag: "lag_k gives the selected reference log change k months earlier. Missing months stay blank.",
};
function num(x: unknown) {
  return x == null ? "—" : typeof x === "number" ? Number(x.toPrecision(4)) : String(x);
}
function writeCsv(name: string, rows: object[]) {
  // Provide the source note once, without inserting a non-tabular preamble.
  const body = csv(rows.map((row, i) => ({ ...row, source_note: i === 0 ? attribution.join(" ") : "" })));
  download(name + ".csv", body);
}
function Table({ rows }: { rows: object[] }) {
  if (!rows.length) return null;
  return (
    <div className="my-3 max-h-72 overflow-auto" tabIndex={0}>
      <table className="w-full whitespace-nowrap text-left text-sm">
        <thead className="sticky top-0 bg-surface-2">
          <tr>
            {Object.keys(rows[0]).map((k) => (
              <th key={k} scope="col" className="p-2 font-medium">
                {k}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-line">
              {Object.values(r).map((v, j) => (
                <td key={j} className="p-2">
                  {num(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Group({ group, panel, spec }: { group: Sample[]; panel: Data; spec: Design }) {
  const chart = useRef<ChartHandle>(null);
  const p = usePalette();
  const { dataset: d } = spec;
  const [metric, setMetric] = useState("growth");
  const [rawLag, setLag] = useState(0);
  const lag = d.lags.includes(rawLag) ? rawLag : d.lags[0];
  const { trend, pairs } = useMemo(() => summarize(group, panel), [group, panel]);
  const exposure = group[0].rows;
  const comparisons = d.lags.map((k) => {
    const matches = trend.flatMap(({ growth }, i) => {
      const x = exposure[i]["lag_" + k];
      return growth !== null && typeof x === "number" ? [[x, growth]] : [];
    });
    return { lag: k, months: matches.length, r: correlation(matches), matches };
  });
  const match = comparisons.find((x) => x.lag === lag)!;
  const needed = Math.max(36, 6 * (1 + d.lags.length));
  const n = trend.filter((t, i) => t.changes >= 5 && d.lags.every((k) => exposure[i]["lag_" + k] !== null)).length;
  const gr = trend.flatMap((t) => (t.growth === null ? [] : [t.growth]));
  const styles: Record<string, string> = {
    growth: "Log changes",
    median: "Nominal price",
    indexed: "Index",
    volatility: "Volatility",
    ...(d.indicators.includes("cpi") ? { relative: "Relative growth" } : {}),
    dispersion: "Dispersion",
    scatter: "Lag scatter",
    location: "Distance & gaps",
  };
  const use = Object.hasOwn(styles, metric) ? metric : "growth";
  const xLabel = use === "location" ? "Great-circle distance · km" : labels[d.exposure] + " log change · lag " + lag;
  const yLabel = use === "location" ? "Median absolute log gap" : "Median local log change";
  const scatter = use === "location" || use === "scatter";
  const lines = {
    median: { name: group[0].entity.currency + " / " + group[0].entity.unit, data: trend.map((t) => t.median) },
    dispersion: { name: "ln(Q75 / Q25)", data: trend.map((t) => t.dispersion) },
    relative: { name: "Growth less headline inflation", data: trend.map((t) => t.relative) },
    volatility: { name: "Median 12-month SD", data: trend.map((t) => t.volatility) },
  };
  const anchor = trend.findIndex((t, i) => t.median !== null && exposure[i][d.exposure] != null);
  const rebase = (values: (number | null)[]) =>
    values.map((v, i) => (i >= anchor && v && values[anchor] ? (100 * v) / values[anchor]! : null));
  const series =
    use === "growth"
      ? [
          { name: "Local median", data: trend.map((r) => r.growth) },
          { name: labels[d.exposure] + " · " + lag + "m", data: exposure.map((r) => r["lag_" + lag]) },
        ]
      : use === "indexed"
        ? [
            { name: "Local median", data: rebase(lines.median.data) },
            { name: labels[d.exposure], data: rebase(exposure.map((r) => r[d.exposure] as number | null)) },
          ]
        : [lines[use as keyof typeof lines] ?? lines.median];
  const coordinates =
    use === "location"
      ? pairs.filter((v) => v.km !== null && v.median_abs_log_gap !== null).map((v) => [v.km, v.median_abs_log_gap])
      : match.matches;
  const missing = scatter ? !coordinates.length : !series.some((s) => s.data.some((x) => x !== null));
  const option = p
    ? {
        ...baseOption(p),
        animation: false,
        color: [p.rain, p.grain],
        tooltip: { trigger: scatter ? "item" : "axis", confine: true, renderMode: "richText" },
        grid: { left: 60, right: 25, bottom: scatter ? 60 : 36, top: 55 },
        legend: { show: !scatter, textStyle: { color: p.ink2 }, top: 0 },
        xAxis: scatter
          ? {
              type: "value",
              name: xLabel,
              nameLocation: "middle",
              nameGap: 30,
              axisLabel: { color: p.ink3 },
              nameTextStyle: { color: p.ink2 },
            }
          : { type: "category", data: panel.calendar, axisLabel: { color: p.ink3, hideOverlap: true } },
        yAxis: {
          type: "value",
          scale: true,
          name: scatter ? yLabel : "",
          nameLocation: "end",
          nameTextStyle: { align: "left", color: p.ink2 },
          axisLabel: { color: p.ink3 },
          splitLine: { lineStyle: { color: p.line, type: "dashed" } },
        },
        series: scatter
          ? [{ type: "scatter", data: coordinates, symbolSize: 7 }]
          : series.map((s) => ({ ...s, type: "line", symbolSize: 4, showSymbol: true, connectNulls: false })),
      }
    : null;
  return (
    <div className="mt-4 space-y-3 text-sm">
      <div className="flex flex-wrap gap-1">
        {Object.entries(styles).map(([k, v]) => (
          <button key={k} className={action} aria-pressed={use === k} onClick={() => setMetric(k)}>
            {v}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label>
          Reference lag{" "}
          <select className={inputClass} value={lag} onChange={(e) => setLag(Number(e.target.value))}>
            {d.lags.map((k) => (
              <option key={k} value={k}>
                {k} mo
              </option>
            ))}
          </select>
        </label>
        {!missing && (
          <button className="text-rain underline print:hidden" onClick={() => chart.current?.downloadPng(use + ".png")}>
            Save chart · PNG
          </button>
        )}
      </div>
      {missing ? (
        <Note>No observations support this comparison. Check overlap, coordinates and market counts below.</Note>
      ) : (
        <Chart ref={chart} option={option} ariaLabel={styles[use] + " · " + groupKey(group[0])} height={290} />
      )}
      {use === "indexed" && anchor >= 0 && (
        <p>
          Group median price and reference level each equal 100 in {trend[anchor].month}, their first overlapping month.
          No lag applied. Series indices in the CSV use individual bases.
        </p>
      )}
      {use === "volatility" && (
        <p>
          Median sample standard deviation of 12 consecutive log changes. Monthly table shows the number of complete
          windows.
        </p>
      )}
      {use === "relative" && (
        <p>
          Median local log change less monthly headline CPI log change. Adjustments do not identify an inflation effect.
        </p>
      )}
      <p className="text-ink-2">
        {group.length} selected series. Each reporting market counts once per month. Composition can change. Gaps remain
        blank. A median of changes differs from a change in medians.
      </p>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Months with growth" value={gr.length + " / " + trend.length} />
        <Stat label="Median log change" value={num(quantile(gr))} />
        <Stat label="Middle 50% of growth" value={num(quantile(gr, 0.25)) + " to " + num(quantile(gr, 0.75))} />
        <Stat label="Model overlap" hint="All lags, ≥5 changes" value={n + " months"} />
      </div>
      <h3 className="pt-2 font-medium">Transmission lab · {labels[d.exposure]}</h3>
      <Table rows={comparisons.map((c) => ({ lag: c.lag, months: c.months, Pearson: c.r }))} />
      <p>
        Pairwise Pearson correlations use aligned monthly log changes, with a minimum of 12 nonconstant pairs. Each lag
        can use different months. Trending levels can produce spurious associations.
      </p>
      {spec.study_type === "associational" && (
        <Note tone={n < needed ? "warn" : "info"}>
          {n < needed
            ? "Need " + needed + " complete months with five or more market changes each. This model will be withheld."
            : "Run the downloaded design locally for joint distributed lag OLS, conditioning checks and sensitivity analysis."}{" "}
          One row per month and group limits duplication of common shocks. Repeated prices, correlated markets, serial
          dependence and multiple comparisons still preclude significance claims.
        </Note>
      )}
      {d.indicators.includes("world") && (
        <p className="text-ink-2">
          {d.commodity === "Maize" ? "US yellow maize" : "Thai 5% broken rice"} in USD per metric ton.{" "}
          {index.mappings[d.commodity].limitations[0]} This quotation excludes landed costs.
        </p>
      )}
      <details>
        <summary className="cursor-pointer text-rain">Monthly medians, dispersion and seasonality</summary>
        <p className="mt-2">
          Growth and CPI-relative growth use unscaled natural log changes. Dispersion uses ln(Q75 / Q25) for three or
          more markets, with linearly interpolated quantiles. Levels alone cannot identify integration.
        </p>
        <Table rows={trend} />
        <button className={action} onClick={() => writeCsv("monthly", trend)}>
          Monthly CSV
        </button>
        <Table
          rows={Array.from({ length: 12 }, (_, i) => {
            const values = trend
              .filter((t) => Number(t.month.slice(-2)) === i + 1)
              .flatMap((t) => (t.growth === null ? [] : [t.growth]));
            return { month: i + 1, years: values.length, median_growth: quantile(values) };
          })}
        />
      </details>
      <details open={use === "location"}>
        <summary className="cursor-pointer text-rain">Spatial comparisons · {pairs.length} market pairs</summary>
        <p className="my-2">
          Haversine distance on a sphere of radius 6,371.0088 km measures geographic separation. It reveals neither
          travel costs nor trade routes. Each pair uses its own aligned months. Common shocks and changing coverage can
          distort comparisons. No significance tests.
        </p>
        {pairs.length ? (
          <>
            <p>
              Absolute log ratios use paired levels. Correlations use paired monthly log changes. Both large counts
              months when each absolute log change reached 0.10.
            </p>
            <p>Showing up to 100 nearest pairs. Download all pairs for the complete comparison.</p>
            <Table rows={pairs.slice(0, 100)} />
            <button className={action} onClick={() => writeCsv("pairs", pairs)}>
              Pair CSV
            </button>
          </>
        ) : (
          <Note>Select between two and 100 compatible markets to compute all pairs.</Note>
        )}
      </details>
    </div>
  );
}

export function Results({ panel, spec, sources }: { panel: Data; spec: Design; sources: Record<string, Source> }) {
  const [picked, pick] = useState("");
  const [id, show] = useState("");
  const groups = useMemo(() => {
    const groups = new Map<string, Sample[]>();
    for (const s of panel.eligible) {
      const key = groupKey(s);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key)!.push(s);
    }
    return groups;
  }, [panel]);
  const group = groups.get(picked) ?? groups.values().next().value!;
  const { dataset: d } = spec;
  const series = panel.eligible.find((s) => s.entity.id === id) ?? panel.eligible[0];
  const rows = useMemo(() => panel.eligible.flatMap((s) => s.rows), [panel]);
  const missing = useMemo(
    () =>
      Object.keys(rows[0])
        .filter((k) => !["reason"].includes(k))
        .map((k) => ({
          variable: k,
          available: rows.filter((r) => r[k] != null).length,
          missing: rows.filter((r) => r[k] == null).length,
          paired_price: rows.filter((r) => r[k] != null && r.price !== null).length,
        })),
    [rows],
  );
  const pins = spec.population.countries.map((iso) => ({
    iso,
    ...(index.countries as Record<string, object>)[iso],
    indicators: d.indicators.map((k) => {
      const c = sources[iso].context[contextKey(k, d.commodity)];
      return c
        ? { column: k, key: c.key, unit: c.unit, breaks: c.breaks, latest: Object.keys(c.values).sort().at(-1) }
        : { column: k, status: "absent" };
    }),
  }));
  const meta = {
    spec,
    pins,
    definition,
    attribution,
    context: index.context,
    sources: index.sources,
    missing,
    audit: panel.samples.map(({ entity: s, n, rejected }) => ({
      id: s.id,
      n,
      rejected,
      excluded: s.excluded,
      refs: s.refs,
    })),
  };
  return (
    <>
      <Panel
        title="Compare compatible markets"
        note="Choose one country, product, price type, source flag, currency and unit at a time."
      >
        <select
          className={inputClass + " w-full"}
          aria-label="Analysis group"
          value={groupKey(group[0])}
          onChange={(e) => pick(e.target.value)}
        >
          {[...groups].map(([k, v]) => (
            <option key={k} value={k}>
              {k} · {v.length} series
            </option>
          ))}
        </select>
        <Group group={group} panel={panel} spec={spec} />
      </Panel>
      <Panel id="export" title="Inspect & export" note="Preview one series. Downloads cover every eligible group.">
        <div className="space-y-3 text-sm">
          <select
            className={inputClass + " w-full"}
            aria-label="Preview series"
            value={series.entity.id}
            onChange={(e) => show(e.target.value)}
          >
            {panel.eligible.map(({ entity: s }) => (
              <option key={s.id} value={s.id}>
                {s.country} · {s.market} · {s.currency}/{s.unit} · {s.id}
              </option>
            ))}
          </select>
          <Table
            rows={series.rows.map(({ month, price, dlog, ...rest }) => ({
              month,
              price,
              dlog,
              reference: rest[d.exposure],
              ...rest,
            }))}
          />
          <div className="flex flex-wrap gap-2 print:hidden">
            <button className={action} onClick={() => writeCsv("panel", rows)}>
              Download panel CSV
            </button>
            <button
              className={action}
              onClick={() => download("metadata.json", JSON.stringify(meta, null, 2), "application/json")}
            >
              Metadata & exclusions · JSON
            </button>
          </div>
          <p>
            Preview rounded to four significant digits. CSV keeps numeric precision and a source note on the first row.
            Metadata includes your question. Keep it with the data.
          </p>
          {pins.map((p) => (
            <p key={p.iso}>
              {p.iso} ·{" "}
              {p.indicators
                .map(
                  (i) =>
                    i.column +
                    " " +
                    (i.latest ? "through " + i.latest : "unavailable") +
                    (i.breaks?.length ? " · breaks " + i.breaks.join(", ") : ""),
                )
                .join(" · ")}
            </p>
          ))}
          <details>
            <summary className="cursor-pointer text-rain">Missingness · series-month cells</summary>
            <p>Repeated country or global values count once per panel row here. These are not independent shocks.</p>
            <Table rows={missing} />
          </details>
          <details>
            <summary className="cursor-pointer text-rain">Variable dictionary & source lineage</summary>
            <dl className="my-3 space-y-2">
              {Object.entries(definition).map(([k, v]) => (
                <div key={k}>
                  <dt className="font-medium">{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            <p>
              Price release {index.release} · context {index.context}. Price reporting periods may span midmonth to
              midmonth. Latest coverage can be partial. Provider publication dates for individual price observations are
              unknown. Retrospective data may include revisions. FX is a period average. No conversion is applied.
            </p>
            <pre tabIndex={0} className="code-block">{JSON.stringify(pins, null, 2)}</pre>
            {attribution.map((a) => (
              <p className="my-2 break-words" key={a}>
                {a}
              </p>
            ))}
            <Link className="underline" href="/data">
              Data and provenance
            </Link>
          </details>
        </div>
      </Panel>
    </>
  );
}
