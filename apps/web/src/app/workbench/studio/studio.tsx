"use client";

import { useQueries } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import Link from "next/link";
import index from "../../../../public/studio/index.json";
import { SaveView, useSavedQuestion } from "@/components/save-view";
import { inputClass, Loading, Note, Panel, Stat } from "@/components/ui";
import { download } from "@/lib/format";
import { useFilterState } from "@/lib/url-state";
import {
  type Edition,
  type Design,
  type Source,
  fetchSource,
  labels,
  indicators,
  inspect,
  validate,
  build,
} from "./dataset";
import { action } from "./evidence";
import { Results } from "./results";

const rice = "Rice (imported)";
const questions = {
  descriptive: "How do price changes and dispersion vary across observed markets?",
  associational: "How do local monthly price changes relate to current and lagged changes in the reference series?",
  predictive: "Which monthly price features are available by this information cutoff?",
};
const edition: Edition = index;
const choices = Object.entries(edition.countries).sort((a, b) => a[1].name.localeCompare(b[1].name));
const toggle = (v: string, values: string[]) => (values.includes(v) ? values.filter((t) => t !== v) : values.concat(v));
const field = inputClass + " mt-1 block w-full";
const command = "uv run python -m market_almanac.studio spec.json --out result";
type D = Design["dataset"];

