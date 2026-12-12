"use client";

import { useState, type ReactNode } from "react";

import { Field, Select } from "@/components/ui";
import { count, dec, sorted, type Group } from "@/lib/benchmark";

export function ResultsTable({ title, columns, children }: {
  title: string; columns: string[]; children: ReactNode;
}) {
  return (
    <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={title}>
      <table className="w-full text-right text-sm tabular-nums [&_tr]:border-b [&_tr]:border-line [&_td]:px-2 [&_td]:py-2.5 [&_th]:px-2 [&_th]:py-2.5 [&_th]:font-medium [&_th:first-child]:text-left">
        <caption className="sr-only">{title}</caption>
        <thead className="bg-surface-2 text-xs text-ink-2">
          <tr>{columns.map((col) => <th key={col} scope="col">{col}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}

export function Groups({ groups }: { groups: Group[] }) {
  const [country, setCountry] = useState("");
  const [commodity, setCommodity] = useState("");
  const options = (key: "commodity" | "country") =>
    sorted(groups.map((g) => g[key])).map((value) => ({ value, label: value }));
  const rows = groups.filter((g) => (!country || g.country === country) && (!commodity || g.commodity === commodity));
  return (
    <>
      <div className="my-4 flex flex-wrap gap-4">
        <Field htmlFor="group-country" label="Country (ISO3)">
          <Select id="group-country" value={country} onChange={setCountry} placeholder="All countries" options={options("country")} />
        </Field>
        <Field htmlFor="group-food" label="Commodity">
          <Select id="group-food" value={commodity} onChange={setCommodity} placeholder="All foods" options={options("commodity")} />
        </Field>
      </div>
      {rows.length ? (
        <ResultsTable title="Absolute log error by group" columns={["Country · commodity", "Series", "Scored", "No change", "History", "History + CPI"]}>
          {rows.map((g) => (
            <tr key={g.country + g.commodity}>
              <th scope="row">{g.country} · {g.commodity}</th>
              <td>{count(g.series)}</td><td>{count(g.n)}</td>
              <td>{dec(g.no_change)}</td><td>{dec(g.history)}</td><td>{dec(g.economic)}</td>
            </tr>
          ))}
        </ResultsTable>
      ) : <p role="status">No published comparison for this combination.</p>}
    </>
  );
}
