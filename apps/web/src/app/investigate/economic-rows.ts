import type { EconomicAvailable, Indicator } from "@/lib/economic-context";
import type { Investigation } from "@/lib/investigation-api";

type Row = { key: string; label: string; detail?: string; yoy: number | null | undefined; peak: number | null | undefined; coverage?: Indicator["coverage"]; state: string; reason?: string | null; yoyReason?: string | null; peakReason?: string | null };

export function economicRows(d: Investigation, e: EconomicAvailable): Row[] {
  const price: Row = { key: "price", label: `Local price, nominal (${d.subject.currency} per ${d.subject.unit})`, yoy: e.price.yoy_pct, peak: e.price.baseline_to_peak_pct, state: "ok" };
  const ind = (key: string, i: Indicator, label: string, detail?: string): Row => ({
    key,
    label,
    detail,
    yoy: i.yoy_pct,
    peak: i.baseline_to_peak_pct,
    coverage: i.coverage,
    state: i.state,
    reason: i.reason ?? i.yoy_unavailable_reason,
    yoyReason: i.yoy_unavailable_reason,
    peakReason: i.baseline_to_peak_unavailable_reason,
  });
  const fxOk = e.exchange_rate.applicability === "applies";
  const out: Row[] = [
    price,
    ind("cpi", e.inflation.headline, "Consumer prices, all items (IMF)", "general inflation"),
    ind("food", e.inflation.food, "Consumer prices, food (IMF)", "food inflation"),
    fxOk
      ? ind("fx", e.exchange_rate.period_average, `Exchange rate, ${e.exchange_rate.price_currency} per US dollar (IMF)`, "a rise is a weaker local currency")
      : {
          key: "fx",
          label: "Exchange rate (IMF)",
          yoy: null,
          peak: null,
          state: e.exchange_rate.applicability,
          reason: `not applicable here: ${applicabilityText(e.exchange_rate.applicability)}`,
        },
  ];
  if (e.usd_price)
    out.push({ key: "usd", label: "Local price in US dollars (indicative)", detail: "at the official period-average rate", yoy: e.usd_price.yoy_pct, peak: e.usd_price.baseline_to_peak_pct, state: "ok" });
  for (const b of e.international.items) {
    out.push(ind(`b-${b.series_key}`, b, `${b.label}, US dollars (World Bank)`));
    if (b.local_currency?.yoy_pct != null)
      out.push({
        key: `bl-${b.series_key}`,
        label: `${b.label}, in ${d.subject.currency}`,
        detail: "dollar price × exchange rate",
        yoy: b.local_currency.yoy_pct,
        peak: b.local_currency.baseline_to_peak_pct,
        state: "ok",
      });
  }
  return out;
}

export const applicabilityText = (a: string): string =>
  ({
    price_in_usd: "the price is recorded in US dollars",
    dollarized: "the economy uses the US dollar",
    currency_mismatch: "the price currency differs from the national currency of the exchange-rate series",
    no_series: "no exchange-rate series is integrated for this country",
  })[a] ?? a.replaceAll("_", " ");
