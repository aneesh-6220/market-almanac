"use client";

import { StudioLink } from "@/components/studio-link";


import { Dispersion } from "./dispersion";
import { ArrowUpRight, Search } from "lucide-react";
import Link from "next/link";
import { updateQuery, useImmediateParams } from "@/lib/url-state";
import { useMemo } from "react";
import index from "../../../public/monitor/index.json";
import { CopyButton, signedPct } from "@/components/market-bits";
import { SaveView } from "@/components/save-view";
import { Empty, Loading, inputClass } from "@/components/ui";
import { month } from "@/lib/format";
import { age, filtered, investigation, sameDirection, useMonitor, type Row, type Monitor } from "@/lib/monitor";

const link = "text-rain underline underline-offset-4";
const button =
  "inline-flex min-h-10 items-center gap-2 rounded border border-line bg-surface px-3 text-sm font-medium hover:bg-surface-2";
const size = 20;
const studies = [
  ["Research Studio · price transmission and dispersion", "/workbench/studio"],
  ["Retail benchmark · imported rice, maize and CPI", "/benchmark"],
  ["Niger rice · prospective forecasts", "/benchmark#prospective"],
  ["Sahel production weather · millet and sorghum", "/lab"],
  ["Forecastability atlas", "/forecastability"],
  ["Study library", "/studies"],
];
function url(values: Record<string, string>) {
  const query = new URLSearchParams(Object.entries(values).filter(([, v]) => v)).toString();
  return "/monitor" + (query ? "?" + query : "");
}
function options(items: string[]) {
  return Object.fromEntries([...new Set(items)].sort().map((x) => [x, x]));
}
function Select({
  name,
  label,
  items,
  values,
  first = "All",
  sorted = false,
}: {
  name: string;
  label: string;
  items: Record<string, string>;
  values: Record<string, string>;
  first?: string;
  sorted?: boolean;
}) {
  const entries = Object.entries(items);
  if (sorted) entries.sort((a, b) => a[1].localeCompare(b[1]));
  return (
    <label className="block min-w-0 text-sm font-medium">
      {label}
      <select
        aria-label={label}
        className={inputClass + " mt-1 min-h-11 w-full font-normal"}
        value={values[name] || ""}
        onChange={(e) => {
          const next = { ...values, page: "", series: "", [name]: e.target.value };
          if (name === "country" || name === "region")
            Object.assign(next, { market: "", ...(name === "region" ? { country: "" } : { region: "" }) });
          updateQuery(url(next));
        }}
      >
        <option value="">{first}</option>
        {values[name] && !Object.hasOwn(items, values[name]) && (
          <option value={values[name]}>{values[name]} · unavailable</option>
        )}
        {entries.map(([k, v]) => (
          <option key={k} value={k}>
            {v}
          </option>
        ))}
      </select>
    </label>
  );
}

