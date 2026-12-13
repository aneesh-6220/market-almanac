import type { Metadata } from "next";
import { Suspense } from "react";
import { Loading } from "@/components/ui";
import index from "../../../public/monitor/index.json";
import { month } from "@/lib/format";
import { MonitorClient } from "./monitor-client";

export const metadata: Metadata = {
  title: "Global market monitor",
  description:
    "Find reported food prices by country, market and exact commodity. Investigate unusual changes and save a watchlist.",
  alternates: { canonical: "/monitor" },
};
export default function Page() {
  return (
    <div className="min-h-dvh">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="mb-2 text-xs font-semibold tracking-widest text-rain uppercase">WFP via HDX HAPI · Monthly archive</p>
          <h1 className="font-serif text-4xl md:text-5xl">Global market monitor</h1>
        </div>
        <div className="text-sm text-ink-2">
          {index.checks.countries} countries · {index.series.toLocaleString("en")} food series
          <br />
          Latest month anywhere <strong className="text-ink">{month(index.latest)}</strong>
        </div>
      </div>
      <Suspense fallback={<Loading label="Opening the monitor" />}>
        <MonitorClient />
      </Suspense>
    </div>
  );
}
