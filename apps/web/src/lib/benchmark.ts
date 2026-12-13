export const requiredMethods = ["no_change", "history", "economic"];

export const labels: Record<string, string> = {
  no_change: "No change",
  history: "Price history",
  economic: "History + headline CPI",
  seasonal: "Seasonal naïve",
  smoothing: "Exponential smoothing",
  drift: "Historical drift",
  median: "Rolling median",
  world: "History + world price",
  peers: "History + other markets",
  combined: "History + all three signals",
  placebo: "History + delayed CPI",
};

export type Group = {
  country: string;
  commodity: string;
  series: number;
  n: number;
  scored_months: string[];
  history: number | null;
  economic: number | null;
  no_change: number | null;
};

export type Study = {
  version: string;
  countries: string[];
  commodities: string[];
  start: string;
  end: string;
  methods: string[];
};

export type Population = {
  version: string;
  start: string;
  end: string;
  methods: { name: string }[];
  groups: Group[];
  inventory: { country: string; eligible: number; series: number; observations: number }[];
};

export const sorted = (values: string[]) => Array.from(new Set(values)).sort();

export function fullStudy(data: Population): Study {
  return {
    version: data.version,
    countries: sorted(data.groups.map((g) => g.country)),
    commodities: sorted(data.groups.map((g) => g.commodity)),
    start: data.start,
    end: data.end,
    methods: data.methods.map((m) => m.name),
  };
}

export function matches(g: Group, spec: Study) {
  return spec.countries.includes(g.country) && spec.commodities.includes(g.commodity);
}

/** Guard the exported JSON. The offline engine owns final checks against the pinned data. */
export function studyError(spec: Study, data: Population) {
  const allowed = fullStudy(data);
  if (spec.version !== allowed.version) return "Use the current benchmark version.";
  for (const k of ["countries", "commodities", "methods"] as const) {
    const values = spec[k];
    if (!values.length) return "Choose at least one country, commodity and method.";
    if (new Set(values).size !== values.length || values.some((v) => !allowed[k].includes(v)))
      return "Use distinct choices from the published benchmark.";
  }
  if (!requiredMethods.every((k) => spec.methods.includes(k))) return "Keep all three core comparisons.";
  if (![spec.start, spec.end].every((v) => /^\d{4}-(0[1-9]|1[0-2])$/.test(v) && v >= data.start && v <= data.end))
    return `Choose target months from ${data.start} through ${data.end}.`;
  if (spec.end < spec.start) return "The end month must be on or after the start month.";
  const groups = data.groups.filter((g) => matches(g, spec));
  if (spec.countries.some((c) => !groups.some((g) => g.country === c)) ||
      spec.commodities.some((c) => !groups.some((g) => g.commodity === c)))
    return "Each country and commodity needs a matching series. Adjust your selection.";
  if (!groups.some((g) => g.scored_months.some((m) => m >= spec.start && m <= spec.end)))
    return "No matched observations in this window. Add a country or change the dates.";
  return null;
}

export const count = (n: number) => n.toLocaleString("en-US");
export const dec = (n: number | null) => n !== null && Number.isFinite(n) ? n.toFixed(5) : "—";
export const signed = (n: number | null) => (n !== null && n > 0 ? "+" : "") + dec(n);
export const rate = (n: number | null, total: number) => n !== null && total ? `${(100 * n / total).toFixed(2)}%` : "—";
