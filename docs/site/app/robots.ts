import { SITE } from "@/lib/content";
import type { MetadataRoute } from "next";

export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", allow: "/" }, sitemap: SITE.origin + "/sitemap.xml" };
}
