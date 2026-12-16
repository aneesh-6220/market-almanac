import { z } from "zod";

const paths = new Set([
  "/monitor", "/explorer", "/market", "/investigate", "/compare", "/atlas", "/studies",
  "/benchmark", "/workbench", "/workbench/benchmark", "/workbench/studio", "/forecasts", "/forecastability", "/lab",
  "/methodology", "/data",
]);

// Match the raw path first. Never resolve a relative path, encoded traversal or scheme from an import.
const hrefSchema = z.string().max(4096).refine((href) =>
  paths.has(href.split(/[?#]/, 1)[0]) && !/[\s\\]/u.test(href) && !/\p{Cc}/u.test(href)
).transform((href) => {
  const url = new URL(href, "https://workspace.invalid");
  url.searchParams.sort();
  return url.pathname + url.search + url.hash;
}).refine((href) => {
  const params = new URL(href, "https://workspace.invalid").searchParams;
  return href.length <= 4096 && params.size === new Set(params.keys()).size;
});

const viewSchema = z.strictObject({
  title: z.string().trim().min(1).max(300),
  href: hrefSchema,
  question: z.string().max(2000).optional(),
  reviewed: z.string().min(1).max(160).optional(),
});

export const schema = "market-almanac-workspace-1";
export const maxBytes = 512 * 1024;
export const maxViews = 50;
const workspaceSchema = z.strictObject({
  schema: z.literal(schema),
  views: z.array(viewSchema).max(maxViews),
}).refine(({ views }) => new Set(views.map((v) => v.href)).size === views.length);

export type View = z.infer<typeof viewSchema>;
export type Workspace = z.infer<typeof workspaceSchema>;

export function viewKey(href: string) {
  return hrefSchema.safeParse(href).data;
}

export function parseWorkspace(text: string): Workspace {
  if (new TextEncoder().encode(text).length > maxBytes) throw new Error("Workspace file exceeds 512 KiB.");
  try {
    return workspaceSchema.parse(JSON.parse(text));
  } catch {
    throw new Error("Invalid workspace. Use a version 1 export with unique Market Almanac views.");
  }
}

export function readWorkspace(): Workspace {
  const text = localStorage.getItem(schema);
  return text === null ? { schema, views: [] } : parseWorkspace(text);
}

// Read at the time of the action, including after asynchronous file import. Never replace an unreadable workspace.
function change(update: (views: View[]) => View[]) {
  const views = update(readWorkspace().views);
  if (views.length > maxViews) throw new Error("Remove a saved view first. A workspace holds up to 50 views.");
  const next = parseWorkspace(JSON.stringify({ schema, views }));
  localStorage.setItem(schema, JSON.stringify(next));
  window.dispatchEvent(new Event(schema));
}

export function saveView(view: View) {
  const next = viewSchema.parse(view);
  change((views) => [next, ...views.filter((v) => v.href !== next.href)]);
}

export function removeView(href: string) {
  change((views) => views.filter((v) => v.href !== href));
}

export function reviewView(href: string, reviewed: string) {
  change((views) => views.map((v) => v.href === href ? { ...v, reviewed } : v));
}

export function importWorkspace(text: string) {
  const incoming = parseWorkspace(text);
  let added = 0;
  change((views) => {
    const existing = new Set(views.map((v) => v.href));
    const additions = incoming.views.filter((v) => !existing.has(v.href));
    added = additions.length;
    return [...additions, ...views];
  });
  return added;
}
