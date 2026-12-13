import Link from "next/link";

import { Panel, Stat } from "@/components/ui";
import { count, dec, rate } from "@/lib/benchmark";
import { month } from "@/lib/format";

import anomaly from "../../../public/benchmark/anomaly.json";
import prospective from "../../../public/benchmark/prospective.json";
import { EXAMPLE } from "../investigate/example";
import { ResultsTable } from "./tables";

const method = (id: string) => anomaly.methods.find((m) => m.id === id)?.label ?? id;

export function Screening() {
  const { historical: example } = anomaly;
  const panel = example.niger_panel;
  return (
    <Panel id="anomaly" title="Do the screens spot the same price jumps?"
      note={`${anomaly.version} · Monthly nominal prices · Upward scores ≥ ${anomaly.threshold}`}
      actions={<a href="/benchmark/anomaly.json" download className="text-sm text-rain underline">Screening data</a>}>
      <div className="my-5 grid gap-4 md:grid-cols-3">
        {anomaly.methods.map((m) => (
          <div key={m.id} className="border-l-2 border-grain pl-3 text-sm">
            <h3 className="font-medium">{m.label}</h3>
            <p className="mt-1 text-ink-2">{m.definition}</p>
          </div>
        ))}
      </div>
      <p className="mb-4 text-sm text-ink-2">
        Each regime has {anomaly.trials} paired simulations. We add a 30% jump to one path and leave its twin unchanged.
        Both rates use pairs all methods could score at onset. Withheld counts are specific to each screen.
        The prior break is a 40% jump six months earlier, so control flags can reflect a previous shock.
      </p>
      <ResultsTable title="Synthetic onset detection" columns={["Regime", "Screen", "Matched pairs", "Jump flagged", "Control flagged", "Withheld"]}>
        {anomaly.synthetic.map((r) => (
          <tr key={r.regime + r.method}>
            <th scope="row">{r.regime}</th><td>{method(r.method)}</td><td>{count(r.common)}</td>
            <td>{rate(r.detected, r.common)}</td><td>{rate(r.false_alarms, r.common)}</td><td>{count(r.withheld)}</td>
          </tr>
        ))}
      </ResultsTable>
      <h3 className="mt-5 font-medium">Historical agreement in Niger</h3>
      <p className="mt-2 text-sm text-ink-2">
        Across {panel.series} retail imported rice series in XOF per kg, the screens could jointly assess {count(panel.common)} of {count(panel.months)} series-months
        from {month(example.start)} to {month(example.end)}. All agreed on {panel.unanimous}, including {panel.all_flag} unanimous flags.
        Real price histories lack verified labels. Agreement alone cannot measure accuracy or hardship.
      </p>
      <p className="mt-2 text-sm text-ink-2">
        In the <Link className="text-rain underline" prefetch={false} href={EXAMPLE.href}>Maradi imported rice example</Link>,
        selected after an alert, the screens agreed in {example.unanimous} of {example.common} assessable months.
        The investigator groups monthly MAD triggers into episodes. The other screens adapt published approaches
        and do not reproduce official FAO or WFP indicators.
      </p>
    </Panel>
  );
}

type Registry = {
  issued: number; matured: number; pending: number; missing: number; revised: number;
  matured_months: number; minimum_months: number;
  performance: Record<string, number> | null;
  forecasts: {
    id: string; country: string; series_id: string; currency: string; unit: string;
    origin: string; target: string; median3: number; no_change: number; seasonal: number; status: string;
  }[];
};

export function Prospective({ data = prospective }: { data?: Registry }) {
  return (
    <Panel id="prospective" title="Prospective forecast register"
      note="Separate from the historical study. Forecasts must be recorded before the target month."
      actions={<a href="/benchmark/prospective.json" download className="text-sm text-rain underline">Register JSON</a>}>
      <div className="my-5 grid grid-cols-2 gap-3 sm:grid-cols-5">
        <Stat label="Issued" value={count(data.issued)} />
        <Stat label="Pending" value={count(data.pending)} />
        <Stat label="Matured" value={count(data.matured)} />
        <Stat label="Missing" value={count(data.missing)} />
        <Stat label="Revised" value={count(data.revised)} />
      </div>
      <p className="mb-2 text-sm text-ink-2">
        This separate pilot follows imported rice in Niger. Prices through two months before issuance predict the next month.
        The first qualifying observed price determines the score. Revised cases are included in matured counts.{" "}
        <a className="text-rain underline" href="https://github.com/aneesh-6220/market-almanac/tree/main/docs/benchmark/ledger">Inspect the original records</a>.
      </p>
      {data.forecasts.some((r) => r.target === "2027-01" && r.country === "NER") && (
        <p className="mb-2 text-sm text-ink-2">
          The <a className="text-rain underline" href="https://github.com/aneesh-6220/market-almanac/blob/b8b7f1c938dabd0d380c93ba178a6c9a87e0beae/docs/benchmark/ledger/00000001.json">first issue</a>
          {" "}records 12 December 2026 at 23:25:31 UTC and input snapshot <code className="break-all">20261118T020240_33e3d9</code>.
          January 2027 is one month after the December origin and three months after the October price cutoff.
          The three markets cannot represent Niger. The ledger preserves later target revisions separately.
        </p>
      )}
      {data.performance && data.matured_months >= data.minimum_months ? (
        <p className="text-sm">Mean absolute log error, weighting each month equally, across {data.matured_months} target months.
          {" "}Three-month median {dec(data.performance.median3)}, no change {dec(data.performance.no_change)},
          seasonal naïve {dec(data.performance.seasonal)}.</p>
      ) : (
        <p className="text-sm text-ink-2">
          {data.issued === 0 && "No forecasts have been published yet. "}
          Scores are withheld until {data.minimum_months} distinct target months have matured. Currently {data.matured_months} qualify.
        </p>
      )}
      {data.forecasts.length > 0 && (
        <div className="mt-4">
          <ResultsTable title="Issued forecasts" columns={["Series", "Origin", "Target", "Unit", "Median (3)", "No change", "Seasonal", "Status"]}>
            {data.forecasts.slice(0, 20).map((r) => (
              <tr key={r.id}><th scope="row">{r.country} · <Link className="underline" href={`/market?series=${r.series_id}`}>{r.series_id}</Link></th><td>{r.origin}</td><td>{r.target}</td>
                <td>{r.currency}/{r.unit}</td><td>{r.median3}</td><td>{r.no_change}</td><td>{r.seasonal}</td><td>{r.status}</td>
              </tr>
            ))}
          </ResultsTable>
          {data.forecasts.length > 20 && <p className="mt-2 text-sm text-ink-2">First 20 shown. Download the register for all records.</p>}
        </div>
      )}
    </Panel>
  );
}
