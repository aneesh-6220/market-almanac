import { signedPct } from "@/components/market-bits";
import { isAvailable, stateLabel } from "@/lib/economic-context";
import { toCsv } from "@/lib/format";
import { FLAG_LABEL, type Investigation, permalink, zText } from "@/lib/investigation-api";

import { economicRows } from "./economic-rows";

export const sections = { h: "Price history", p: "Comparable markets", e: "Economic context" };
export const defaultSections = Object.keys(sections).join("");
export type Chapter = { heading: string; lines: string[]; table?: { headers: string[]; rows: string[][] } };
export const title = (d: Investigation) => `${d.subject.commodity_name} in ${d.subject.market_name} · ${d.config.event}`;

// An anomaly can point down even as prices rise, or a month can lack a prior-year observation.
// Withhold legacy directional narratives and peer classifications in those cases.
export function directionalCaveat(d: Investigation) {
  const y = d.magnitude.event_yoy_pct;
  if (y == null) return "A 12-month comparison is unavailable. Check this month and the same month a year earlier.";
  if (!y) return "The nominal price was unchanged over 12 months.";
  if ((y > 0) !== (d.direction === "up")) return "The historical screen points in the opposite direction to the nominal change.";
  return null;
}

// Keep the question off URLs and the API. Reconstruct the report from a single validated response.
export function bulletin(d: Investigation, selection: string, peerId: string, question: string, origin: string, date: string) {
  const { subject: s, config: c, magnitude: m, observation_quality: q, unusualness: u, episode, peers, seasonality: season } = d;
  const raw = d.context.economic;
  const e = raw && isAvailable(raw) ? raw : null;
  const demo = s.country_iso3 === "XDM" || raw?.status === "demo_mode";
  const unit = `${s.currency}/${s.unit}`;
  const selected = /^[hpe]+$/.test(selection) ? [...defaultSections].filter((k) => selection.includes(k)).join("") : "";
  const caveat = directionalCaveat(d);
  const peer = !caveat && selected.includes("p") ? peers.rows.find((p) => p.series_id === peerId) : undefined;
  const link = permalink(origin, d) + "&report=" + (selected || "summary") + (peer ? "&peer=" + peer.series_id : "");
  const scope = `${demo ? "Synthetic demonstration · " : ""}${s.country_name} · ${s.price_type} · ${s.price_flag ?? "flag unspecified"} · ${unit} · ${c.window.start} to ${c.window.end}`;
  const chapters: Chapter[] = [{
    heading: `Nominal price in ${c.event}`,
    lines: [
      `${q.months_observed} of ${q.months_in_window} months observed. ${q.records_not_used} records excluded. Last observation in the series was ${s.last_period}.`,
      ...(caveat ? [caveat + " Directional comparisons are withheld."] : []),
      ...(episode?.flags ?? []).map((f) => FLAG_LABEL[f] ?? f),
      ...(q.flagged_records.length ? [`${q.flagged_records.length} records carry quality flags. Review individual flags in the JSON before drawing conclusions.`] : []),
      "Changes compare exact calendar months using 100 × (current / prior − 1). A dash means unavailable.",
    ],
    table: { headers: ["Price", "1 month", "12 months"], rows: [[m.event_price == null ? "—" : `${m.event_price} ${unit}`, signedPct(m.event_mom_pct), signedPct(m.event_yoy_pct)]] },
  }];
  if (selected.includes("h")) {
    chapters.push({
      heading: sections.h,
      lines: [
        u.status === "ok" && u.z != null
          ? `The 12-month change scored ${zText(u.z)} against ${u.n_reference} earlier changes through ${u.reference_ends}. Their median was ${signedPct(u.reference_median_yoy_pct)}.${u.stable === false ? " The short reference makes this estimate less stable." : ""}`
          : `Historical comparison withheld. ${u.text ?? u.reason ?? "Insufficient evidence."}`,
        ...(episode ? [
          `The ${episode.duration_months}-month screening episode ran from ${episode.start.slice(0, 7)} to ${episode.end.slice(0, 7)}, peaking in ${m.peak_month}.`,
          season.status === "ok"
            ? `From the month before onset to the peak, the typical seasonal change over ${season.years_used} earlier years was ${signedPct(season.expected_change_pct)}. The observed change was ${signedPct(season.observed_change_pct)}.`
            : `Seasonal comparison unavailable. ${season.reason ?? "Too few earlier observations."}`,
        ] : ["No screening episode covers the selected month."]),
        ...(season.method ? [season.method] : []),
        d.method.text,
      ],
    });
  }
  if (selected.includes("p")) {
    const x = peers.extent;
    const found = peers.n_available == null ? "Total candidate count unavailable." : `${peers.n_available} candidates found.`;
    const measured = x.n_with_change == null ? "" : `${x.n_with_change} with an annual change, `;
    const counts = `${found} ${x.n_peers} examined, ${measured}${x.n_assessable} assessable.`;
    chapters.push({
      heading: sections.p,
      lines: [
        `Matched on ${c.peers}. Comparison centres on ${m.peak_month}. ${counts}`,
        ...(caveat ? ["No same-direction classification is shown."] : x.n_assessable ? [`${x.n_elevated} of ${x.n_assessable} assessable peers also had unusual changes in the same direction (${x.class}).`, x.rule] : ["Insufficient evidence to classify geographic extent."]),
        ...(peer ? [`Selected peer ${peer.market_name} (${peer.series_id}) · ${peer.period?.slice(0, 7) ?? "month unavailable"} · 12-month change ${signedPct(peer.yoy_pct)} · ${peer.reason ?? "robust z " + zText(peer.z)}. This selection leaves the full denominator unchanged.`] : []),
      ],
    });
  }
  const indicators = selected.includes("e") && e ? economicRows(d, e) : [];
  if (selected.includes("e")) {
    chapters.push(!e ? { heading: sections.e, lines: [raw && !isAvailable(raw) ? raw.reason : "No economic evidence was supplied."] } : {
      heading: sections.e,
      table: {
        headers: ["Indicator", `12 months to ${e.window.event}`],
        rows: indicators.map((i) => [i.label, i.yoy == null ? (i.yoyReason ?? i.reason ?? (i.state === "ok" ? "—" : stateLabel(i.state))) : signedPct(i.yoy)]),
      },
      lines: [
        "The official period-average exchange rate may differ from rates paid locally. International prices can differ in grade, trading location and units.",
        ...(e.international.reason ? [e.international.reason] : e.international.limitations ?? []),
        ...(e.as_of ? [`Assumed available by ${e.as_of}. ${e.assumptions.note}.`] : []),
        ...e.warnings.map((w) => w.text),
      ],
    });
  }
  chapters.push({
    heading: "Limits and further evidence",
    lines: [
      "These observed markets do not represent a country. Screening flags establish neither causation nor food insecurity. Revisions can change historical comparisons.",
      ...d.evidence.gaps.slice(0, 3).map((gap) => `Check ${gap}.`),
    ],
  });
  const schema = "market-bulletin/1";
  const citations = demo ? ["Synthetic data for offline demonstration only."] : [
    ...d.sources.filter((source) => source.use === "all prices" || (indicators.length && !source.use.includes("weather")))
      .map((source) => `${source.name}. ${source.licence}. ${source.url}`),
    ...(indicators.length && e ? [...new Set(e.lineage.map((item) => item.attribution)), ...e.international.items.map((b) => b.definition?.sources ? `${b.label} · ${b.definition.sources}` : "")].filter(Boolean) : []),
  ];
  chapters.push({
    heading: "Sources and reproduction",
    lines: [
      ...citations,
      `${schema} · ${c.format} · ${c.method_version} · configuration ${d.config_id} · series ${c.series_id} · price snapshot ${c.snapshot_id}.`,
      e ? `${e.format} · context snapshot ${e.snapshot.snapshot_id} · context ID ${e.context_id}.` : "Context snapshot unavailable.",
      "The link checks installed snapshot IDs. Keep the JSON for the input evidence and your question. Shared links omit your question.",
    ],
  });
  return {
    schema, date, title: title(d), scope, question: question.trim() || `How did ${s.commodity_name} prices change in ${s.market_name} in ${c.event}?`,
    selected, peer: peer?.series_id ?? null, chapters, link,
    investigation: caveat ? {
      ...d, direction: null, question: null, evidence: null, peers: null, breadth: null, withheldReason: caveat,
    } : d,
    dataDictionary: "The investigation uses fractional changes (0.1 = 10%). Monthly signal scores use rolling references. The event score uses the history before onset.",
  };
}

