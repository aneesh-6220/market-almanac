import Link from "next/link";
import { Suspense } from "react";
import { Loading, PageHeader } from "@/components/ui";
import { Studio } from "./studio";
import { Evidence } from "./evidence";

export const metadata = {
  title: "Research Studio",
  description:
    "Build a monthly panel, trace price transmission and compare geographic dispersion in archived food markets.",
};

export default function Page() {
  return (
    <>
      <Link className="mb-3 inline-block text-sm text-rain underline" href="/workbench">
        Research workbench
      </Link>
      <PageHeader
        title="Research Studio"
        lede="Build a monthly panel of imported rice or maize prices. Compare markets, trace international price movements and take the analysis offline."
      >
        <a href="#evidence" className="text-sm text-rain underline">
          Open a completed study ↓
        </a>
      </PageHeader>
      <Suspense fallback={<Loading label="Opening archived data" />}>
        <Studio />
      </Suspense>
      <Evidence />
    </>
  );
}
