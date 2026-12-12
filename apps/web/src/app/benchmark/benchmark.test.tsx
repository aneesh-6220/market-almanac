import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { fullStudy, studyError, type Population } from "@/lib/benchmark";

import { StudyBuilder } from "../workbench/benchmark/study-builder";
import { Prospective, Screening } from "./monitoring";
import { Groups } from "./tables";

const data: Population = {
  version: "1.0",
  start: "2023-01",
  end: "2026-06",
  methods: ["no_change", "economic", "history", "peers", "world"].map((name) => ({ name })),
  inventory: ["AAA", "BBB", "CCC"].map((country) => ({
    country, eligible: country === "CCC" ? 0 : 1, series: 2, observations: 100,
  })),
  groups: [
    { country: "AAA", commodity: "Maize", series: 1, n: 1, scored_months: ["2024-02"], history: 0.1, economic: 0.15, no_change: 0.12 },
    { country: "BBB", commodity: "Rice", series: 1, n: 1, scored_months: ["2024-02"], history: 0.06, economic: 0.04, no_change: 0.05 },
  ],
};

describe("benchmark subsets", () => {
  const spec = fullStudy(data);
  it("keeps inventory-only countries out of the default study", () => {
    expect(spec.countries).toEqual(["AAA", "BBB"]);
    expect(studyError(spec, data)).toBeNull();
  });
  it.each([
    { start: "2026-06" }, { start: "2026-07" }, { start: "2023-13" }, { end: "" }, { start: "2025-02", end: "2025-01" },
    { countries: ["AAA", "CCC"] }, { countries: ["AAA", "AAA"] }, { commodities: ["Rice"], countries: ["AAA"] },
    { methods: ["history", "economic"] }, { methods: [...spec.methods, "alien"] }, { version: "0" },
  ])("blocks an invalid selection %o", (patch) => {
    expect(studyError({ ...spec, ...patch }, data)).toBeTruthy();
  });
  it("updates export eligibility and protects the comparison set", async () => {
    const user = userEvent.setup();
    render(<StudyBuilder data={data} />);
    const save = screen.getByRole("button", { name: "Download study.json" });
    await user.click(screen.getByRole("button", { name: "Does CPI help?" }));
    expect(screen.getByLabelText("History + other markets")).not.toBeChecked();
    expect(screen.getByLabelText("No change")).toBeDisabled();
    await user.click(screen.getByLabelText(/AAA/));
    expect(save).toBeDisabled();
    await user.click(screen.getByLabelText("Maize"));
    expect(save).toBeEnabled();
  });
  it("does not carry forward group performance into empty combinations", async () => {
    const user = userEvent.setup();
    render(<Groups groups={data.groups} />);
    await user.selectOptions(screen.getByLabelText("Country (ISO3)"), "AAA");
    expect(screen.getByText("0.15000")).toBeVisible();
    await user.selectOptions(screen.getByLabelText("Commodity"), "Rice");
    expect(screen.getByRole("status")).toHaveTextContent("No published comparison");
    expect(screen.queryByText("0.15000")).toBeNull();
  });
});

describe("monitoring", () => {
  it("distinguishes matched synthetic rates from historical agreement", () => {
    render(<Screening />);
    expect(screen.getByRole("table", { name: "Synthetic onset detection" })).toBeVisible();
    expect(screen.getByText(/Agreement alone/)).toBeVisible();
  });
  it("never shows preliminary performance below the month gate", () => {
    const sample = {
      issued: 150, matured: 150, revised: 1, missing: 0, pending: 0, forecasts: [],
      minimum_months: 12, matured_months: 11, performance: { median3: 0.3, no_change: 0.2, seasonal: 0.1 },
    };
    const { rerender } = render(<Prospective data={sample} />);
    const section = within(screen.getByRole("region", { name: "Prospective forecast register" }));
    expect(section.queryByText(/0.30000/)).toBeNull();
    rerender(<Prospective data={{ ...sample, matured_months: 12 }} />);
    expect(section.getByText(/0.30000/)).toBeVisible();
  });
});