type Bulletin = ReturnType<typeof bulletin>;

// Plain text, including user-written questions, must remain plain text when rendered as Markdown.
const escape = (s: string) => s.replace(/[\r\n]+/g, " ")
  .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
  .replace(/[\\`*[\]#|~]/g, "\\$&").replace(/^[-+_]/, "\\$&");
const row = (cols: string[]) => "| " + cols.map(escape).join(" | ") + " |";
export function markdown(b: Bulletin) {
  const blocks = [`# ${escape(b.title)}`, `Market Almanac · ${b.date} UTC · ${escape(b.scope)}`, escape(b.question)];
  for (const { heading, table, lines } of b.chapters) {
    blocks.push("## " + heading);
    if (table) blocks.push([row(table.headers), "| " + table.headers.map(() => "---").join(" | ") + " |", ...table.rows.map(row)].join("\n"));
    blocks.push(...lines.map(escape));
  }
  return [...blocks, `[Reopen report](${b.link})`].join("\n\n");
}

// This source table is specific to the plotted series. Protect text fields from spreadsheet formula interpretation.
export function pricesCsv(b: Bulletin) {
  const { config: c, subject: s, signals, context } = b.investigation;
  const economic = context.economic;
  const safe = (x: string) => /^\s*[-+=@]/.test(x) ? "'" + x : x;
  return toCsv(signals.map((r) => ({
    report: b.schema, date_utc: b.date, config_id: b.investigation.config_id, method: c.method_version,
    price_snapshot: c.snapshot_id, context_snapshot: economic && isAvailable(economic) ? economic.snapshot.snapshot_id : "",
    source: s.country_iso3 === "XDM" ? "Synthetic demonstration" : "WFP via HDX HAPI (CC BY-IGO)",
    series: c.series_id, country: s.country_iso3, market: safe(s.market_name), commodity: safe(s.commodity_name),
    price_type: safe(s.price_type), currency: safe(s.currency), unit: safe(s.unit), event: c.event,
    period: r.period, price: r.price, mom_fraction: r.mom_pct, yoy_fraction: r.yoy_pct, rolling_z: r.z,
    status: r.status, reason: safe(r.reason ?? ""),
  })));
}
