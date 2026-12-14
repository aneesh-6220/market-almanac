import type { Entity, Sample, Panel } from "./dataset";

export function csv(data: object[]) {
  const cell = (v: unknown) => {
    if (v == null) return "";
    const safe = typeof v === "string" && /^\s*[=+@-]/.test(v) ? "'" + v : String(v);
    return '"' + safe.replaceAll('"', '""') + '"';
  };
  return [Object.keys(data[0]), ...data.map((row) => Object.values(row))]
    .map((fields) => fields.map(cell).join(","))
    .join("\r\n");
}
export function quantile(v: number[], q = 0.5) {
  if (!v.length) return null;
  const s = [...v].sort((a, b) => a - b),
    k = (s.length - 1) * q,
    i = Math.floor(k);
  return s[i] + (s[Math.ceil(k)] - s[i]) * (k - i);
}
export function correlation(pairs: number[][]) {
  if (pairs.length < 12) return null;
  const mean = (i: number) => pairs.reduce((sum, p) => sum + p[i], 0) / pairs.length;
  const x = mean(0),
    y = mean(1);
  const cov = (i: number, j: number, a: number, b: number) =>
    pairs.reduce((sum, p) => sum + (p[i] - a) * (p[j] - b), 0);
  const denom = Math.sqrt(cov(0, 0, x, x) * cov(1, 1, y, y));
  return denom > 1e-12 ? cov(0, 1, x, y) / denom : null;
}

export function distance(a: Entity, b: Entity) {
  if (a.lat == null || a.lon == null || b.lat == null || b.lon == null) return null;
  const r = Math.PI / 180;
  const h =
    Math.sin(((a.lat - b.lat) * r) / 2) ** 2 +
    Math.cos(a.lat * r) * Math.cos(b.lat * r) * Math.sin(((a.lon - b.lon) * r) / 2) ** 2;
  return 12742.0176 * Math.asin(Math.sqrt(Math.min(1, h)));
}
export function groupKey({ entity: s }: Sample) {
  return [s.country, s.commodity, s.type, s.flag, s.currency + "/" + s.unit].join(" · ");
}
export function summarize(group: Sample[], panel: Panel) {
  if (new Set(group.map(groupKey)).size !== 1 || new Set(group.map((s) => s.entity.code)).size !== group.length)
    throw Error("Incompatible series or repeated market codes. Narrow the market selection.");
  const trend = panel.calendar.map((month, i) => {
    const values = (key: string) => group.map((s) => s.rows[i][key]).filter((x): x is number => typeof x === "number");
    const prices = values("price"),
      changes = values("dlog");
    return {
      month,
      reporters: prices.length,
      changes: changes.length,
      median: quantile(prices),
      growth: quantile(changes),
      volatility: quantile(values("sd12")),
      complete_windows: values("sd12").length,
      relative: quantile(values("relative")),
      dispersion: prices.length >= 3 ? Math.log(quantile(prices, 0.75)! / quantile(prices, 0.25)!) : null,
    };
  });
  const pairs =
    group.length > 100
      ? []
      : group
          .flatMap((a, i) =>
            group.slice(i + 1).map((b) => {
              const aligned: number[][] = [],
                gaps: number[] = [];
              let same = 0;
              for (let k = 0; k < a.rows.length; k++) {
                const x = a.rows[k],
                  y = b.rows[k];
                if (x.price && y.price) gaps.push(Math.abs(Math.log(x.price / y.price)));
                if (x.dlog !== null && y.dlog !== null) {
                  aligned.push([x.dlog, y.dlog]);
                  if (Math.abs(x.dlog) >= 0.1 && Math.abs(y.dlog) >= 0.1) same++;
                }
              }
              return {
                market_a: a.entity.market,
                market_b: b.entity.market,
                a: a.entity.id,
                b: b.entity.id,
                km: distance(a.entity, b.entity),
                levels: gaps.length,
                median_abs_log_gap: quantile(gaps),
                changes: aligned.length,
                correlation: correlation(aligned),
                both_large: same,
              };
            }),
          )
          .sort((a, b) => (a.km ?? Infinity) - (b.km ?? Infinity));
  return { trend, pairs };
}
