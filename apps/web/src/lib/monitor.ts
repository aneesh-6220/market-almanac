"use client";

import { useQuery } from "@tanstack/react-query";
import index from "../../public/monitor/index.json";

type Indicator = { label: string; value: number; unit: string; period: string; yoy: number | null };
export type Row = {
  series: string;
  country: string;
  commodity: string;
  food: string;
  market: string;
  place: string;
  unit: string;
  currency: string;
  type: string;
  period: string;
  price: number;
  mom: number | null;
  yoy: number | null;
  eligible: boolean;
  n: number;
  run: number;
  flag: string;
  peers: number;
  up: number;
  down: number;
  kind: string | null;
  extent: string | null;
  concern: boolean | null;
  published: string | null;
  conflicts: number;
  unusual: boolean;
};
export type Monitor = {
  release: string;
  previous: string | null;
  rows: Row[];
  definitions: string[];
  countries: Record<string, { name: string; region: string; snapshot: string; retrieved: string }>;
  foods: Record<string, string>;
  mappings: Record<string, { benchmarks: string[]; confidence: string; limitations: string[] }>;
  indicators: Record<string, Indicator>;
  revisions: Record<string, Record<string, string[]>>;
};
type Packed = [
  string,
  string,
  string,
  string,
  string,
  string,
  string,
  string,
  string,
  number,
  number | null,
  number | null,
  boolean,
  number,
  number,
  string,
  number,
  number,
  number,
  string | null,
  string | null,
  boolean | null,
  string | null,
  number,
];

export async function loadMonitor(): Promise<Monitor> {
  const response = await fetch("/monitor/" + index.sha + ".bin");
  if (!response.ok) throw new Error("Missing monitor");
  const bytes = await response.arrayBuffer();
  const hash = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
  if (hash !== index.sha) throw new Error("Monitor checksum mismatch");
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  const data: Omit<Monitor, "rows"> & { schema: number; rows: Packed[] } = await new Response(stream).json();
  if (data.schema !== 1 || data.release !== index.release || data.rows.length !== index.series) throw new Error("Wrong edition");
  const rows = data.rows.map(
    ([
      series,
      country,
      commodity,
      market,
      place,
      unit,
      currency,
      type,
      period,
      price,
      mom,
      yoy,
      eligible,
      n,
      run,
      flag,
      peers,
      up,
      down,
      kind,
      extent,
      concern,
      published,
      conflicts,
    ]) => ({
      series,
      country,
      commodity,
      market,
      place,
      unit,
      currency,
      type,
      period,
      price,
      mom,
      yoy,
      eligible,
      n,
      run,
      flag,
      peers,
      up,
      down,
      kind,
      extent,
      concern,
      published,
      conflicts,
      food: data.foods[commodity],
      unusual: kind === "unusual" && !concern,
    }),
  );
  return { ...data, rows };
}
export function useMonitor() {
  return useQuery({
    queryKey: ["monitor", index.sha],
    queryFn: loadMonitor,
    staleTime: Infinity,
    retry: 1,
    structuralSharing: false,
  });
}

export function age(period: string, now = new Date()) {
  return (now.getUTCFullYear() - Number(period.slice(0, 4))) * 12 + now.getUTCMonth() + 1 - Number(period.slice(5, 7));
}
export function sameDirection(r: Row) {
  return r.mom === null || r.mom === 0 ? 0 : r.mom > 0 ? r.up : r.down;
}
export function filtered(data: Monitor, p: URLSearchParams) {
  const { country, commodity, market, unit, type, region, series, period, signal, direction, fresh, history, sort, revision } =
    Object.fromEntries(p);
  const year = sort === "yoy";
  const min = Number(p.get("min")) / 100;
  const terms = (p.get("q") || "").trim().toLowerCase().slice(0, 80).split(/\s+/).filter(Boolean);
  const now = new Date();
  const rows = data.rows.filter((r) => {
    if (
      (series && r.series !== series) ||
      (country && r.country !== country) ||
      (commodity && r.commodity !== commodity) ||
      (market && r.market !== market) ||
      (unit && r.unit !== unit) ||
      (type && r.type !== type) ||
      (period && r.period !== period) ||
      (region && data.countries[r.country].region !== region)
    )
      return false;
    const change = year ? r.yoy : r.mom;
    if (
      (min > 0 && (change === null || Math.abs(change) < min)) ||
      (direction === "up" && !(change !== null && change > 0)) ||
      (direction === "down" && !(change !== null && change < 0))
    )
      return false;
    if (
      (history === "eligible" && !r.eligible) ||
      (history === "12" && r.n < 12) ||
      (history === "short" && r.n >= 12) ||
      (fresh === "recent" && age(r.period, now) >= 3) ||
      (fresh === "stale" && age(r.period, now) < 3)
    )
      return false;
    if (
      (signal === "unusual" && !r.unusual) ||
      (signal === "persistent" && !r.run) ||
      (signal === "broad" && (r.peers < 5 || sameDirection(r) * 3 < r.peers * 2)) ||
      (signal === "withheld" && r.kind !== "withheld")
    )
      return false;
    const edits = data.revisions[r.series];
    if (revision === "new" && !edits?.new?.length) return false;
    if (revision === "revised" && (!edits || !Object.keys(edits).some((k) => k !== "new"))) return false;
    if (!terms.length) return true;
    const label = [r.place, r.food, r.country, data.countries[r.country].name].join(" ").toLowerCase();
    return terms.every((t) => label.includes(t));
  });
  if (year || sort === "mom") {
    const magnitude = (r: Row) => Math.abs((year ? r.yoy : r.mom) ?? 0);
    rows.sort((a, b) => magnitude(b) - magnitude(a));
  }
  return rows;
}

export function investigation(data: Monitor, r: Row) {
  return (
    "/investigate?" +
    new URLSearchParams({
      series: r.series,
      event: r.period,
      snapshot: data.countries[r.country].snapshot,
      context: index.context,
    })
  );
}

// Country and food overviews use the newest month in the filtered selection.
// Do not pool nominal prices across currencies, units, price types or WFP flags.
export function comparableGroups(rows: Row[]) {
  const groups = new Map<string, Row[]>();
  for (const r of rows) {
    const key = JSON.stringify([r.period, r.country, r.commodity, r.unit, r.currency, r.type, r.flag]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(r);
  }
  return Array.from(groups.values())
    .filter((group) => group.length >= 3 && new Set(group.map((r) => r.market)).size === group.length)
    .sort((a, b) => b.length - a.length)
    .slice(0, 6)
    .map((group) => {
      const sorted = group.slice().sort((a, b) => a.price - b.price);
      const middle = Math.floor(sorted.length / 2);
      const median = (sorted[middle].price + sorted[Math.floor((sorted.length - 1) / 2)].price) / 2;
      return {
        low: sorted[0],
        high: sorted[sorted.length - 1],
        median,
        count: group.length,
        paired: group.filter((r) => r.mom !== null).length,
      };
    });
}
