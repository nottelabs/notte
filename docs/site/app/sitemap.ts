import { allPages, pageUrl, SITE } from "@/lib/content";
import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  return allPages().map(({ path }) => ({ url: SITE.origin + pageUrl(path) }));
}
