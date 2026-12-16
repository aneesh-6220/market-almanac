import Link from "next/link";

export function StudioLink({
  country,
  food,
  id,
  type,
  window,
}: {
  country: string;
  food?: string;
  id?: string;
  type?: string;
  window?: { start: string; end: string };
}) {
  if (!["Rice (imported)", "Maize"].includes(food ?? "")) return null;
  const query = new URLSearchParams({ countries: country, food: food! });
  if (id) {
    query.set("ids", id);
    query.set("minimum", "24");
  }
  if (type) query.set("type", type);
  if (window) {
    query.set("start", window.start.slice(0, 7));
    query.set("end", window.end.slice(0, 7));
  }
  return (
    <Link
      prefetch={false}
      className="text-sm text-rain underline underline-offset-4"
      href={"/workbench/studio?" + query}
    >
      Open in Research Studio
    </Link>
  );
}
