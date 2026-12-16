import type { Metadata } from "next";
import Link from "next/link";

import { ButtonLink, PageHeader, Panel, Stat } from "@/components/ui";
import { count, dec, labels, rate, signed } from "@/lib/benchmark";
import { month } from "@/lib/format";

import simulation from "../../../public/benchmark/simulation.json";
import data from "../../../public/benchmark/summary.json";
import { Prospective, Screening } from "./monitoring";
import { Groups, ResultsTable } from "./tables";

const revision = process.env.VERCEL_GIT_COMMIT_SHA;
export const metadata: Metadata = {
  other: revision && /^[0-9a-f]{40}$/.test(revision) ? { "market-almanac-revision": revision } : {},
  title: "Food price benchmark",
  description: "Compare one-month retail food price forecasts on shared observations, inspect exclusions and download replication files.",
};

const falsePositiveRates = simulation.filter((s) => !s.shift_sd).map((s) => s.rejection_rate * 100);

function Contrasts() {
  const span = Math.max(1e-8, ...data.contrasts.flatMap((r) => [Math.abs(r.low), Math.abs(r.high), Math.abs(r.delta)]));
  const x = (v: number) => 50 + 46 * v / span;
  return (
    <figure aria-label="Paired differences in mean absolute log error">
      <div className="flex justify-between text-xs text-ink-2 md:ml-44 md:mr-60">
        <span>Lower error with CPI</span><span>Lower error without CPI</span>
      </div>
      {data.contrasts.map((r) => (
        <div key={r.baseline} className="mt-2 grid items-center border-t border-line pt-2 text-sm md:grid-cols-[11rem_minmax(0,1fr)_15rem]">
          <div className="font-medium">vs. {labels[r.baseline] ?? r.baseline}</div>
          <div className="relative h-10" aria-hidden>
            <div className="absolute inset-y-0 left-1/2 w-px bg-ink-3" />
            <div className="absolute top-1/2 h-1.5 -translate-y-1/2 rounded bg-rain/40"
              style={{ left: `${x(r.low)}%`, width: `${x(r.high) - x(r.low)}%` }} />
            <div className="absolute top-1/2 size-3 -translate-1/2 rounded-full border border-surface bg-rain"
              style={{ left: `${x(r.delta)}%` }} />
          </div>
          <p className="tabular-nums md:text-right">
            <strong className="font-medium">{signed(r.delta)}</strong>{" "}
            <span className="text-ink-2">[{signed(r.low)}, {signed(r.high)}]</span>
          </p>
        </div>
      ))}
      <figcaption className="mt-4 text-sm text-ink-2">
        Each dot shows the mean absolute log error of history plus headline CPI minus the baseline error.
        Zero means a tie. The bars show descriptive 95% intervals from resampling six-month blocks jointly
        across markets. An interval spanning zero is compatible with an advantage in either direction.
        The short calendar limits precision. These intervals are separate for each comparison.
      </figcaption>
    </figure>
  );
}

function ForecastResults() {
  return (
    <Panel title="Performance on the common sample" id="performance"
      note="All errors use log prices. Lower mean absolute error (MAE) and root mean squared error (RMSE) are better.">
      <ResultsTable title="Method comparisons" columns={["Method", "MAE", "RMSE", "Bias", "Skill vs. no change"]}>
        {data.methods.map((m) => (
          <tr key={m.name} className={m.name === "economic" ? "bg-rain/10" : undefined}>
            <th scope="row">{labels[m.name] ?? m.name}</th>
            <td>{dec(m.mae)}</td><td>{dec(m.rmse)}</td><td>{signed(m.bias)}</td>
            <td>{rate(m.skill, 1)}</td>
          </tr>
        ))}
      </ResultsTable>
      <p className="mt-3 text-sm text-ink-2">
        Positive bias means overprediction. Skill is the percentage reduction in MAE relative to keeping the last price.
        Countries receive equal weight, then commodities within country, series within commodity and scored months within series.
      </p>
      <p className="mt-2 text-sm text-ink-2">
        A separate smoothed historical frequency forecast for a rise above 10% over two months
        had a Brier score of {dec(data.brier)}. This averages squared probability errors, with zero denoting a perfect score.
      </p>
      <details className="mt-4 text-sm text-ink-2">
        <summary className="cursor-pointer font-medium text-ink">What information was available?</summary>
        <p className="mt-2">
          At the end of month t we predict t + 1. Local prices and international prices run through t − 1.
          Headline CPI, the consumer price index, runs through t − 2. Its three-month log change uses a consistent base.
          The delayed control shifts CPI back another year.
          International inputs track the three-month USD log change for Thai 5% rice or US maize.
          The peer input uses the median one-month change at other eligible domestic markets
          quoting the same commodity and currency. When no peer is available this input is zero.
        </p>
        <p className="mt-2">
          The history model uses ridge regression on recent one- and three-month price changes and a seasonal cycle.
          All regression variants share a penalty chosen using earlier price-history forecasts with observed outcomes.
          The median uses the last three available prices. Smoothing uses the last twelve available log prices.
          Seasonal naïve uses the same month last year. Drift projects the previous annual trend forward two months.
        </p>
        <p className="mt-2">
          These release lags are assumptions applied to revised archives. Predictive differences cannot establish
          causal pass-through from inflation, other markets or international prices.
        </p>
      </details>
    </Panel>
  );
}

