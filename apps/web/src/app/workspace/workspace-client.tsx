"use client";

import { Download, Upload } from "lucide-react";
import Link from "next/link";
import { useMemo, useRef, useState } from "react";

import { CopyButton } from "@/components/market-bits";
import { useWorkspace } from "@/components/save-view";
import { ButtonLink, Loading, Note } from "@/components/ui";
import { download, month, pct } from "@/lib/format";
import { age, filtered, investigation, useMonitor, type Monitor, type Row } from "@/lib/monitor";
import { importWorkspace, maxBytes, removeView, reviewView, type View } from "@/lib/workspace";

const button = "inline-flex min-h-10 items-center gap-2 rounded border border-line bg-surface px-3 text-sm font-medium hover:bg-surface-2 disabled:opacity-60";
const link = "text-rain underline underline-offset-4";

function watch(view: View) {
  const { pathname, searchParams } = new URL(view.href, "https://workspace.invalid");
  if (pathname === "/monitor") return searchParams;
  const series = searchParams.get("series");
  if (series && (pathname === "/market" || pathname === "/investigate")) return new URLSearchParams({ series });
  return null;
}

const changes = [
  ["new", "New months"], ["backfill", "Late additions"], ["corrected", "Corrections"],
  ["removed", "Removed from source"], ["metadata", "Metadata changes"],
];

function summarize(data: Monitor, view: View) {
  const params = watch(view)!;
  const series = params.get("series");
  const rows = filtered(data, params);
  let latest: Row | undefined;
  let unusual = 0;
  const totals = new Map<string, number>();
  const examples: { row: Row; label: string; event: string }[] = [];
  for (const row of rows) {
    if (row.unusual) unusual++;
    if (!latest || row.period > latest.period || (row.period === latest.period && !latest.unusual && row.unusual)) latest = row;
    if (!data.previous || series) continue;
    const revision = data.revisions[row.series];
    if (!revision) continue;
    let listed = false;
    for (const [key, label] of changes) {
      const months = revision[key];
      if (!months?.length) continue;
      totals.set(key, (totals.get(key) ?? 0) + months.length);
      if (examples.length < 4 && !listed && key !== "removed" && key !== "metadata") {
        examples.push({ row, label, event: months.reduce((a, b) => a > b ? a : b) });
        listed = true;
      }
    }
  }
  // A withdrawn series can disappear from the current index. A direct watch still has its ID.
  const details: string[] = [];
  for (const [key, label] of changes) {
    const value = series ? data.revisions[series]?.[key]?.join(", ") : totals.get(key)?.toLocaleString();
    if (value) details.push(label + " · " + value);
  }
  return { latest, count: rows.length, unusual, details, single: !!series, examples };
}

