import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { build, validate, period, months, type Source, type Entity, type Design } from "./dataset";
import { correlation, csv, distance, quantile, summarize } from "./analysis";

const spec: Design = {
  spec_version: "ma-research-spec/1",
  id: "studio-study",
  question: "How do markets move?",
  title: "Research Studio",
  hypothesis: "Exploratory associations only",
  estimand: "Median growth",
  study_type: "associational",
  population: {
    countries: ["NER", "MLI", "BFA", "BEN"],
    min_coverage: 0.8,
    min_observations: 90,
    price_types: ["Retail"],
    require_coordinates: false,
  },
  dataset: {
    version: 1,
    release: "ac992af3b73508e1",
    commodity: "Rice (imported)",
    start: "2017-01",
    end: "2026-09",
    series: [],
    unit: "KG",
    currency: "XOF",
    flag: "actual",
    balanced: false,
    indicators: ["world", "cpi", "fx"],
    exposure: "world",
    lags: [0, 1, 2, 3],
    delay: 2,
    cutoff: "",
  },
};
function fixture() {
  const local = structuredClone(spec);
  local.population.countries = ["NER"];
  const prices = Object.fromEntries(Array.from({ length: 118 }, (_, i) => [period(months("2016-12") + i), 100 + i]));
  const s: Entity = {
    id: "ps_1",
    market: "A",
    lat: 0,
    lon: 0,
    commodity: "Rice (imported)",
    unit: "KG",
    currency: "XOF",
    type: "Retail",
    code: "a",
    country: "NER",
    flag: "actual",
    prices,
    excluded: {},
    refs: [],
  };
  const c = { values: { ...prices }, breaks: ["2018-02"], key: "cpi", unit: "index" };
  const source: Source = { series: [s], context: { cpi: c, world_rice: { ...c, breaks: [], key: "world" } } };
  return { s, c, local, sources: { NER: source } };
}
describe("Archive and calendar validation", () => {
  it("pins the publisher index and four-country transmission sample", () => {
    const read = (file: string, sha: string) => {
      const bytes = readFileSync("public/studio/" + file + ".json");
      expect(createHash("sha256").update(bytes).digest("hex")).toBe(sha);
      return JSON.parse(bytes.toString());
    };
    const index = read("index", "84dcf683bbca270429b01b5af4ac53cb8049470d525a20d9f3d456bf4099f098");
    const sources = Object.fromEntries(
      spec.population.countries.map((iso) => [iso, read(iso, index.countries[iso].sha256)]),
    );
    const panel = build(spec, sources);
    expect(panel.size).toBe(112 * 117);
    expect(panel.eligible.reduce((n, s) => n + s.n, 0)).toBe(12240);
    expect(panel.eligible.filter((s) => s.entity.country === "BEN")).toHaveLength(4);
  });
  it("masks gaps, crossing CPI breaks and unavailable lag history before calculation", () => {
    const { s, c, local, sources } = fixture();
    delete s.prices["2017-11"];
    delete c.values["2017-09"];
    const { rows } = build(local, sources).eligible[0];
    expect(rows[0].dlog).toBeNull();
    expect(rows[1].lag_1).toBeNull();
    expect(rows[2].lag_1).toBeCloseTo(Math.log(102 / 101), 13);
    expect(rows[10].price).toBeNull();
    expect(rows[11].dlog).toBeNull();
    expect(rows[12].ma3).toBeNull();
    expect(rows[12].yoy).toBeCloseTo(1200 / 101);
    expect(rows[12].sd12).toBeNull();
    expect(rows[12].lag_3).toBeNull();
    expect(rows[13].relative).toBeNull();
    expect(rows[14].relative).toBeCloseTo(0, 12);
    expect(rows[14].fx).toBeNull();
    local.dataset.balanced = true;
    expect(build(local, sources).eligible).toHaveLength(0);
  });
  it("withholds revised data before availability, invalid timing and causal designs", () => {
    const { local } = fixture();
    local.study_type = "predictive";
    local.dataset.cutoff = "2026-11";
    expect(validate(local)).toContain("revised");
    local.dataset.cutoff = "2026-12";
    expect(validate(local)).toBe("");
    local.dataset.delay = 4;
    expect(validate(local)).toContain("delay");
    local.dataset.delay = 2;
    local.question = "What causes these price changes?";
    expect(validate(local)).toContain("causal");
    expect(validate({ ...spec, dataset: { ...spec.dataset, lags: [-1] } })).toContain("lags");
  });
  it("rejects wrong FX direction and duplicate markets", () => {
    const { local, sources, c, s } = fixture();
    sources.NER.context.fx = { ...c, unit: "USD per domestic unit" };
    expect(() => build(local, sources)).toThrow(/exchange-rate/);
    delete sources.NER.context.fx;
    sources.NER.series.push({ ...s, id: "ps_2" });
    expect(() => build(local, sources)).toThrow(/market/);
  });
});
describe("Geographic and statistical comparisons", () => {
  it("compares aligned prices and never mixes units", () => {
    const { local, sources, s } = fixture();
    const b = {
      ...s,
      id: "b",
      code: "b",
      lon: 90,
      prices: Object.fromEntries(Object.entries(s.prices).map(([k, v]) => [k, 2 * v])),
    };
    sources.NER.series.push(b);
    expect(distance(s, b)).toBeCloseTo(10007.56, 2);
    const panel = build(local, sources);
    const results = summarize(panel.eligible, panel);
    expect(results.trend[0].dispersion).toBeNull();
    expect(results.pairs[0].median_abs_log_gap).toBeCloseTo(Math.LN2);
    expect(results.pairs[0].correlation).toBeCloseTo(1);
    panel.eligible[1].entity.unit = "bag";
    expect(() => summarize(panel.eligible, panel)).toThrow(/Incompatible/);
    expect(distance(s, { ...b, lon: null })).toBeNull();
  });
  it("suppresses spurious correlation of constant or sparse samples", () => {
    expect(
      correlation([
        [1, 2],
        [3, 4],
      ]),
    ).toBeNull();
    expect(correlation(Array.from({ length: 20 }, (_, i) => [i, 1]))).toBeNull();
    expect(quantile([4, 1, 2, 3], 0.25)).toBe(1.75);
    expect(csv([{ name: '=cmd("x")', value: -1 }])).toContain("'=cmd");
  });
});