function Controls({ data, values }: { data: Monitor; values: Record<string, string> }) {
  const { country, q, commodity, market, sort } = values;
  const countries = Object.fromEntries(Object.entries(data.countries).map(([k, v]) => [k, v.name]));
  const facets = useMemo(() => {
    const scope = country ? data.rows.filter((r) => r.country === country) : data.rows;
    return {
      foods: country ? Object.fromEntries(scope.map((r) => [r.commodity, r.food])) : data.foods,
      places: country ? Object.fromEntries(scope.map((r) => [r.market, r.place + " · " + r.market])) : {},
      units: options(scope.map((r) => r.unit)),
      types: options(scope.map((r) => r.type)),
      months: Object.fromEntries(scope.map((r) => [r.period, r.period])),
    };
  }, [country, data]);
  const extra = ["market", "type", "unit", "region", "period", "direction", "min", "fresh", "history", "revision"].some(
    (k) => values[k],
  );
  return (
    <section aria-label="Monitor filters" className="border-y border-line py-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-[1.5fr_1fr_1fr_1fr_1fr]">
        <form
          role="search"
          className="col-span-2 min-w-0 lg:col-span-1"
          onSubmit={(e) => {
            e.preventDefault();
            const term = String(new FormData(e.currentTarget).get("q") || "").trim();
            updateQuery(url({ ...values, q: term, page: "", series: "" }), true);
          }}
        >
          <label htmlFor="monitor-search" className="block text-sm font-medium">
            Search markets, foods &amp; studies
          </label>
          <div className="mt-1 flex">
            <input
              id="monitor-search"
              key={q}
              name="q"
              maxLength={80}
              defaultValue={q}
              placeholder="Country, market, title…"
              className={inputClass + " min-h-11 min-w-0 flex-1 rounded-r-none"}
            />
            <button className="w-11 rounded-r bg-ink text-bg" aria-label="Search">
              <Search className="mx-auto" size={18} />
            </button>
          </div>
        </form>
        <Select name="country" label="Country" items={countries} values={values} sorted />
        <Select name="commodity" label="Exact commodity" items={facets.foods} values={values} sorted />
        <Select
          name="signal"
          label="Movement"
          items={{
            unusual: "Unusual peak",
            persistent: "3 straight changes",
            broad: "Broad direction",
            withheld: "Large, unassessed",
          }}
          values={values}
        />
        <Select
          name="sort"
          label="Order by"
          first="Latest month"
          items={{ mom: "Largest 1-month", yoy: "Largest 12-month" }}
          values={values}
        />
      </div>
      <details open={extra || undefined} className="mt-2">
        <summary className="cursor-pointer py-2 text-sm font-medium text-rain">More filters {extra ? "· active" : ""}</summary>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
          <Select
            name="region"
            label="Region"
            items={options(Object.values(data.countries).map((c) => c.region))}
            values={values}
            sorted
          />
          <Select
            name="market"
            label="Market"
            items={facets.places}
            values={values}
            first={country ? "All" : "Choose country first"}
            sorted
          />
          <Select name="period" label="Latest observation" items={facets.months} values={values} />
          <Select
            name="direction"
            label={sort === "yoy" ? "12-month direction" : "1-month direction"}
            items={{ up: "Rises", down: "Falls" }}
            values={values}
          />
          <Select
            name="min"
            label={sort === "yoy" ? "Minimum · 12 months" : "Minimum · 1 month"}
            items={{ 5: "5%", 10: "10%", 25: "25%", 50: "50%" }}
            values={values}
          />
          <Select name="type" label="Price type" items={facets.types} values={values} />
          <Select name="unit" label="Unit" items={facets.units} values={values} sorted />
          <Select name="fresh" label="Age in months" items={{ recent: "0 to 2", stale: "3 or more" }} values={values} />
          <Select
            name="history"
            label="History"
            items={{ "12": "12+ observations", short: "Under 12", eligible: "Catalog eligible" }}
            values={values}
          />
          <Select
            name="revision"
            label="Since prior release"
            first={data.previous ? "All" : "Baseline only"}
            items={data.previous ? { new: "Months added", revised: "Other revisions" } : {}}
            values={values}
          />
        </div>
      </details>
      {!(country || commodity || market || q) && (
        <div className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
          <span className="text-ink-2">Start with</span>
          <Link className={link} href="/monitor?country=NER">
            Niger
          </Link>
          {["64", "51", "84", "73", "65"]
            .filter((k) => data.foods[k])
            .map((k) => (
              <Link key={k} className={link} href={url({ commodity: k })}>
                {data.foods[k]}
              </Link>
            ))}
        </div>
      )}
    </section>
  );
}