export function Studio() {
  const { get, set, href } = useFilterState();
  const [draft, write] = useState<string>();
  const saved = useSavedQuestion();
  const mode = (get("mode") || "descriptive") as Design["study_type"];
  const [region, filter] = useState("");
  const question = draft ?? (saved || questions[mode] || "");
  const countries = (get("countries") || "NER").split(",");
  const food = (get("food") || rice) as D["commodity"];
  const exposure = (get("exposure") || "world") as D["exposure"];
  const context = (get("context") || "world,cpi,fx").split(",") as D["indicators"];
  const selected = get("ids") ? get("ids").split(",") : [];
  const spec: Design = {
    spec_version: "ma-research-spec/1",
    id: "studio-study",
    title: "Research Studio",
    question: question.trim(),
    hypothesis: "Exploratory comparisons only",
    estimand:
      mode === "associational"
        ? "Distributed lag slopes for group median monthly log change"
        : "Observed market-month prices and calendar transformations",
    study_type: mode,
    population: {
      countries,
      price_types: [(get("type") || "Retail") as "Retail" | "Wholesale"],
      min_coverage: Number(get("coverage") || 60) / 100,
      min_observations: Number(get("minimum") || 36),
      require_coordinates: !!get("geo"),
    },
    dataset: {
      version: 1,
      release: "ac992af3b73508e1",
      commodity: food,
      start: get("start") || "2017-01",
      end: get("end") || (mode === "predictive" ? "2026-10" : "2026-09"),
      series: selected,
      unit: get("unit"),
      currency: get("currency"),
      flag: get("flag") as D["flag"],
      balanced: !!get("balanced"),
      indicators: context,
      exposure,
      lags: (get("lags") || "0,1,2,3").split(",").map(Number),
      cutoff: mode === "predictive" ? get("cutoff") || "2026-12" : "",
      delay: mode === "predictive" ? Number(get("delay") || 2) : 2,
    },
  };
  const { dataset: d, population: p } = spec;
  const validCountries =
    countries.length <= 4 &&
    countries.length === new Set(countries).size &&
    countries.every((c) => edition.countries[c]?.commodities?.includes(food));
  const { files, sources } = useQueries({
    queries: (validCountries ? countries : []).map((iso) => ({
      queryKey: ["studio", index.release, iso],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchSource(edition, iso, signal),
      staleTime: Infinity,
      gcTime: 60_000,
      retry: false,
    })),
    combine: (files) => ({
      files: files.map((f) => ({ isError: f.isError, isPending: f.isPending })),
      sources: Object.fromEntries(files.flatMap((f, i) => (f.data ? [[countries[i], f.data] as const] : []))),
    }),
  });
  const list = countries
    .slice(0, 4)
    .flatMap(
      (c) =>
        sources[c]?.series
          ?.filter((s) => s.commodity === food && s.type === p.price_types[0])
          .map((s) => ({ ...s, country: c })) ?? [],
    )
    .sort((a, b) => a.market.localeCompare(b.market));
  const change = (patch: Record<string, string>) => {
    if (saved) write(question);
    set(patch);
  };
  const reset = { ids: "", currency: "", unit: "", flag: "" };
  function select(label: string, key: string, value: string, options: string[], any = false) {
    return (
      <label>
        {label}
        <select
          className={field}
          value={value}
          onChange={(e) => change({ ...(key === "type" ? reset : {}), [key]: e.target.value })}
        >
          {any && <option value="">Any</option>}
          {options.map((v) => (
            <option key={v}>{v}</option>
          ))}
          {value && !options.includes(value) && <option value={value}>{value} · unavailable</option>}
        </select>
      </label>
    );
  }
  function date(label: string, key: string, value: string) {
    return (
      <label className="min-w-0">
        {label}
        <input
          type="month"
          className={field}
          value={value}
          placeholder="YYYY-MM"
          onChange={(e) => change({ [key]: e.target.value })}
        />
      </label>
    );
  }
  return (
    <div className="space-y-5">
      <nav className="flex flex-wrap gap-4 text-sm text-rain underline print:hidden" aria-label="Research templates">
        <Link
          onClick={() => {
            write(undefined);
            filter("");
          }}
          href="/workbench/studio"
        >
          Market dispersion
        </Link>
        <Link
          onClick={() => {
            write(undefined);
            filter("");
          }}
          href="/workbench/studio?countries=NER,MLI,BFA,BEN&mode=associational&minimum=90&coverage=80&unit=KG&currency=XOF&flag=actual"
        >
          Imported rice transmission
        </Link>
        <Link
          onClick={() => {
            write(undefined);
            filter("");
          }}
          href="/workbench/studio?food=Maize&exposure=cpi"
        >
          Maize and inflation
        </Link>
        <Link
          onClick={() => {
            write(undefined);
            filter("");
          }}
          href="/workbench/studio?mode=predictive"
        >
          Cutoff-aware features
        </Link>
      </nav>
      <div className="grid items-start gap-5 lg:grid-cols-[21rem_minmax(0,1fr)]">
        <Panel title="Dataset builder" className="print:hidden">
          <div className="space-y-4 text-sm">
            <label className="block">
              Research question
              <textarea
                className={field + " h-20 py-2"}
                maxLength={1000}
                value={question}
                onChange={(e) => write(e.target.value)}
              />
            </label>
            <label className="block">
              Research objective
              <select
                className={field}
                value={mode}
                onChange={(e) => {
                  write(question === questions[mode] ? undefined : question);
                  set({ mode: e.target.value, cutoff: "", delay: "" });
                }}
              >
                <option value="descriptive">Describe prices and dispersion</option>
                <option value="associational">Estimate associations locally</option>
                <option value="predictive">Prepare predictive features</option>
              </select>
            </label>
            <div className="grid grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-2">
              <label>
                Commodity
                <select
                  className={field}
                  value={food}
                  onChange={(e) => {
                    const next = e.target.value;
                    const keep = countries.filter((c) => edition.countries[c]?.commodities.includes(next));
                    change({ ...reset, food: next, countries: keep.join(",") });
                    filter("");
                  }}
                >
                  <option>{rice}</option>
                  <option>Maize</option>
                </select>
              </label>
              {select("Price type", "type", p.price_types[0], ["Retail", "Wholesale"])}
            </div>
            <fieldset>
              <legend>Countries · up to four</legend>
              <div className="my-2 flex flex-wrap gap-1">
                {countries.slice(0, 4).map((iso, i) => (
                  <button
                    key={i}
                    className="rounded bg-surface-2 px-2 py-1"
                    disabled={countries.length === 1}
                    onClick={() => change({ ...reset, countries: toggle(iso, countries).join(",") })}
                  >
                    {edition.countries[iso]?.name || iso}
                    {countries.length > 1 ? " ×" : ""}
                  </button>
                ))}
              </div>
              <div className="flex gap-1">
                <select
                  className={field}
                  value={region}
                  aria-label="Filter by region"
                  onChange={(e) => filter(e.target.value)}
                >
                  <option value="">All regions</option>
                  {[...new Set(choices.map(([, c]) => c.region))].sort().map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </select>
                <select
                  aria-label="Add country"
                  className={field}
                  value=""
                  disabled={countries.length >= 4}
                  onChange={(e) => change({ ...reset, countries: countries.concat(e.target.value).join(",") })}
                >
                  <option value="" disabled>
                    Add country
                  </option>
                  {choices
                    .filter(
                      ([iso, c]) =>
                        !countries.includes(iso) && c.commodities.includes(food) && (!region || region === c.region),
                    )
                    .map(([iso, c]) => (
                      <option key={iso} value={iso}>
                        {c.name}
                      </option>
                    ))}
                </select>
              </div>
            </fieldset>
            <div className="grid grid-cols-2 gap-2">
              {date("First month", "start", d.start)}
              {date("Last month", "end", d.end)}
              {(["minimum", "coverage"] as const).map((k) => (
                <label key={k}>
                  {k === "minimum" ? "Min. months" : "Min. coverage %"}
                  <input
                    className={field}
                    type="number"
                    min={k === "minimum" ? 24 : 1}
                    max={k === "minimum" ? 240 : 100}
                    value={get(k) || (k === "minimum" ? 36 : 60)}
                    onChange={(e) => change({ [k]: e.target.value })}
                  />
                </label>
              ))}
            </div>
            {mode === "predictive" && (
              <div className="space-y-2">
                <div className="grid grid-cols-2 gap-2">
                  {date("Cutoff · month end", "cutoff", d.cutoff)}
                  {select("Delay · months", "delay", String(d.delay), ["2", "3", "4", "5", "6"])}
                </div>
                <Note>
                  One archived edition, available by December 2026. Assume this delay for all features. Historical first
                  releases are unknown. No backtest or forecast is issued.
                </Note>
              </div>
            )}
            <details open={selected.length > 0 || !!(d.unit || d.flag || d.currency)}>
              <summary className="cursor-pointer text-rain">
                Markets, units & quality · {selected.length || "all"}
              </summary>
              <div className="my-3 grid grid-cols-2 gap-2">
                {(["unit", "currency", "flag"] as const).map((k) => (
                  <div key={k}>
                    {select(
                      k === "flag" ? "Source flag" : k === "unit" ? "Unit" : "Currency",
                      k,
                      d[k],
                      [...new Set(list.map((s) => s[k]))],
                      true,
                    )}
                  </div>
                ))}
              </div>
              <label className="block">
                <input
                  type="checkbox"
                  checked={d.balanced}
                  onChange={(e) => change({ balanced: e.target.checked ? "1" : "" })}
                />{" "}
                Complete price histories only
              </label>
              <label className="block">
                <input
                  type="checkbox"
                  checked={p.require_coordinates}
                  onChange={(e) => change({ geo: e.target.checked ? "1" : "" })}
                />{" "}
                Require coordinates
              </label>
              <button className="my-2 text-rain underline" onClick={() => change(reset)}>
                Clear market filters
              </button>
              <fieldset className="max-h-48 overflow-auto">
                <legend>Include specific series · empty includes all</legend>
                {list.map((s) => (
                  <label key={s.id} className="block border-t border-line py-2">
                    <input
                      type="checkbox"
                      checked={selected.includes(s.id)}
                      onChange={() => change({ ids: toggle(s.id, selected).join(",") })}
                    />{" "}
                    {s.country} · {s.market} · {s.currency}/{s.unit} · {s.flag}
                  </label>
                ))}
              </fieldset>
            </details>
            <fieldset>
              <legend className="mb-1 font-medium">Context to include</legend>
              {indicators.map((k) => (
                <label key={k} className="block py-1">
                  <input
                    type="checkbox"
                    disabled={exposure === k}
                    checked={context.includes(k)}
                    onChange={() => change({ context: toggle(k, context).join(",") })}
                  />{" "}
                  {labels[k]}
                </label>
              ))}
            </fieldset>
            <label className="block">
              Reference for lagged changes
              <select
                className={field}
                value={exposure}
                onChange={(e) =>
                  change({ exposure: e.target.value, context: [...new Set([...context, e.target.value])].join(",") })
                }
              >
                {indicators.map((k) => (
                  <option key={k} value={k}>
                    {labels[k]}
                  </option>
                ))}
              </select>
            </label>
            <fieldset>
              <legend>Calendar lags · months</legend>
              <div className="mt-2 flex flex-wrap gap-1">
                {Array.from({ length: 13 }, (_, k) => (
                  <button
                    key={k}
                    className={action + " min-w-9 px-2"}
                    disabled={d.lags.length === 1 && d.lags.includes(k)}
                    aria-pressed={d.lags.includes(k)}
                    onClick={() =>
                      change({
                        lags: toggle(String(k), d.lags.map(String))
                          .map(Number)
                          .sort((a, b) => a - b)
                          .join(","),
                      })
                    }
                  >
                    {k}
                  </button>
                ))}
              </div>
            </fieldset>
            <p className="text-xs text-ink-3">
              Changing countries, price type or commodity clears market filters. Unsupported countries drop out on
              commodity change. Default country is Niger.
            </p>
          </div>
        </Panel>
        <div className="min-w-0 space-y-5">
          {!validCountries || index.release !== d.release ? (
            <Note tone="warn">Unsupported edition or country selection. Choose a template to reset.</Note>
          ) : files.some((f) => f.isError) ? (
            <Note tone="warn">Could not verify country data. Reload before using these prices.</Note>
          ) : files.some((f) => f.isPending) ? (
            <Loading label="Checking archived prices" />
          ) : (
            <Preview spec={spec} sources={sources} href={href} />
          )}
        </div>
      </div>
    </div>
  );
}

function Preview({ spec, sources, href }: { spec: Design; sources: Record<string, Source>; href: string }) {
  // Question edits affect validation and exports, but never transform the observations.
  const error = validate(spec);
  const key = error ? "" : JSON.stringify({ ...spec, question: "Dataset preview" });
  const panel = useMemo(() => {
    if (!key) return null;
    try {
      const design: Design = JSON.parse(key);
      const preview = inspect(design, sources);
      return preview.size > 50000 ? preview : build(design, sources);
    } catch (e) {
      return String(e);
    }
  }, [key, sources]);
  if (!panel || typeof panel === "string") return <Note tone="warn">{error || panel}</Note>;
  const { samples, eligible, size, calendar } = panel;
  const cells = samples.length * calendar.length;
  const available = eligible.reduce((n, s) => n + s.n, 0);
  const json = JSON.stringify(spec, null, 2);
  return (
    <>
      <Panel
        title={spec.population.countries.join(" · ") + "  /  " + spec.dataset.commodity}
        note={
          spec.dataset.start +
          " – " +
          spec.dataset.end +
          " · " +
          spec.population.price_types[0] +
          " · November 2026 archive"
        }
        actions={
          <SaveView
            href={href}
            question={spec.question}
            title={"Studio · " + spec.dataset.commodity + " · " + spec.population.countries.join(", ")}
          />
        }
      >
        {spec.dataset.series.length > 0 && (
          <p className="mb-3 text-sm text-ink-2">
            Using {spec.dataset.series.length} explicit series. Clear market filters to include peers.
          </p>
        )}
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Stat
            label="Eligible series"
            value={eligible.length + " / " + samples.length}
            hint={cells.toLocaleString() + " candidate rows"}
          />
          <Stat
            label="Prices retained"
            value={available.toLocaleString()}
            hint={(size - available).toLocaleString() + " unfilled months"}
          />
          <Stat label="Panel rows" value={size.toLocaleString()} hint={calendar.length + " months per series"} />
          <Stat label="Estimated CSV" value={"~" + (size * 0.0005).toFixed(2) + " MB"} hint="50,000 row limit" />
        </div>
        <details className="mb-3 text-sm">
          <summary className="cursor-pointer text-rain">Audit coverage and exclusions</summary>
          <p className="my-2 text-ink-2">
            First exclusion reason per series. Coverage counts usable prices over all requested months. Invalid prices
            and unresolved conflicts are omitted. No imputation.
          </p>
          <ul tabIndex={0} className="max-h-72 overflow-auto">
            {samples.map(({ entity: s, n, rejected }) => (
              <li className="border-t border-line py-1" key={s.id}>
                <Link prefetch={false} className="underline" href={"/monitor?series=" + s.id}>
                  {s.country} · {s.market}
                </Link>{" "}
                · {s.currency}/{s.unit} · {s.flag} · {n}/{calendar.length} · {rejected || "included"}
                {Object.entries(s.excluded)
                  .filter(([m]) => calendar.includes(m))
                  .map(([m, why]) => (
                    <p className="text-warn" key={m}>
                      {m} · {why}
                    </p>
                  ))}
              </li>
            ))}
          </ul>
        </details>
        {size > 0 ? (
          <div className="flex flex-wrap items-center gap-3 print:hidden">
            <button className={action} onClick={() => download("spec.json", json, "application/json")}>
              Download spec.json
            </button>
            {size <= 50000 && (
              <a href="#export" className="text-sm text-rain underline">
                Inspect & export panel ↓
              </a>
            )}
            <details className="w-full text-sm" open={size > 50000 || spec.study_type !== "descriptive"}>
              <summary className="cursor-pointer text-rain">Reproduce locally · Parquet, diagnostics and ZIP</summary>
              <p className="my-2">
                Place spec.json at the{" "}
                <a href="https://github.com/aneesh-6220/market-almanac" className="underline">
                  repository
                </a>{" "}
                root with uv installed. The spec contains your question. Workspace links omit it.
              </p>
              <pre tabIndex={0} className="code-block">{command}</pre>
              <details className="mt-2">
                <summary>Inspect specification</summary>
                <pre tabIndex={0} className="code-block">{json}</pre>
              </details>
            </details>
          </div>
        ) : (
          <Note tone="warn">No eligible series. Try a different window, market filter or price type.</Note>
        )}
        {size > 50000 && <Note>Over 50,000 rows. Select fewer markets to preview or run locally.</Note>}
      </Panel>
      {size > 0 && size <= 50000 && <Results panel={panel} spec={spec} sources={sources} />}
    </>
  );
}
