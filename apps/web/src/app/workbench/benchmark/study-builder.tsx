"use client";

import Link from "next/link";
import { useState } from "react";

import { Field, inputClass, Panel, Stat } from "@/components/ui";
import {
  count, fullStudy, labels, matches, requiredMethods, studyError, type Population, type Study,
} from "@/lib/benchmark";
import { download } from "@/lib/format";

function Choices({ title, options, selected, locked = [], update, label }: {
  title: string;
  options: string[];
  selected: string[];
  locked?: string[];
  update: (values: string[]) => void;
  label: (value: string) => string;
}) {
  return (
    <fieldset className="mt-4">
      <legend className="text-sm font-medium">{title}</legend>
      <div className="mt-2 grid gap-2 text-sm sm:grid-cols-2">
        {options.map((v) => (
          <label key={v} className="flex items-center gap-2">
            <input type="checkbox" checked={selected.includes(v)} disabled={locked.includes(v)}
              onChange={(e) => update(options.filter((o) => o === v ? e.target.checked : selected.includes(o)))} />
            {label(v)}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function StudyBuilder({ data }: { data: Population }) {
  const full = fullStudy(data);
  const [spec, set] = useState<Study>(full);
  const error = studyError(spec, data);
  const available = data.groups.filter((g) => matches(g, spec));
  const unscored = available.filter((g) => !g.scored_months.some((m) => m >= spec.start && m <= spec.end));
  const series = available.reduce((total, g) => total + g.series, 0);
  const json = JSON.stringify(spec, null, 2) + "\n";
  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <div className="space-y-5">
        <Panel title="1. Choose a question"
          note="These presets select methods. You can add other comparisons below.">
          <div className="flex flex-wrap gap-2">
            {[
              { label: "Does CPI help?", methods: requiredMethods },
              { label: "Do other markets help?", methods: [...requiredMethods, "peers"] },
              { label: "Do world prices help?", methods: [...requiredMethods, "world"] },
              { label: "Compare all methods", methods: full.methods },
            ].map(({ label, methods }) => (
              <button key={label} type="button" className="rounded border border-line px-3 py-2 text-sm hover:bg-surface-2 aria-pressed:bg-ink aria-pressed:text-bg"
                aria-pressed={full.methods.every((m) => methods.includes(m) === spec.methods.includes(m))}
                onClick={() => set({ ...spec, methods: full.methods.filter((m) => methods.includes(m)) })}>
                {label}
              </button>
            ))}
          </div>
        </Panel>
        <Panel title="2. Choose the population"
          note="Only countries with eligible groups are selectable. Counts use the full published window.">
          <Choices title="Commodities" options={full.commodities} selected={spec.commodities}
            update={(commodities) => set({ ...spec, commodities })} label={(v) => v} />
          <Choices title="Countries · eligible / inventory series" options={full.countries} selected={spec.countries}
            update={(countries) => set({ ...spec, countries })}
            label={(v) => {
              const row = data.inventory.find((r) => r.country === v);
              return row ? `${v} · ${count(row.eligible)} / ${count(row.series)}` : v;
            }} />
          <div className="mt-3 flex flex-wrap gap-4 text-sm text-rain underline">
            <button type="button" onClick={() => set({ ...spec, countries: full.countries })}>Select all</button>
            <button type="button" onClick={() => set({ ...spec, countries: [] })}>Clear countries</button>
            <Link href="/benchmark#coverage">Inspect exclusions</Link>
          </div>
        </Panel>
        <Panel title="3. Set the target window" note={`Monthly targets, inclusive from ${full.start} to ${full.end}. Horizon and release lags are fixed.`}>
          <div className="grid gap-3 sm:grid-cols-2">
            {(["start", "end"] as const).map((k) => (
              <Field key={k} label={k === "start" ? "First month" : "Last month"} htmlFor={`spec-${k}`}>
                <input className={inputClass} type="month" placeholder="YYYY-MM" id={`spec-${k}`}
                  value={spec[k]} min={full.start} max={full.end}
                  onChange={(e) => set({ ...spec, [k]: e.target.value })} />
              </Field>
            ))}
          </div>
        </Panel>
        <Panel title="4. Compare methods" note="The three core models stay selected. Every run uses the full set of methods to determine which observations qualify for scoring.">
          <Choices title="Methods" options={full.methods} selected={spec.methods} locked={requiredMethods}
            update={(methods) => set({ ...spec, methods })} label={(m) => labels[m] ?? m} />
        </Panel>
      </div>
      <Panel title="Run locally" className="lg:sticky lg:top-4">
        <div className="mb-4 grid grid-cols-2 gap-3">
          <Stat label="Selected series" value={count(series)} hint="before target availability" />
          <Stat label="Methods" value={spec.methods.length} />
        </div>
        <p role="status" className={error ? "text-sm text-bad" : "text-sm text-good"}>
          {error ?? "Specification passes the selection and date checks."}
        </p>
        {!error && unscored.length > 0 && (
          <p className="mt-2 text-sm text-ink-2">
            No matched forecasts for {unscored.map((g) => g.country + " " + g.commodity).join(", ")}.
            These groups remain in coverage counts and contribute no scores.
          </p>
        )}
        <button type="button" className="my-4 rounded bg-ink px-4 py-2 text-sm font-medium text-bg disabled:opacity-40"
          disabled={!!error} onClick={() => download("study.json", json, "application/json")}>
          Download study.json
        </button>
        <button type="button" className="ml-3 text-sm text-rain underline" onClick={() => set(full)}>Reset</button>
        <details className="mb-4 text-sm">
          <summary className="cursor-pointer">Review JSON</summary>
          <pre className="code-block mt-2 max-h-60">{json}</pre>
        </details>
        <p className="text-sm text-ink-2">
          Get the <Link href="/benchmark#files" className="text-rain underline">replication files and setup instructions</Link>.
          Save the JSON in the repository root and run this command. The offline engine checks the inputs and computes actual coverage.
        </p>
        <pre className="code-block mt-3 whitespace-pre-wrap! break-words">uv run python -m market_almanac.benchmark run --spec study.json --out dist/custom</pre>
      </Panel>
    </div>
  );
}
