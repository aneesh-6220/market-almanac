"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useSyncExternalStore } from "react";

/** Analysis state lives in the URL so every view is shareable. */
export function useUrlState() {
  const sp = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const get = useCallback((k: string) => sp.get(k) ?? "", [sp]);
  const set = useCallback(
    (patch: Record<string, string | null | undefined>) => {
      const next = new URLSearchParams(sp.toString());
      for (const [k, v] of Object.entries(patch)) {
        if (v) next.set(k, v);
        else next.delete(k);
      }
      router.replace(`${path}?${next.toString()}`, { scroll: false });
    },
    [sp, router, path],
  );
  return { get, set };
}

// Next updates its search params in a transition. Controlled inputs must see the new
// selection before the next input event, even when React is still rendering that route.
const changed = "market-almanac:query";
function subscribe(notify: () => void) {
  window.addEventListener(changed, notify);
  window.addEventListener("popstate", notify);
  return () => {
    window.removeEventListener(changed, notify);
    window.removeEventListener("popstate", notify);
  };
}

export function useImmediateParams() {
  const route = useSearchParams();
  const search = useSyncExternalStore(subscribe, () => window.location.search, () => route.toString());
  return useMemo(() => new URLSearchParams(search), [search]);
}

export function updateQuery(href: string, push = false) {
  if (push) window.history.pushState(null, "", href);
  else window.history.replaceState(null, "", href);
  window.dispatchEvent(new Event(changed));
}
