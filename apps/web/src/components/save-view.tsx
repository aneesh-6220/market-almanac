"use client";

import { Bookmark, Check } from "lucide-react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import { Suspense, useState, useSyncExternalStore } from "react";

import { parseWorkspace, saveView, schema, viewKey, type Workspace } from "@/lib/workspace";

function subscribe(notify: () => void) {
  window.addEventListener("storage", notify);
  window.addEventListener(schema, notify);
  return () => {
    window.removeEventListener("storage", notify);
    window.removeEventListener(schema, notify);
  };
}

// Share one parsed object across all Save buttons and keep its identity stable until storage changes.
let snapshot: { value: string | null; workspace: Workspace } | undefined;
function read() {
  try {
    const value = localStorage.getItem(schema);
    if (!snapshot || snapshot.value !== value) {
      snapshot = { value, workspace: value === null ? { schema, views: [] } : parseWorkspace(value) };
    }
    return snapshot.workspace;
  } catch {
    return false;
  }
}

export function useWorkspace() {
  return useSyncExternalStore(subscribe, read, () => null);
}

function useCurrentHref() {
  const path = usePathname();
  const query = useSearchParams().toString();
  return path + (query ? "?" + query : "");
}

export function useSavedQuestion() {
  const workspace = useWorkspace();
  const key = viewKey(useCurrentHref());
  return (workspace && workspace.views.find((v) => v.href === key)?.question) || "";
}

type Props = { title: string; question?: string; release?: string; href?: string };

function SaveButton({ title, question, release, href }: Props & { href: string }) {
  const [error, setError] = useState("");
  const workspace = useWorkspace();
  const key = viewKey(href);
  const existing = workspace ? workspace.views.find((v) => v.href === key) : undefined;
  const style = "inline-flex min-h-10 items-center gap-2 rounded border border-line bg-surface px-3 text-sm font-medium text-ink hover:bg-surface-2 print:hidden";
  if (existing && (question === undefined || question === existing.question)) {
    return <Link href="/workspace" title="Open workspace" className={style}><Check size={16} aria-hidden /> Saved</Link>;
  }

  function save() {
    if (!key || !workspace) return;
    try {
      saveView({ href: key, title, question, reviewed: existing?.reviewed ?? release });
      setError("");
    } catch (e) {
      setError(e instanceof Error && e.message.startsWith("Remove") ? e.message : "Could not save. Check browser storage and view length.");
    }
  }

  return (
    <span className="inline-flex flex-wrap items-center gap-2 print:hidden">
      <button type="button" className={style} onClick={save} disabled={!key || !workspace} title="Keep in this browser’s workspace">
        <Bookmark size={16} aria-hidden /> {existing ? "Update view" : "Save view"}
      </button>
      {(error || workspace === false || !key) && (
        <span role="alert" className="text-sm text-bad">
          {error || (!key ? "Unsupported view." : "Browser storage is blocked or invalid.")}
        </span>
      )}
    </span>
  );
}

function SaveCurrent(props: Props) {
  return <SaveButton {...props} href={useCurrentHref()} />;
}

export function SaveView(props: Props) {
  return props.href
    ? <SaveButton {...props} href={props.href} />
    : <Suspense><SaveCurrent {...props} /></Suspense>;
}
