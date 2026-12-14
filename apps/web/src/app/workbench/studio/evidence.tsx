"use client";

import { useState } from "react";
import { Panel, Note } from "@/components/ui";
import { evidence } from "./dataset";
import type { z } from "zod";

export const action =
  "inline-flex min-h-10 items-center justify-center rounded border border-line px-3 py-2 text-sm font-medium hover:bg-surface-2 disabled:opacity-40 aria-pressed:bg-ink aria-pressed:text-bg";

export function Evidence() {
  const [data, setData] = useState<z.infer<typeof evidence>>();
  const [message, setMessage] = useState("");
  async function load(file?: File) {
    setData(undefined);
    setMessage("Opening…");
    try {
      if (file && file.size > 4_000_000) throw Error();
      const result = evidence.parse(
        file ? JSON.parse(await file.text()) : await (await fetch("/studio/study.json")).json(),
      );
      setData(result);
      setMessage(
        file ? "Local result · unverified file. Check its hashes separately." : "Archived result · exploratory",
      );
    } catch {
      setMessage("Cannot open this result. Choose result.json from a Studio package, up to 4 MB.");
    }
  }
  return (
    <Panel
      id="evidence"
      className="mt-6"
      title="Transmission study & saved results"
      note="Open the archived investigation or inspect result.json from an extracted local package. Your file stays on this device."
    >
      <div className="flex flex-wrap items-center gap-3">
        <button className={action} disabled={message === "Opening…"} onClick={() => void load()}>
          View transmission results
        </button>
        <a className={action} href="/studio/study.md">
          Read the study · Markdown
        </a>
        <a className={action} href="/studio/study.zip" download>
          Study package · ZIP
        </a>
        <label className="text-sm">
          Open result{" "}
          <input
            type="file"
            accept=".json"
            className="max-w-full file:rounded file:bg-surface-2 file:p-2"
            disabled={message === "Opening…"}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) void load(f);
              e.target.value = "";
            }}
          />
        </label>
      </div>
      <div role="status" className="my-2 text-sm text-ink-2">
        {message}
      </div>
      {data && (
        <div className="space-y-3 break-words text-sm">
          <h3 className="font-serif text-2xl">{data.spec.question}</h3>
          <p>
            {data.spec.population.countries.join(", ")} · {data.spec.dataset.commodity} · {data.spec.dataset.start} –{" "}
            {data.spec.dataset.end} · {data.spec.dataset.release}
          </p>
          <Note>
            Archived and local results are separate from your live design above. Associations can reflect omitted
            shocks. No validated uncertainty estimates or causal interpretation.
          </Note>
          {data.models.map((m, i) => (
            <div className="space-y-2 border-t border-line pt-3" key={i}>
              <p>
                <strong>{m.group}</strong> · {m.n} observations · cumulative coefficient {m.cumulative.toPrecision(4)}
              </p>
              <dl className="flex flex-wrap gap-6">
                {Object.entries(m.coefficients).map(([name, v]) => (
                  <div key={name}>
                    <dt className="text-ink-3">{name}</dt>
                    <dd>{v.toPrecision(4)}</dd>
                  </div>
                ))}
              </dl>
              <details>
                <summary className="cursor-pointer">Diagnostics and sensitivity</summary>
                <pre tabIndex={0} className="code-block">
                  {JSON.stringify({ diagnostics: m.diagnostics, sensitivity: m.sensitivity }, null, 2)}
                </pre>
              </details>
            </div>
          ))}
          {data.withheld.map((w, i) => (
            <p key={i}>Withheld · {w}</p>
          ))}
          <details>
            <summary className="cursor-pointer">Specification and sample</summary>
            <pre tabIndex={0} className="code-block">{JSON.stringify({ summary: data.summary, spec: data.spec }, null, 2)}</pre>
          </details>
        </div>
      )}
    </Panel>
  );
}
