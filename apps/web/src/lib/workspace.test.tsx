import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { WorkspaceClient } from "@/app/workspace/workspace-client";
import { SaveView, useSavedQuestion } from "@/components/save-view";
import { importWorkspace, maxBytes, parseWorkspace, readWorkspace, saveView, schema } from "./workspace";

vi.mock("next/navigation", () => ({
  usePathname: () => "/investigate",
  useSearchParams: () => new URLSearchParams("series=rice&event=2024-06"),
}));

const fixture = vi.hoisted(() => ({
  release: "v2", previous: "v1", definitions: [], countries: { NER: { name: "Niger", snapshot: "snap1" } },
  revisions: { rice: { new: ["2026-11"], corrected: ["2024-06"], removed: ["2024-07"] } },
  rows: [{ series: "rice", country: "NER", place: "Maradi", food: "Imported rice", type: "Retail",
    price: 550, unit: "KG", currency: "XOF", period: "2026-11", unusual: true, mom: 0.1, yoy: null }],
}));

vi.mock("@/lib/monitor", async (original) => ({
  ...await original<typeof import("@/lib/monitor")>(),
  useMonitor: () => ({ data: fixture }),
  age: () => 3,
}));

afterEach(() => { localStorage.clear(); });

const view = { title: "Rice", href: "/investigate?event=2024-06&series=rice", question: "Why here?" };

function Reader() {
  return <output>{useSavedQuestion()}</output>;
}

describe("local workspace", () => {
  it("restores questions across mounts and updates only the chosen URL", () => {
    const app = render(<><SaveView title="Rice" question={view.question} /><Reader /></>);
    fireEvent.click(screen.getByRole("button", { name: "Save view" }));
    expect(screen.getByText(view.question)).toBeVisible();
    expect(readWorkspace().views).toEqual([view]);
    app.unmount();
    render(<><Reader /><SaveView title="Rice" question="What next?" /></>);
    expect(screen.getByText(view.question)).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Update view" }));
    expect(screen.getByText("What next?")).toBeVisible();
    expect(readWorkspace().views).toHaveLength(1);
  });

  it("round trips, merges new URLs and keeps private local edits", () => {
    saveView(view);
    saveView({ title: "Compare", href: "/compare?s=one,two" });
    const backup = JSON.stringify(readWorkspace());
    localStorage.clear();
    saveView({ ...view, question: "Revised" });
    expect(importWorkspace(backup)).toBe(1);
    expect(readWorkspace().views[1].question).toBe("Revised");
    expect(importWorkspace(backup)).toBe(0);
  });

  it("rejects unsafe or corrupt imports atomically, including duplicate URL variants", () => {
    saveView(view);
    const original = localStorage.getItem(schema);
    for (const href of ["//other.test", "/\\example.test", "javascript:alert(1)", "/api", "/monitor/../data", "/unknown", "/monitor?series=x&series=y", "/monitor\n"]) {
      expect(() => importWorkspace(JSON.stringify({ schema, views: [view, { ...view, href }] }))).toThrow();
    }
    expect(() => parseWorkspace(JSON.stringify({ schema, views: [view, { ...view, href: "/investigate?series=rice&event=2024-06" }] }))).toThrow();
    expect(() => parseWorkspace(JSON.stringify({ schema: "other", views: [] }))).toThrow();
    expect(() => parseWorkspace("a".repeat(maxBytes + 1))).toThrow();
    expect(localStorage.getItem(schema)).toBe(original);
    localStorage.setItem(schema, "{");
    expect(() => saveView(view)).toThrow();
    expect(localStorage.getItem(schema)).toBe("{");
  });

  it("summarizes currently matched series-months with pinned links to changed records", () => {
    saveView({ title: "Niger", href: "/monitor?country=NER", reviewed: "v0" });
    render(<WorkspaceClient />);
    expect(screen.getByText(/New months · 1/)).toHaveTextContent("Corrections · 1 · Removed from source · 1");
    expect(screen.getByText(/Last reviewed v0/)).toBeVisible();
    fireEvent.click(screen.getByText(/Inspect changed months/));
    expect(screen.getByRole("link", { name: /Imported rice, Maradi/ })).toHaveAttribute("href", expect.stringContaining("event=2026-11&snapshot=snap1"));
  });

  it("distinguishes revisions from new data and opens the updated observation separately", () => {
    saveView({ ...view, reviewed: "v1" });
    render(<WorkspaceClient />);
    const entry = within(screen.getByRole("article"));
    expect(entry.getByText(/New months · 2026-11/)).toHaveTextContent("Corrections · 2024-06 · Removed from source · 2024-07");
    expect(entry.getByText(/Nov 2026/)).toHaveTextContent("stale");
    expect(entry.getByRole("link", { name: "Rice" })).toHaveAttribute("href", view.href);
    expect(entry.getByRole("link", { name: /Investigate/ })).toHaveAttribute("href", expect.stringContaining("/investigate?series=rice&event=2026-11&snapshot=snap1&context="));
    fireEvent.click(entry.getByText("Mark reviewed"));
    expect(readWorkspace().views[0].reviewed).toBe("v2");
    fireEvent.click(entry.getByText("Remove"));
    fireEvent.click(entry.getByText("Confirm removal"));
    expect(readWorkspace().views).toEqual([]);
  });
});