function Context({ data, country, commodity }: { data: Monitor; country: string; commodity: string }) {
  const mapping = Object.hasOwn(data.mappings, commodity) ? data.mappings[commodity] : undefined;
  const indicators = [
    ...(country
      ? [
          ["imf.cpi_headline." + country, "Headline CPI"],
          ["imf.cpi_food." + country, "Food CPI"],
          ["imf.fx_period_avg." + country, "Official FX · average"],
        ]
      : []),
    ...(mapping?.benchmarks || []).map((k) => ["wb.pink." + k, ""]),
  ];
  return (
    <div className="border-b border-line py-4 text-sm">
      <h3 className="font-medium">Economic context · annual changes at each indicator’s latest month</h3>
      <div className="my-2 flex flex-wrap gap-x-8 gap-y-3">
        {indicators.map(([key, name]) => {
          const item = data.indicators[key];
          return (
            <div key={key}>
              <div className="text-ink-2">{name || item?.label || key}</div>
              {item ? (
                <>
                  <strong>{signedPct(item.yoy)}</strong> ·{" "}
                  <span className={age(item.period) >= 3 ? "text-warn" : ""}>
                    {month(item.period)}
                    {age(item.period) >= 3 ? " · stale" : ""}
                  </span>
                  <br />
                  {Number(item.value.toPrecision(6))} {item.unit}
                </>
              ) : (
                "Unavailable"
              )}
            </div>
          );
        })}
      </div>
      {commodity && !mapping && <p>No international benchmark mapped to this exact product.</p>}
      {mapping && (
        <p>
          World Bank Pink Sheet · {mapping.confidence} match. {mapping.limitations[0]}
        </p>
      )}
      <p className="mt-1 text-ink-2">
        IMF CPI and exchange rates, where available. Official rates may differ from local rates. Months and price definitions
        vary. Open an investigation for aligned periods, currency breaks and publication lags.
      </p>
    </div>
  );
}

