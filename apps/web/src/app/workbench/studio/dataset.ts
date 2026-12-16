import { z } from "zod";

export type Edition = {
  release: string;
  context: string;
  countries: Record<
    string,
    {
      name: string;
      region: string;
      snapshot: string;
      retrieved: string;
      sha256: string;
      bytes: number;
      commodities: string[];
    }
  >;
};
export type Values = Record<string, number>;
export type Series = {
  id: string;
  market: string;
  code: string;
  commodity: string;
  type: string;
  unit: string;
  currency: string;
  flag: string;
  lat: number | null;
  lon: number | null;
  refs: string[];
  prices: Values;
  excluded: Record<string, string>;
};
export type Source = {
  series: Series[];
  context: Record<string, { key: string; unit: string; breaks: string[]; values: Values }>;
};
export const indicators = ["world", "cpi", "food", "fx"] as const;
export const labels = { world: "World quotation", cpi: "Headline CPI", food: "Food CPI", fx: "FX · local per USD" };
export const months = (s: string) => Number(s.slice(0, 4)) * 12 + Number(s.slice(5)) - 1;
export const period = (m: number) => Math.floor(m / 12) + "-" + String((m % 12) + 1).padStart(2, "0");
const month = z.string().regex(/^20\d{2}-(0[1-9]|1[012])$/, "Use calendar months in YYYY-MM format.");
const text = z.string().max(160);
const indicator = z.enum(indicators);
export const design = z.object({
  spec_version: z.literal("ma-research-spec/1"),
  id: text,
  title: text,
  question: z.string().trim().min(10).max(1000),
  hypothesis: z.string(),
  estimand: z.string().min(10),
  study_type: z.enum(["descriptive", "associational", "predictive"]),
  population: z.object({
    countries: z.array(z.string().regex(/^[A-Z]{3}$/)).min(1),
    price_types: z.array(z.enum(["Retail", "Wholesale"])).length(1),
    min_coverage: z.number().positive().max(1),
    min_observations: z.number().int().min(24).max(240),
    require_coordinates: z.boolean(),
  }),
  dataset: z.object({
    version: z.literal(1),
    release: z.literal("ac992af3b73508e1"),
    commodity: z.enum(["Rice (imported)", "Maize"]),
    start: month,
    end: month,
    series: z.array(text),
    unit: text,
    currency: text,
    flag: z.enum(["", "actual", "aggregate", "actual,aggregate"]),
    balanced: z.boolean(),
    indicators: z.array(indicator),
    exposure: indicator,
    lags: z.array(z.number().int().min(0).max(12)).min(1),
    cutoff: z.union([month, z.literal("")]),
    delay: z.number().int().min(0).max(6),
  }),
});
export type Design = z.infer<typeof design>;
export const evidence = z.object({
  spec: design,
  models: z.array(
    z.object({
      group: z.string(),
      n: z.number(),
      coefficients: z.record(z.string(), z.number()),
      cumulative: z.number(),
      diagnostics: z.unknown(),
      sensitivity: z.unknown(),
    }),
  ),
  withheld: z.array(z.string()),
  summary: z.unknown(),
});

export function validate(spec: Design) {
  const result = design.safeParse(spec);
  if (!result.success) {
    const issue = result.error.issues[0];
    return issue.path.join(" · ") + " — " + issue.message;
  }
  const { dataset: d, population: p } = spec;
  if (/\b(causal effect|causes|caused by|impact of .* on)\b/i.test(spec.question))
    return "No causal design is supported. Ask about associations or observed patterns.";
  if (d.start < "2017-01" || d.end > "2026-11" || d.start > d.end)
    return "Select ordered months within January 2017 to November 2026.";
  if (months(d.end) - months(d.start) + 1 < p.min_observations)
    return "Extend the window or reduce required observations. At least 24 months are needed.";
  if ([p.countries, d.series, d.lags, d.indicators].some((x) => x.length !== new Set<number | string>(x).size))
    return "Duplicate selections would double-count observations.";
  if (!d.indicators.includes(d.exposure)) return "Include your exposure in the dataset.";
  if (spec.study_type === "predictive") {
    if (d.cutoff < "2026-12") return "Earlier cutoffs would use a later, revised archive.";
    if (d.delay < 2 || months(d.end) + d.delay > months(d.cutoff))
      return "Allow at least two full monthly steps between the last feature month and cutoff, including the assumed delay.";
  } else if (d.cutoff) return "Cutoffs apply only to predictive features.";
  return "";
}

export async function fetchSource(edition: Edition, iso: string, signal: AbortSignal): Promise<Source> {
  const pin = edition.countries[iso];
  if (!pin || !/^[A-Z]{3}$/.test(iso) || pin.bytes > 16_000_000) throw Error("Country unavailable or too large.");
  const response = await fetch("/studio/" + iso + ".json", { signal });
  if (!response.ok) throw Error("Could not load " + iso);
  const bytes = await response.arrayBuffer();
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  if (hash !== pin.sha256 || bytes.byteLength !== pin.bytes) throw Error("Wrong edition or damaged file for " + iso);
  return JSON.parse(new TextDecoder().decode(bytes));
}

