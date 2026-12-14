"use client";

import { StudioLink } from "@/components/studio-link";

import Link from "next/link";
import { useState } from "react";

import { CopyButton } from "@/components/market-bits";
import { SaveView, useSavedQuestion } from "@/components/save-view";
import { inputClass } from "@/components/ui";
import { download } from "@/lib/format";
import { exportUrl, type Investigation, permalink } from "@/lib/investigation-api";
import { updateQuery, useImmediateParams } from "@/lib/url-state";

import { bulletin, defaultSections, directionalCaveat, markdown, pricesCsv, sections } from "./bulletin";

const action = "inline-flex min-h-10 items-center rounded border border-line bg-surface px-3 text-sm font-medium hover:bg-surface-2";

// A vector plot prints cleanly without canvas resizing or another network request.
function PricePlot({ d }: { d: Investigation }) {
  const points = d.signals;
  const unit = d.subject.currency + "/" + d.subject.unit;
  const values = points.flatMap((p) => p.price == null ? [] : [p.price]);
  if (!values.length) return <p>No observations in this window.</p>;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const x = (i: number) => points.length === 1 ? 310 : 80 + i * 510 / (points.length - 1);
  const y = (price: number) => max === min ? 83 : 145 - (price - min) * 120 / (max - min);
  return (
    <figure className="my-3 break-inside-avoid">
      <figcaption className="text-sm">Monthly price · {unit} · {d.config.window.start} to {d.config.window.end}</figcaption>
      <svg viewBox="0 0 610 180" role="img" aria-label={`Monthly nominal prices in ${unit}, ranging from ${min} to ${max}. Gaps are unreported months.`} className="w-full">
        {[...new Set([min, max])].map((v) => (
          <g key={v}>
            <line x1="80" x2="590" y1={y(v)} y2={y(v)} stroke="currentColor" opacity=".3" />
            <text x="72" y={y(v) + 5} fill="currentColor" textAnchor="end" fontSize="14">{Number(v.toPrecision(5))}</text>
          </g>
        ))}
        {points.map((p, i) => {
          const last = points[i - 1]?.price;
          const event = p.period === d.config.event;
          return (
            <g key={p.period}>
              {event && <line x1={x(i)} x2={x(i)} y1="10" y2="151" stroke="currentColor" strokeDasharray="4 4" />}
              {p.price != null && <>
                {last != null && <line x1={x(i - 1)} x2={x(i)} y1={y(last)} y2={y(p.price)} stroke="currentColor" strokeWidth="2" />}
                <circle cx={x(i)} cy={y(p.price)} r={event ? 5 : 2.2} fill="currentColor"><title>{p.period} · {p.price} {unit}</title></circle>
              </>}
              {(i === 0 || i === points.length - 1) && (
                <text x={x(i)} y="174" fill="currentColor" textAnchor={i === 0 ? "start" : "end"} fontSize="15">{p.period}</text>
              )}
            </g>
          );
        })}
      </svg>
      <p className="text-xs text-ink-2">Dashed line at {d.config.event}. Gaps indicate missing observations.</p>
      <details className="mt-2 text-xs print:hidden">
        <summary className="cursor-pointer">Monthly price table</summary>
        <table className="w-full text-left">
          <thead><tr><th scope="col">Month</th><th scope="col">Price ({unit})</th></tr></thead>
          <tbody>{points.map((p) => <tr key={p.period}><th scope="row">{p.period}</th><td>{p.price ?? "Missing"}</td></tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}

export function BulletinView({ d }: { d: Investigation }) {
  const params = useImmediateParams();
  const get = (key: string) => params.get(key) ?? "";
  const saved = useSavedQuestion();
  const [draft, setDraft] = useState<string | null>(null);
  const [date] = useState(() => new Date().toISOString().slice(0, 10));
  const question = draft ?? saved;
  const b = bulletin(d, get("report"), get("peer"), question, window.location.origin, date);
  const name = `market-bulletin-${d.config.series_id}-${d.config.event}`;
  function update(selection: string, peer: string | null) {
    setDraft(question);
    const href = permalink("", d) + "&report=" + (selection || "summary") + (peer && selection.includes("p") ? "&peer=" + peer : "");
    updateQuery(href);
  }
  return (
    <div className="grid min-w-0 items-start gap-7 lg:grid-cols-[18rem_minmax(0,1fr)] print:block">
      <aside aria-label="Report settings" className="min-w-0 space-y-4 text-sm print:hidden">
        <Link href={permalink("", d)} className="text-rain underline">Edit event or reporting window</Link>
        <h2 className="mt-4 text-lg font-semibold">Report settings</h2>
        <label className="block">
          Research question
          <textarea maxLength={1200} className={inputClass + " mt-1 h-24 w-full py-2"} value={question}
            placeholder="Use the default question" onChange={(ev) => setDraft(ev.target.value)} />
        </label>
        <fieldset>
          <legend className="font-medium">Include in preview</legend>
          {Object.entries(sections).map(([key, label]) => (
            <label className="flex min-h-10 items-center gap-2" key={key}>
              <input type="checkbox" checked={b.selected.includes(key)}
                onChange={() => update([...defaultSections].filter((k) => b.selected.includes(k) !== (k === key)).join(""), b.peer)} />
              {label}
            </label>
          ))}
        </fieldset>
        {b.selected.includes("p") && !directionalCaveat(d) && d.peers.rows.length > 0 && (
          <label className="block">
            Highlight a comparable market
            <select className={inputClass + " mt-1 w-full"} value={b.peer ?? ""} onChange={(ev) => update(b.selected, ev.target.value)}>
              <option value="">Group only</option>
              {d.peers.rows.map((r) => <option key={r.series_id} value={r.series_id}>{r.market_name} · {r.admin1_name ?? r.series_id}</option>)}
            </select>
          </label>
        )}
        {get("peer") && !b.peer && <p role="alert">The requested peer is absent from this selection.</p>}
        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <button className="min-h-10 rounded bg-ink px-3 font-medium text-bg" onClick={() => window.print()}>Print / PDF</button>
          <button className={action} onClick={() => download(name + ".md", markdown(b), "text/markdown")}>Markdown</button>
          <button className={action} onClick={() => download(name + ".json", JSON.stringify(b, null, 2), "application/json")}>Report JSON</button>
          <button className={action} onClick={() => download(name + ".csv", pricesCsv(b))}>Prices CSV</button>
          {b.selected.includes("e") && d.context.economic?.status === "ok" && (
            <a className={action} href={exportUrl(d, "csv", { table: "economic_changes" })} download>Context CSV</a>
          )}
        </div>
        <p className="text-xs text-ink-2">JSON includes source data for hidden sections. Withheld directional evidence is omitted. Print, Markdown and JSON include your question.</p>
        <div className="flex flex-wrap items-center gap-2">
          <StudioLink country={d.subject.country_iso3} food={d.subject.commodity_name} id={d.config.series_id} type={d.subject.price_type} window={d.config.window} />
          <SaveView title={`Bulletin · ${b.title}`} question={question} href={b.link.slice(window.location.origin.length)} />
          <CopyButton icon="share" label="Copy report link" text={() => b.link} />
        </div>
        <p className="text-xs text-ink-2">Saving stores your question in this browser. The pinned link shares the data selection only.</p>
      </aside>
      <article aria-label="Report preview" className="min-w-0 border border-line bg-surface p-5 text-sm [overflow-wrap:anywhere] md:p-10 print:border-0 print:p-0 print:text-[10pt]">
        <header className="border-t-4 border-ink pt-3">
          <div className="flex flex-wrap justify-between gap-1 text-xs font-semibold uppercase tracking-widest">
            <span>Market Almanac · Price bulletin</span><span>{b.date} UTC</span>
          </div>
          <h1 className="mt-6 font-serif text-3xl leading-tight">{b.title}</h1>
          <p className="mt-1 text-ink-2">{b.scope}</p>
          <p className="mt-4 text-lg">{b.question}</p>
        </header>
        {b.chapters.map(({ heading, table, lines }) => (
          <section key={heading} className="mt-5 border-t border-line pt-3">
            <h2 className="mb-2 break-after-avoid text-base font-semibold">{heading}</h2>
            {table && (
              <table className="mb-3 w-full text-left tabular-nums">
                <thead><tr>{table.headers.map((cell) => <th scope="col" className="pb-1 pr-2 font-medium text-ink-2" key={cell}>{cell}</th>)}</tr></thead>
                <tbody>{table.rows.map((row, i) => (
                  <tr key={i} className="break-inside-avoid border-t border-line">{row.map((cell, j) => <td className="py-1 pr-2" key={j}>{cell}</td>)}</tr>
                ))}</tbody>
              </table>
            )}
            {heading === sections.h && <PricePlot d={d} />}
            {lines.map((line, i) => <p className="mt-1.5 leading-relaxed text-ink-2" key={i}>{line}</p>)}
          </section>
        ))}
        <a className="mt-2 block text-xs underline" href={b.link}>{b.link}</a>
      </article>
    </div>
  );
}