function Diagnostics() {
  const r = data.robustness;
  const range = (values: Record<string, number>) => {
    const v = Object.values(values);
    return `${signed(Math.min(...v))} to ${signed(Math.max(...v))}`;
  };
  return (
    <details className="mt-4 text-sm">
      <summary className="cursor-pointer font-medium">How sensitive is the CPI comparison?</summary>
      <p className="my-3 text-ink-2">
        Negative differences favor adding CPI to price history. Each check changes one aspect of the comparison.
        Omitting a group changes its weight without refitting the models. Fixed penalties use matched forecasts within each pair.
      </p>
      <ResultsTable title="Sensitivity of the CPI comparison" columns={["Check", "Difference in MAE"]}>
        <tr><th scope="row">Omit one country at a time</th><td>{range(r.omit_country)}</td></tr>
        <tr><th scope="row">Omit one target month at a time</th><td>{range(r.omit_month)}</td></tr>
        <tr><th scope="row">Weight every observation equally</th><td>{signed(r.equal_rows)}</td></tr>
        <tr><th scope="row">Cap absolute loss at 0.2</th><td>{signed(r.capped)}</td></tr>
        <tr><th scope="row">Delay CPI by another month</th><td>{signed(r.later_cpi.delta)}</td></tr>
        {Object.entries(r.penalties).map(([k, v]) => (
          <tr key={k}><th scope="row">Fix ridge penalty at {k}</th><td>{signed(v.delta)}</td></tr>
        ))}
      </ResultsTable>
      <p className="mt-3 text-ink-2">
        The largest individual contribution was {signed(r.largest.contribution)} log units
        ({r.largest.series_id}, {month(r.largest.target)}). The main estimate retains this observation.
      </p>
    </details>
  );
}

function Coverage() {
  return (
    <Panel id="coverage" title="From inventory to evaluation"
      note={`${count(data.observations)} observations · ${count(data.series)} series across ${data.inventory.length} countries`}
      actions={<a href="/benchmark/eligibility.csv" download className="text-sm text-rain underline">Eligibility CSV</a>}>
      <div className="my-5 grid grid-cols-2 gap-4 md:grid-cols-5">
        <Stat label="Scheduled" value={count(data.scheduled)} />
        {(["scored", "missing", "withheld", "failed"] as const).map((k) => (
          <Stat key={k} label={k[0].toUpperCase() + k.slice(1)} value={count(data[k])} hint={rate(data[k], data.scheduled)} />
        ))}
      </div>
      <p className="mb-3 text-sm text-ink-2">
        We screened retail maize and imported rice priced per kilogram. Eligibility requires a stable series identity,
        currency checks, at least 48 valid monthly prices and 48 complete three-month CPI changes before evaluation.
        The <a href="/benchmark/roster.csv" download className="text-rain underline">series roster</a> lists decisions for all in-scope histories.
      </p>
      <p className="mb-3 text-sm text-ink-2">
        {count(data.series - data.eligible)} inventory series fell outside the study population.
        A missing target cannot be scored. Withholding reflects {count(data.reasons.local_gap)} local data gaps,
        {" "}{count(data.reasons.external_gap)} external data gaps and {count(data.reasons.insufficient_fit)} cases with too little training data.
        {count(data.scored_series)} series in {data.scored_countries} countries contributed scores. A dash indicates an unavailable estimate.
      </p>
      <details className="mb-5">
        <summary className="cursor-pointer text-sm font-medium">All countries, including those with no eligible series</summary>
        <div className="mt-3 max-h-80 overflow-auto">
          <ResultsTable title="Country eligibility" columns={["Country", "Observations", "Series", "Eligible", "Excluded"]}>
            {data.inventory.map((r) => (
              <tr key={r.country}>
                <th scope="row">{r.country}</th>
                <td>{count(r.observations)}</td><td>{count(r.series)}</td>
                <td>{count(r.eligible)}</td><td>{count(r.series - r.eligible)}</td>
              </tr>
            ))}
          </ResultsTable>
        </div>
      </details>
      <h3 className="font-medium">Mean absolute log error by country and food</h3>
      <p className="mt-1 text-sm text-ink-2">Filters change this table only. Small samples can give unstable comparisons.</p>
      <Groups groups={data.groups} />
    </Panel>
  );
}

