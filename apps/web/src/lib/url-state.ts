"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useMemo, useSyncExternalStore } from "react";

/** Analysis state lives in the URL so every view is shareable. */
type Patch = Record<string, string | null | undefined>;

function patched(params: URLSearchParams, patch: Patch) {
  const next = new URLSearchParams(params);
  for (const [key, value] of Object.entries(patch)) {
    if (value) next.set(key, value);
    else next.delete(key);
  }
  return next.toString();
}

export function useUrlState() {
  const sp = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const get = useCallback((k: string) => sp.get(k) ?? "", [sp]);
  const set = useCallback(
    (patch: Patch) => {
      router.replace(`${path}?${patched(sp, patch)}`, { scroll: false });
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
  const path = usePathname();
  const search = useSyncExternalStore(
    subscribe,
    () => (window.location.pathname === path ? window.location.search : route.toString()),
    () => route.toString(),
  );
  return useMemo(() => new URLSearchParams(search), [search]);
}

export function updateQuery(href: string, push = false) {
  if (push) window.history.pushState(null, "", href);
  else window.history.replaceState(null, "", href);
  window.dispatchEvent(new Event(changed));
}

// Client-only filters must clear the previous query's links in the same event.
export function useFilterState() {
  const params = useImmediateParams();
  const path = usePathname();
  const query = params.toString();
  const href = query ? path + "?" + query : path;
  const get = (key: string) => params.get(key) ?? "";
  const set = (patch: Patch) => updateQuery(path + "?" + patched(params, patch));
  return { get, set, href };
}
