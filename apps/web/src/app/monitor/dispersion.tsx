import Link from "next/link";
import { month } from "@/lib/format";
import { comparableGroups, type Monitor, type Row } from "@/lib/monitor";

export function Dispersion({ current, data }: { current: Row[]; data: Monitor }) {
  const groups = comparableGroups(current);
  if (!groups.length)
    return (
      <p className="my-3 text-sm text-ink-2">
        Price ranges withheld. This month needs at least three distinct markets with matching price definitions.
      </p>
    );
  return (
    <section className="border-b border-line py-4 text-sm" aria-label="Comparable price ranges">
      <h3 className="font-medium">Market price ranges · {month(current[0].period)}</h3>
      <p className="my-2 text-ink-2">
        Up to six largest matched groups in this selection, with at least three markets each. Each market counts once. Select the
        extremes to compare their histories.
      </p>
      <ul className="divide-y divide-line">
        {groups.map(({ low: r, high, median, count, paired }) => (
          <li key={r.series} className="grid items-center gap-1 py-2 md:grid-cols-[1.3fr_1fr_1fr] md:gap-4">
            <div>
              <Link
                className="font-medium text-rain underline"
                href={"/monitor?country=" + r.country + "&commodity=" + r.commodity}
              >
                {r.food} · {data.countries[r.country].name}
              </Link>
              <p className="text-xs text-ink-2">
                {r.type} · {r.flag} · {count} markets · {paired} with prior month
              </p>
            </div>
            <p>
              Median {Number(median.toPrecision(7))} {r.currency}/{r.unit}
            </p>
            <Link className="text-rain underline" prefetch={false} href={"/compare?s=" + r.series + "," + high.series}>
              {r.place} ({r.price}) to {high.place} ({high.price})
            </Link>
          </li>
        ))}
      </ul>
      <p className="mt-1 text-xs text-ink-2">
        Unweighted observed prices within the same country, commodity, price type, source flag, unit and currency. Local coverage
        varies.
      </p>
    </section>
  );
}
