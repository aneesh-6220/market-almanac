import { describe, expect, it } from "vitest";
import { comparableGroups, age, filtered, investigation, type Monitor, type Row } from "./monitor";

const row = {
  country: "NER",
  commodity: "64",
  food: "Rice (imported)",
  market: "57",
  place: "Maradi",
  unit: "KG",
  series: "s1",
  period: "2026-10",
  mom: -0.15,
  yoy: 0.35,
  peers: 6,
  down: 4,
  up: 2,
  run: -1,
  eligible: true,
  n: 50,
} as Row;
const monitor = {
  countries: { NER: { name: "Niger", snapshot: "id" } },
  rows: [row, { ...row, commodity: "other", series: "s2", mom: null, run: 0, food: "Rice" }],
  revisions: { s1: { corrected: ["2026-08"] }, s2: { new: ["2026-10"] } },
} as unknown as Monitor;
const select = (q: string) => filtered(monitor, new URLSearchParams(q)).map((r) => r.series);
describe("food monitor", () => {
  it("keeps exact identities, change horizons and absent months distinct", () => {
    expect(select("country=NER&commodity=64&market=57&direction=down&min=15")).toEqual(["s1"]);
    expect(select("commodity=64&direction=up")).toEqual([]);
    expect(select("sort=yoy&direction=up&min=30")).toEqual(["s1", "s2"]);
    expect(select("q=niger+imported&signal=persistent")).toEqual(["s1"]);
    expect(select("signal=broad")).toEqual(["s1"]);
    expect(select("unit=L")).toEqual([]);
    expect(select("series=s2")).toEqual(["s2"]);
  });
  it("separates late edits from new months and pins the observation", () => {
    expect(select("revision=revised")).toEqual(["s1"]);
    expect(select("revision=new")).toEqual(["s2"]);
    expect(investigation(monitor, row)).toContain("event=2026-10&snapshot=id&context=");
    expect(age("2026-10", new Date("2027-01-01T00:00Z"))).toBe(3);
  });
});

it("compares only unique markets on identical definitions and months", () => {
  const group = [1, 3, 7, 8].map((price, i) => ({ ...row, price, market: String(i), mom: i === 2 ? null : 0.1 }));
  const summary = comparableGroups([
    ...group,
    { ...row, currency: "USD" },
    { ...row, period: "2026-09" },
    { ...row, flag: "aggregate" },
  ]);
  expect(summary).toHaveLength(1);
  expect(summary[0]).toMatchObject({ median: 5, count: 4, paired: 3, low: { price: 1 }, high: { price: 8 } });
  expect(comparableGroups([...group, group[0]])).toEqual([]);
});
