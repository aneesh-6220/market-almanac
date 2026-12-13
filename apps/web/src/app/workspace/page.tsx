import type { Metadata } from "next";

import { PageHeader } from "@/components/ui";

import { WorkspaceClient } from "./workspace-client";

export const metadata: Metadata = {
  title: "Workspace",
  description: "Review watched markets, reopen research questions and transfer saved views between browsers.",
  robots: { index: false },
};

export default function Page() {
  return (
    <>
      <PageHeader title="Workspace" lede="Review your watchlist and return to saved analyses. Views reopen with their filters. Export a report to keep a fixed copy of the evidence." />
      <WorkspaceClient />
    </>
  );
}