function Summary({ rows, data, values }: { rows: Row[]; data: Monitor; values: Record<string, string> }) {
  const { country, commodity, market, q } = values;
  const latest = rows.reduce((m, r) => (m > r.period ? m : r.period), "");
  const current = rows.filter((r) => r.period === latest);
  const reporting = new Set(current.map((r) => r.country));
  const usable = current.filter((r) => r.mom !== null);
  const up = usable.filter((r) => r.mom! > 0).length;
  const down = usable.filter((r) => r.mom! < 0).length;
  const groups = [
    [down, "fell", "bg-rain"],
    [usable.length - down - up, "flat", "bg-neutral"],
    [up, "rose", "bg-grain"],
  ] as const;
  const matched = studies.filter(([name]) => q && name.toLowerCase().includes(q.toLowerCase()));
  const scope = rows[0];
  const focus = [country && scope && data.countries[country]?.name, commodity && scope?.food, market && scope?.place]
    .filter(Boolean)
    .join(" · ");
  const title = [
    focus || "Food markets",
    q,
    values.series && scope?.food,
    values.series && scope?.place,
    values.signal,
    values.period,
  ]
    .filter(Boolean)
    .join(" · ");
  return (
    <>
      {q && (
        <div className="mt-4 flex flex-wrap gap-4 text-sm">
          {(["Countries", "Foods", "Markets"] as const).map((label, i) => {
            const matches = new Map<string, string>();
            for (const r of rows) {
              const name = [data.countries[r.country].name, r.food, r.place][i];
              if (!name.toLowerCase().includes(q.toLowerCase())) continue;
              const href =
                i === 0
                  ? url({ country: r.country })
                  : i === 1
                    ? url({ commodity: r.commodity })
                    : url({ country: r.country, market: r.market });
              matches.set(href, i === 2 ? name + " · " + r.country : name);
              if (matches.size === 4) break;
            }
            return (
              matches.size > 0 && (
                <div key={label} className="flex flex-wrap gap-3">
                  <strong>{label}</strong>
                  {Array.from(matches, ([href, text]) => (
                    <Link key={href} href={href} className={link}>
                      {text}
                    </Link>
                  ))}
                </div>
              )
            );
          })}
        </div>
      )}
      {q && (
        <div className="my-3 flex flex-wrap gap-4 text-sm">
          <strong>Research</strong>
          {matched.map(([name, href]) => (
            <Link key={href} href={href} className={link}>
              {name}
            </Link>
          ))}
          <Link href={"/investigate?q=" + encodeURIComponent(q.slice(0, 60))} className={link}>
            Search historical investigations for “{q.slice(0, 80)}”
          </Link>
        </div>
      )}
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-serif text-3xl">
          {focus || "Market activity"} <span className="font-sans text-sm text-ink-2">{rows.length.toLocaleString()} series</span>
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <Link href="/monitor" className={link + " text-sm"}>
            Reset
          </Link>
          <CopyButton label="Copy link" text={() => window.location.href} />
          <SaveView href={url(values)} title={title.slice(0, 300)} release={data.release} />
        </div>
      </div>
      {!scope ? (
        <Empty>
          No matching latest observations. Clear a filter or{" "}
          <Link href="/investigate" className={link}>
            search historical episodes
          </Link>
          .
        </Empty>
      ) : (
        <>
          <div className="mt-3 grid items-center gap-4 border-l-4 border-rain bg-surface p-4 text-sm md:grid-cols-2">
            <div>
              <strong className={age(latest) >= 3 ? "text-warn" : ""}>
                {month(latest)}
                {age(latest) >= 3 ? " · stale" : ""}
              </strong>{" "}
              · newest month in this selection
              <p>
                {current.length.toLocaleString()} series · {reporting.size} {reporting.size === 1 ? "country" : "countries"} ·{" "}
                {(current.length - usable.length).toLocaleString()} without a previous month
              </p>
              <p className="mt-1 text-ink-2">
                {Array.from(reporting)
                  .slice(0, 7)
                  .map((k) => data.countries[k].name)
                  .join(" · ")}
                {reporting.size > 7 ? " …" : ""}
              </p>
            </div>
            <div>
              <p>1-month direction · {usable.length.toLocaleString()} paired series</p>
              {usable.length > 0 && (
                <>
                  <div aria-hidden className="my-2 flex h-2 gap-px">
                    {groups.map(([n, name, color]) => (
                      <span key={name} style={{ flex: n }} className={color} />
                    ))}
                  </div>
                  <div className="flex justify-between">
                    {groups.map(([n, name]) => (
                      <span key={name}>
                        {n.toLocaleString()} {name}
                      </span>
                    ))}
                  </div>
                </>
              )}
              <p className="mt-1 text-xs text-ink-2">
                Each selected series counts once. Markets can appear more than once. No national weighting.
              </p>
            </div>
          </div>
          {(country || commodity) && <Dispersion current={current} data={data} />}
          {(country || commodity) && <Context data={data} country={country} commodity={commodity} />}
          <nav aria-label="Related evidence" className="flex flex-wrap gap-x-5 gap-y-2 py-3 text-sm">
            {country && (
              <Link
                className={link}
                href={"/explorer?" + new URLSearchParams({ country, commodity: commodity || "", market: market || "" })}
              >
                Explore histories
              </Link>
            )}
            <Link
              className={link}
              href={"/investigate?" + new URLSearchParams({ country: country || "", commodity: commodity || "", dir: "any" })}
            >
              Historical episodes
            </Link>
            {country && commodity && <StudioLink country={country} food={data.foods[commodity]} />}
            <Link className={link} href="/benchmark">
              Retail benchmark · 13 countries
            </Link>
            <Link className={link} href="/benchmark#prospective">
              Niger rice forecasts
            </Link>
            <Link className={link} href="/atlas">
              Coverage atlas
            </Link>
          </nav>
        </>
      )}
    </>
  );
}