const positive = (v: number) => (Number.isFinite(v) && v > 0 ? v : null);
const change = (a: number | null, b: number | null) => (a && b ? Math.log(a / b) : null);
export function sd(v: number[]) {
  const mean = v.reduce((s, t) => s + t, 0) / v.length;
  return v.length < 2 ? null : Math.sqrt(v.reduce((s, t) => s + (t - mean) ** 2, 0) / (v.length - 1));
}

export type Entity = Series & { country: string };
export type Row = {
  month: string;
  price: number | null;
  dlog: number | null;
  id: string;
  reason: string;
  [key: string]: string | number | null;
};
export type Sample = { entity: Entity; n: number; rejected: string; rows: Row[] };
export function contextKey(name: string, commodity: string) {
  return name === "world" ? (commodity === "Maize" ? "world_maize" : "world_rice") : name;
}
export function inspect(spec: Design, sources: Record<string, Source>) {
  const { dataset: d, population: p } = spec;
  const error = validate(spec);
  if (error) throw Error(error);
  const calendar = Array.from({ length: months(d.end) - months(d.start) + 1 }, (_, i) => period(months(d.start) + i));
  const all = p.countries.flatMap((country) =>
    sources[country].series
      .filter((s) => s.commodity === d.commodity && s.type === p.price_types[0])
      .map((s) => ({ ...s, country })),
  );
  const ids = new Set(all.map((x) => x.id));
  if (ids.size !== all.length || d.series.some((id) => !ids.has(id)))
    throw Error("A series is duplicated or absent from this selection. Clear market filters to continue.");
  const samples: Sample[] = all.map((entity) => {
    const { prices, excluded } = entity;
    const rejected =
      d.series.length && !d.series.includes(entity.id)
        ? "outside selection"
        : d.unit && d.unit !== entity.unit
          ? "unit"
          : d.currency && d.currency !== entity.currency
            ? "currency"
            : d.flag && d.flag !== entity.flag
              ? "source flag"
              : p.require_coordinates && (entity.lat === null || entity.lon === null)
                ? "coordinates"
                : "";
    const n = calendar.filter((m) => positive(prices[m]) && !excluded[m]).length;
    return {
      entity,
      n,
      rows: [],
      rejected:
        rejected ||
        (n < p.min_observations
          ? "short history"
          : n / calendar.length < p.min_coverage
            ? "low coverage"
            : d.balanced && n < calendar.length
              ? "unbalanced"
              : ""),
    };
  });
  const eligible = samples.filter((s) => !s.rejected);
  const size = eligible.length * calendar.length;
  const keys = eligible.map(({ entity: s }) => JSON.stringify([s.country, s.unit, s.currency, s.type, s.flag, s.code]));
  if (new Set(keys).size !== eligible.length) throw Error("More than one series for a market. Refine your selection.");
  return { samples, calendar, eligible, size };
}
export type Panel = ReturnType<typeof inspect>;

export function build(spec: Design, sources: Record<string, Source>) {
  const panel = inspect(spec, sources);
  if (panel.size > 50_000) throw Error("Over 50,000 rows. Narrow the selection or use the local command.");
  const { dataset: d } = spec;
  for (const sample of panel.eligible) {
    const { entity: s, rows } = sample;
    const context = sources[s.country].context;
    let base: number | null = null;
    panel.calendar.forEach((month, i) => {
      const price = s.excluded[month] ? null : positive(s.prices[month]);
      base ??= price;
      const last = rows[i - 1]?.price,
        year = rows[i - 12]?.price;
      const dlog = change(price, last);
      const history = [...rows.slice(-11).map((r) => r.dlog), dlog].filter((v) => v !== null);
      const row: Row = {
        month,
        id: s.id,
        country: s.country,
        market: s.market,
        code: s.code,
        commodity: s.commodity,
        type: s.type,
        unit: s.unit,
        currency: s.currency,
        flag: s.flag,
        lat: s.lat,
        lon: s.lon,
        price,
        reason: price ? "" : s.excluded[month] || "missing or invalid",
        log_price: price ? Math.log(price) : null,
        dlog,
        pct: price && last ? 100 * (price / last - 1) : null,
        yoy: price && year ? 100 * (price / year - 1) : null,
        index100: price && base ? (100 * price) / base : null,
        ma3: price && last && rows[i - 2]?.price ? (price + last + rows[i - 2].price!) / 3 : null,
        sd12: history.length === 12 ? sd(history) : null,
      };
      for (const key of d.indicators) {
        const c = context[contextKey(key, d.commodity)];
        if (key === "fx" && c && c.unit !== "domestic currency per USD")
          throw Error("Unsupported exchange-rate convention.");
        row[key] = positive(c?.values[month]);
        row["dlog_" + key] = c?.breaks.includes(month) ? null : change(row[key], rows[i - 1]?.[key] as number | null);
      }
      if (d.indicators.includes("cpi"))
        row.relative = dlog !== null && typeof row.dlog_cpi === "number" ? dlog - row.dlog_cpi : null;
      for (const lag of d.lags) row["lag_" + lag] = (lag === 0 ? row : rows[i - lag])?.["dlog_" + d.exposure] ?? null;
      rows.push(row);
    });
  }
  return panel;
}
