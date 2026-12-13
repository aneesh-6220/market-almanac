import { describe, expect, it } from "vitest";

import { type Draft, investigationDraft, toYaml } from "./workbench-client";

const base: Draft = {
  id: "t-study-v1",
  title: 'A "quoted" title: with colon',
  question: "Does weather help forecasts of prices?",
  hypothesis: "Family B beats family A on loss.",
  estimand: "Loss ratio B over A, country-balanced.",
  studyType: "predictive",
  confirmatory: true,
  countries: ["ETH", "UGA"],
  categories: "cereals and tubers",
  horizons: [1, 3],
  testStart: "2022-01-01",
  robustness: ["price_lag_0"],
  controls: ["weather_time_shift_60"],
  seed: 7,
};

describe("toYaml", () => {
  it("emits one hypothesis per horizon and escapes free text", () => {
    const y = toYaml(base);
    expect(y).toContain("evidence_class: confirmatory");
    expect(y).toContain("countries: [ETH, UGA]");
    expect(y).toContain('title: "A \\"quoted\\" title: with colon"');
    expect(y.match(/- id: H\d/g)).toHaveLength(2);
    expect(y).toContain("negative_controls: [weather_time_shift_60]");
  });
  it("omits forecast-only sections for descriptive studies", () => {
    const y = toYaml({
      ...base,
      studyType: "descriptive",
      confirmatory: false,
    });
    expect(y).not.toContain("predictive:");
    expect(y).not.toContain("negative_controls");
    expect(y).toContain("descriptive:");
  });
});

it("keeps investigation commodity, price type, country and dates in a descriptive follow-up", () => {
  const filters = new URLSearchParams("country=NER&commodity=64&type=Retail&start=2022-06&end=2025-06");
  const yaml = toYaml(investigationDraft(filters)!);
  expect(yaml).toContain("study_type: descriptive");
  expect(yaml).toContain("countries: [NER]");
  expect(yaml).toContain('price_types: ["Retail"]');
  expect(yaml).toContain('commodity_codes: ["64"]');
  expect(yaml).toContain("period_start: 2022-06-01");
  expect(yaml).toContain("period_end: 2025-06-01");
  filters.set("end", "2020-06");
  expect(investigationDraft(filters)).toBeNull();
});
