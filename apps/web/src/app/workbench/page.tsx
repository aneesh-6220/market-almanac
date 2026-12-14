import type { Metadata } from "next";
import { Suspense } from "react";

import { ButtonLink, PageHeader } from "@/components/ui";

import { WorkbenchClient } from "./workbench-client";

export const metadata: Metadata = {
  title: "Research workbench",
  description:
    "Build and validate a versioned research specification, then run it reproducibly with the command-line tool.",
};

export default function Page() {
  return (
    <>
      <PageHeader
        title="Research workbench"
        lede="Choose a question and population. Validate the design, then download the YAML and use the commands below to preview eligible groups and run the study locally. The public server only validates your specification."
      >
        <ButtonLink href="/workbench/studio">Research Studio</ButtonLink>
        <ButtonLink variant="quiet" href="/workbench/benchmark">Design a benchmark run</ButtonLink>
      </PageHeader>
      <Suspense fallback={<p>Loading the study design…</p>}>
        <WorkbenchClient />
      </Suspense>
    </>
  );
}
