import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return ["", "monitor", "explorer", "investigate", "atlas", "benchmark", "workbench", "forecastability", "studies", "lab", "data", "methodology", "about"]
    .map(path => ({url: "https://market-almanac-app.vercel.app/" + path}));
}
