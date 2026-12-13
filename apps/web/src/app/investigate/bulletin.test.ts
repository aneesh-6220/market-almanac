import { describe, expect, it } from "vitest";

import context from "@/lib/__fixtures__/economic-context.json";
import demo from "@/lib/__fixtures__/investigation-demo.json";
import { EconomicAvailable } from "@/lib/economic-context";
import { InvestigationSchema } from "@/lib/investigation-api";

import { bulletin, defaultSections, markdown, pricesCsv } from "./bulletin";

const d = InvestigationSchema.parse(demo.investigation);
const args = ["<img src=x>\n# Analyst question", "https://example.org", "2026-12-13"] as const;

describe("market bulletin", () => {
  it("reproduces event, selected peer, group denominator and raw observations without putting private text in the URL", () => {
    const peer = d.peers.rows[0];
    const b = bulletin(d, defaultSections, peer.series_id, ...args);
    const view = new URL(b.link);
    expect(view.searchParams.get("peer")).toEqual(peer.series_id);
    expect(view.searchParams.get("snapshot")).toBe(d.config.snapshot_id);
    expect(view.searchParams.get("start")).toBe(d.config.window.start);
    expect(b.link).not.toContain("Analyst");
    expect(b.scope).toMatch(/Synthetic/);
    expect(markdown(b)).toContain(`${d.peers.extent.n_elevated} of ${d.peers.extent.n_assessable} assessable peers`);
    expect(markdown(b)).not.toContain("<img");
    expect(markdown(b)).toContain(peer.market_name);
    expect(JSON.parse(JSON.stringify(b)).investigation.signals).toEqual(d.signals);
    const csv = pricesCsv(b).split("\n");
    expect(csv).toHaveLength(1 + d.signals.length);
    expect(csv[1]).toContain(`${d.signals[0].period},${d.signals[0].price},${d.signals[0].mom_pct}`);
    expect(csv[1]).toContain(d.config.snapshot_id);
    expect(csv[1]).toContain(`${d.subject.currency},${d.subject.unit}`);
    expect(csv[1]).toContain("Synthetic");
    expect(csv[1]).not.toContain("WFP");
  });

  it("honours omitted sections, missing measures and potentially hazardous CSV text", () => {
    const copy = structuredClone(d);
    copy.subject.market_name = "=SUM(A1)";
    copy.magnitude.event_yoy_pct = null;
    const b = bulletin(copy, "summary", d.peers.rows[0].series_id, ...args);
    expect(b.peer).toBeNull();
    expect(markdown(b)).not.toContain("Comparable markets");
    expect(markdown(b)).not.toContain("Economic context");
    expect(b.chapters[0].table?.rows[0][2]).toBe("—");
    expect(pricesCsv(b)).toContain("'=SUM(A1)");
  });

  it.each([null, 0, -0.02])("withholds directional prose and peer labels when annual change is %s under an upward screen", (change) => {
    const copy = structuredClone(d);
    copy.magnitude.event_yoy_pct = change;
    const b = bulletin(copy, "hp", copy.peers.rows[0].series_id, ...args);
    expect(b.investigation.evidence).toBeNull();
    expect(b.peer).toBeNull();
    expect(markdown(b)).toContain("Directional comparisons are withheld");
    expect(markdown(b)).not.toContain("also had unusual changes");
  });

  it("records the economic vintage, publication assumptions and unavailable comparisons", () => {
    const economic = EconomicAvailable.parse(context.missing_food.economic);
    economic.as_of = "2024-11";
    const b = bulletin({ ...d, context: { ...d.context, economic } }, "e", "unknown", ...args);
    expect(b.link).toContain(`&context=${economic.snapshot.snapshot_id}&as_of=2024-11`);
    const econ = b.chapters.find((ch) => ch.heading === "Economic context")!;
    expect(econ.table?.rows[2][1]).toMatch(/empty/);
    expect(econ.lines.join(" ")).toContain(economic.assumptions.note);
  });
});
