import type { Metadata } from "next";

import { ButtonLink, PageHeader } from "@/components/ui";

import data from "../../../../public/benchmark/summary.json";
import { StudyBuilder } from "./study-builder";

export const metadata: Metadata = { title: "Benchmark workbench" };

export default function Page() {
  return (
    <>
      <PageHeader title="Benchmark workbench"
        lede={`Design a local run of benchmark ${data.version}. These choices use the archived study population. Subset analyses are exploratory.`}>
        <ButtonLink href="/benchmark" variant="quiet">View benchmark results</ButtonLink>
      </PageHeader>
      <StudyBuilder data={data} />
    </>
  );
}