function Entry({ r, data }: { r: Row; data: Monitor }) {
  const country = data.countries[r.country];
  const stale = age(r.period) >= 3;
  const changes = data.revisions[r.series];
  return (
    <li className="grid min-w-0 grid-cols-2 items-center gap-3 border-b border-line py-4 text-sm lg:grid-cols-[1.6fr_1fr_0.75fr_0.75fr_1fr_1.1fr]">
      <div className="min-w-0">
        <Link
          prefetch={false}
          className="block text-base font-medium text-rain hover:underline"
          href={url({ commodity: r.commodity })}
        >
          {r.food}
        </Link>
        <Link prefetch={false} className="underline underline-offset-4" href={url({ country: r.country, market: r.market })}>
          {r.place}
        </Link>
        {" · "}
        <Link prefetch={false} className="underline underline-offset-4" href={url({ country: r.country })}>
          {country.name}
        </Link>
        <p className="mt-1 text-xs text-ink-2">
          {r.type} · {r.flag} · {r.n} months
        </p>
      </div>
      <div>
        <span className={stale ? "font-medium text-warn" : "text-ink-2"}>
          {month(r.period)}
          {stale ? " · stale" : ""}
        </span>
        <p>
          {r.price.toLocaleString("en", { maximumSignificantDigits: 9 })} {r.currency}/{r.unit}
        </p>
      </div>
      {[r.mom, r.yoy].map((v, i) => (
        <div key={i} className="font-medium tabular-nums">
          <span className="mr-2 text-xs text-ink-2 lg:sr-only">{i ? "12 months" : "1 month"}</span>
          <span className={v && v < 0 ? "text-rain" : v && v > 0 ? "text-heat" : ""}>{signedPct(v)}</span>
        </div>
      ))}
      <div>
        <p>
          {r.mom && r.peers === 1
            ? "No paired peers"
            : r.mom
              ? sameDirection(r) - 1 + " / " + (r.peers - 1) + (r.mom > 0 ? " also rose" : " also fell")
              : "—"}
        </p>
        <p className="text-xs text-ink-2">
          {r.run !== 0 && <span className="block">3 straight {r.run > 0 ? "rises" : "falls"}</span>}
          {r.concern || r.conflicts
            ? "Check quality"
            : r.unusual
              ? "Unusual peak"
              : r.kind === "withheld"
                ? "Unassessed"
                : r.kind === "large_typical"
                  ? "Large, typical"
                  : ""}
        </p>
      </div>
      <div>
        <Link
          href={investigation(data, r)}
          prefetch={false}
          className="inline-flex min-h-10 items-center gap-1 font-medium text-rain hover:underline"
          aria-label={"Investigate " + r.food + " in " + r.place + ", " + r.period}
        >
          Investigate <ArrowUpRight size={16} aria-hidden />
        </Link>
        <div className="flex min-w-0 flex-wrap gap-3">
          <Link href={"/market?series=" + r.series} prefetch={false} className={link}>
            History
          </Link>
          <details>
            <summary className="cursor-pointer text-ink-2">Source</summary>
            <p className="my-2 text-xs [overflow-wrap:anywhere]">
              WFP · {r.series} · {country.snapshot}
              <br />
              Retrieved {country.retrieved}. Provider publication {r.published || "unknown"}.{" "}
              {r.eligible ? "Catalog eligible" : "Catalog ineligible"}.
            </p>
            <StudioLink country={r.country} food={r.food} id={r.series} type={r.type} />
            <SaveView
              title={r.food + " · " + r.place + " · " + r.country + " · " + r.type + " " + r.unit}
              href={url({ series: r.series })}
              release={data.release}
            />
          </details>
        </div>
      </div>
      {changes && (
        <p className="col-span-full text-xs">
          {Object.entries(changes)
            .map(([kind, dates]) => kind + " · " + dates.join(", "))
            .join(" / ")}
        </p>
      )}
    </li>
  );
}