function Files() {
  return (
    <Panel title="Reproduce the study" id="files" note="Download the files, check the manifest and rerun the benchmark locally.">
      <div className="flex flex-wrap items-center gap-4 text-sm">
        <a className="rounded bg-ink px-4 py-2 font-medium text-bg" href="/benchmark/study.zip" download>Replication package</a>
        {["manifest.json", "task.json", "summary.json", "simulation.json", "predictions.csv.gz", "eligibility.csv", "roster.csv", "NOTICE.txt"].map((file) => (
          <a key={file} href={`/benchmark/${file}`} download className="text-rain underline">{file}</a>
        ))}
      </div>
      <p className="mt-4 text-sm text-ink-2">
        Adapted from WFP Global Food Prices via HDX HAPI (CC BY-IGO), IMF CPI and World Bank Pink Sheet.
        Source terms apply separately. No provider endorsement.{" "}
        Follow the <a className="text-rain underline" href="https://github.com/aneesh-6220/market-almanac/blob/main/docs/benchmark/README.md">setup instructions</a>
        {" "}for the pinned inputs. To evaluate a subset, export <code>study.json</code> from the{" "}
        <Link href="/workbench/benchmark" className="text-rain underline">research workbench</Link> and run from the project root.
      </p>
      <pre className="code-block mt-3">uv run python -m market_almanac.benchmark run --spec study.json --out dist/custom</pre>
    </Panel>
  );
}

export default function Page() {
  return (
    <>
      <PageHeader title="Food price benchmark"
        lede="Does headline inflation improve one-month retail price forecasts beyond price history or simply carrying the last price forward?">
        <ButtonLink variant="quiet" href="/workbench/studio">Research Studio</ButtonLink>
        <ButtonLink href="/workbench/benchmark">Design a benchmark run</ButtonLink>
      </PageHeader>
      <div className="mb-6 flex flex-wrap justify-between gap-3 text-sm">
        <strong className="font-medium">Version {data.version} · Exploratory historical evaluation</strong>
        <nav className="flex flex-wrap gap-x-4 gap-y-2 text-rain underline" aria-label="Benchmark sections">
          <a href="#performance">Methods</a><a href="#coverage">Coverage</a><a href="#anomaly">Anomaly screens</a>
          <a href="#prospective">Prospective register</a><a href="#files">Downloads</a>
        </nav>
      </div>
      <div className="space-y-6">
        <Panel title="How much did forecast error change?"
          note={`${month(data.start)} – ${month(data.end)} · ${count(data.eligible)} eligible series in ${data.eligible_countries} countries · ${count(data.scored)} scored forecasts per method`}>
          <p className="mb-4 border-l-2 border-grain pl-3 text-ink">
            <strong className="font-medium">No established gain from adding CPI.</strong> The model made slightly larger errors
            than price history alone and slightly smaller errors than no change.
          </p>
          <Contrasts />
          <p className="mt-3 text-sm text-ink-2">
            Past development used these archives. Under simulated equal performance, the nominal 5% test
            rejected {Math.min(...falsePositiveRates).toFixed(1)}% to {Math.max(...falsePositiveRates).toFixed(1)}% of the time.
            Treat the intervals as descriptive only. The study makes no significance claim.
          </p>
          <Diagnostics />
        </Panel>
        <ForecastResults />
        <Coverage />
        <Screening />
        <Prospective />
        <Files />
      </div>
    </>
  );
}