function Snapshot({ view, data, review }: { view: View; data: Monitor; review: () => void }) {
  const { latest, count, unusual, details, single, examples } = useMemo(() => summarize(data, view), [data, view]);
  const reviewed = view.reviewed === data.release;
  return (
    <div className="mt-3 grid items-start gap-4 text-sm md:grid-cols-[1.3fr_1fr]">
      <div>
        {!single && <p className="mb-1 text-ink-2">{count.toLocaleString()} matching series · {unusual.toLocaleString()} with an unusual peak</p>}
        {latest ? (
          <>
            <p className="font-medium">{count > 1 && "Latest example · "}{latest.food} · {latest.place}, {latest.country} · {latest.type}</p>
            <p>
              <span className={age(latest.period) >= 3 ? "font-medium text-warn" : ""}>
                {month(latest.period)}{age(latest.period) >= 3 && " (stale)"}
              </span>
              {" · "}{latest.price} {latest.currency}/{latest.unit}{latest.unusual && " · Unusual peak"}
            </p>
            {(latest.concern || latest.conflicts > 0) && <p className="text-warn">Check data quality before interpreting.</p>}
            <p className="text-ink-2">1 month {pct(latest.mom, 1)} · 12 months {pct(latest.yoy, 1)}</p>
            <div className="mt-2 flex flex-wrap gap-x-5 gap-y-2">
              <Link prefetch={false} className={link} href={investigation(data, latest)}>Investigate &amp; report</Link>
              <Link prefetch={false} className={link} href={`/market?series=${latest.series}`}>Price history</Link>
              <Link prefetch={false} className={link} href={`/monitor?country=${latest.country}`}>Country context</Link>
            </div>
          </>
        ) : <p>No matching observation in this monitor. Open the saved view to check coverage.</p>}
      </div>
      <div>
        <p className="font-medium">{reviewed ? "Reviewed" : view.reviewed ? "Review latest release" : "Latest release"}</p>
        {!data.previous ? (
          <p className="text-ink-2">Baseline only. No earlier release is available for comparison.</p>
        ) : (
          <>
            <p className="text-ink-2">Price records vs. {data.previous}{!single && " · counts by series-month for current matches only"}</p>
            <p>{details.length ? details.join(" · ") : "No recorded price or metadata changes in scope."}</p>
            {!!data.definitions.length && <p>Definitions changed. Check the release notes.</p>}
            {examples.length > 0 && (
              <details className="mt-2">
                <summary className="cursor-pointer">Inspect changed months ({examples.length})</summary>
                <ul className="mt-2 space-y-2">
                  {examples.map(({ row, label, event }) => (
                    <li key={row.series}>
                      {label} · <Link prefetch={false} className={link} href={investigation(data, { ...row, period: event })}>
                        {row.food}, {row.place}, {row.country} · {month(event)}
                      </Link>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {view.reviewed && !reviewed && view.reviewed !== data.previous && (
              <p>Last reviewed {view.reviewed}. Earlier intervening changes are unavailable.</p>
            )}
          </>
        )}
        {!reviewed && <button type="button" className={button + " mt-2"} onClick={review}>Mark reviewed</button>}
      </div>
    </div>
  );
}

function Watches({ views, onReview }: { views: View[]; onReview: (href: string, release: string) => void }) {
  const { data, isError, refetch } = useMonitor();
  return (
    <section aria-label="Watchlist">
      <h2 className="font-serif text-3xl">Watchlist</h2>
      {data ? (
        <p className="mt-1 text-sm text-ink-2">WFP monitor · {data.release} · Latest nominal price per series, separate from any saved historical event. A dash means no comparable month. Stale from three months old. Unusual peaks are historical screens, never risk estimates.</p>
      ) : isError ? (
        <p role="alert">Monitor unavailable. Saved links still work. <button className={link} onClick={() => refetch()}>Retry</button></p>
      ) : <Loading label="Checking the latest monitor" />}
      {views.map((view) => (
        <Entry key={view.href} view={view}>
          {data && <Snapshot data={data} view={view} review={() => onReview(view.href, data.release)} />}
        </Entry>
      ))}
    </section>
  );
}

function Entry({ view, children }: { view: View; children?: React.ReactNode }) {
  const [confirm, setConfirm] = useState(false);
  const [error, setError] = useState(false);
  return (
    <article className="mt-4 border-t border-line pt-4 [overflow-wrap:anywhere]">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-medium">
          <Link prefetch={false} className={link} href={view.href}>{view.title}</Link>
        </h3>
        {confirm ? (
          <div className="flex gap-2">
            <button className={button} onClick={() => setConfirm(false)}>Cancel</button>
            <button className={button + " text-bad"} onClick={() => {
              try { removeView(view.href); } catch { setError(true); }
            }}>Confirm removal</button>
          </div>
        ) : (
          <button className="min-h-10 text-sm text-ink-2 underline" aria-label={`Remove ${view.title}`} onClick={() => setConfirm(true)}>Remove</button>
        )}
      </div>
      {error && <p role="alert">Could not remove this view. Check browser storage.</p>}
      {view.question && <p className="mb-2 italic">{view.question}</p>}
      <details className="text-sm text-ink-2">
        <summary className="cursor-pointer">Saved address</summary>
        <code className="my-2 block">{view.href}</code>
        <CopyButton label="Copy link" icon="share" text={() => window.location.origin + view.href} />
      </details>
      {children}
    </article>
  );
}

export function WorkspaceClient() {
  const workspace = useWorkspace();
  const input = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState("");
  const [limit, setLimit] = useState(6);
  if (workspace === null) return <Loading label="Reading saved views" />;
  if (!workspace) return <Note tone="warn">Cannot read this workspace. Browser storage is blocked or contains invalid data. Nothing was overwritten.</Note>;
  const watches = workspace.views.filter(watch);
  const bookmarks = workspace.views.filter((v) => !watch(v));

  async function upload(file: File) {
    try {
      if (file.size > maxBytes) throw new Error("Workspace file exceeds 512 KiB.");
      const count = importWorkspace(await file.text());
      setMessage(`Added ${count} saved views. Existing views were kept.`);
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Could not import workspace.");
    }
  }

  return (
    <div className="space-y-8">
      <div>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <span className="mr-auto font-medium">{workspace.views.length} saved · This browser only</span>
          <ButtonLink variant="quiet" href="/workbench/studio">Research Studio</ButtonLink>
          <button className={button} onClick={() => input.current?.click()}><Upload size={16} aria-hidden /> Import workspace</button>
          <input ref={input} hidden type="file" accept=".json,application/json" aria-label="Workspace JSON" onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) void upload(file);
            event.target.value = "";
          }} />
          <button className={button} disabled={!workspace.views.length} onClick={() => download("market-almanac-workspace.json", JSON.stringify(workspace), "application/json")}>
            <Download size={16} aria-hidden /> Export workspace
          </button>
        </div>
        <p className="text-sm text-ink-2">
          No alerts or automatic sync. Clearing browser storage removes saved views. Your JSON backup includes private research questions.
          Shared links omit your question. Import adds new addresses and keeps existing ones.
        </p>
        <p role="status" className="mt-2 font-medium">{message}</p>
      </div>
      {!watches.length && (
        <section className="border-y border-line py-6">
          <h2 className="font-serif text-3xl">Start a watchlist</h2>
          <p className="my-3">Choose a country, commodity or market in the monitor. Use “Save view” to return here for the next release.</p>
          <ButtonLink href="/monitor">Open monitor</ButtonLink>
        </section>
      )}
      {!!watches.length && (
        <Watches views={watches.slice(0, limit)} onReview={(href, release) => {
          try { reviewView(href, release); setMessage(""); } catch { setMessage("Could not save review. Check browser storage."); }
        }} />
      )}
      {limit < watches.length && <button className={button} onClick={() => setLimit(limit + 6)}>Show more watches ({watches.length - limit} left)</button>}
      {!!bookmarks.length && (
        <section>
          <h2 className="font-serif text-3xl">Saved analyses &amp; references</h2>
          {bookmarks.map((view) => <Entry key={view.href} view={view} />)}
        </section>
      )}
    </div>
  );
}