function Results({ data }: { data: Monitor }) {
  const params = useImmediateParams();
  const values = Object.fromEntries(params);
  const rows = useMemo(() => filtered(data, new URLSearchParams(params)), [data, params]);
  const pages = Math.ceil(rows.length / size);
  const page = Math.max(1, Math.min(pages, Math.floor(Number(values.page)) || 1));
  return (
    <>
      <Controls data={data} values={values} />
      <Summary data={data} values={values} rows={rows} />
      <details className="mb-3 text-sm text-ink-2">
        <summary className="cursor-pointer py-2">
          Dates, definitions &amp; limitations · {data.previous ? "changes from " + data.previous : "baseline only"}
        </summary>
        <div className="max-w-4xl space-y-2">
          <p>
            Today {new Date().toISOString().slice(0, 10)} UTC. Price archive {index.prices} created {index.created.slice(0, 10)},
            publication time unavailable. Context {index.context}. Source dates under each row. Latest valid month per food
            series. Stale from three calendar months old.{" "}
            {data.previous
              ? "Changes compare releases. Backfills add older months. Corrections and withdrawals are data revisions."
              : "No previous release comparison. A recent observation need not be newly published."}{" "}
            {data.definitions.join(" · ")}
          </p>
          <p>
            Nominal changes compare exact months. A dash means unavailable or no direction. Latest order prioritizes 12+
            observations then absolute monthly change within a month. Largest sorts span all dates. Direction and minimum follow 1
            month unless ordered by 12 months. Three straight means three consecutive monthly rises or falls.
          </p>
          <p>
            Other markets share the country, commodity code, source flag, price type, currency, unit and latest month, with both
            months observed. Broad means at least two thirds of five or more paired markets including the focal market moved the
            same way, before display filters.
          </p>
          <p>
            Unusual means the latest month is a peak in the {index.checks.method} historical annual-change screen without a
            catalog concern. Unassessed means a large change lacked sufficient evidence. No flag does not establish normality.
            These screens cannot establish causes or hardship.{" "}
            <Link href="/methodology" className={link}>
              Methods
            </Link>{" "}
            ·{" "}
            <Link href="/data" className={link}>
              Sources
            </Link>
          </p>
        </div>
      </details>
      {!!rows.length && (
        <section aria-label="Latest prices" id="prices">
          <div className="hidden grid-cols-[1.6fr_1fr_0.75fr_0.75fr_1fr_1.1fr] gap-3 border-y border-line bg-surface-2 py-2 text-xs font-semibold tracking-wide text-ink-2 uppercase lg:grid">
            {["Food / market", "Month / price", "1 month", "12 months", "Other markets", "Evidence"].map((x) => (
              <span key={x}>{x}</span>
            ))}
          </div>
          <ul>
            {rows.slice((page - 1) * size, page * size).map((r) => (
              <Entry key={r.series} r={r} data={data} />
            ))}
          </ul>
          <div className="mt-4 flex items-center justify-between text-sm">
            {[page - 1, page + 1].map((n, i) => (
              <button
                className={button + " disabled:opacity-50"}
                key={i}
                disabled={!n || n > pages}
                onClick={() => {
                  updateQuery(url({ ...values, page: String(n) }));
                  document.getElementById("prices")?.scrollIntoView();
                }}
              >
                {i ? "Next" : "Previous"}
              </button>
            ))}
            <span aria-live="polite">
              Page {page} of {pages}
            </span>
          </div>
        </section>
      )}
    </>
  );
}

export function MonitorClient() {
  const query = useMonitor();
  if (query.isError)
    return (
      <div role="alert">
        Could not verify this monitor edition.{" "}
        <button className={link} onClick={() => query.refetch()}>
          Retry
        </button>{" "}
        or{" "}
        <Link href="/explorer" className={link}>
          open Explorer
        </Link>
        .
      </div>
    );
  return query.data ? <Results data={query.data} /> : <Loading label="Checking the market archive" />;
}
