import { resolve } from "node:path";

/** @type {import('next').NextConfig} */
const nextConfig = {
  devIndicators: false,
  outputFileTracingRoot: resolve(import.meta.dirname, "..", ".."),
  turbopack: { root: resolve(import.meta.dirname, "..", "..") },
  outputFileTracingIncludes: { "/**": ["./content/**/*"] },
  images: { qualities: [75, 90] },
  // posthog-js posts to paths that end in a slash (/ingest/e/), which the
  // proxy forwards to PostHog (lib/posthog.ts). Next's own trailing-slash
  // redirect would answer them first, so it is off and the redirect below
  // keeps it for every other path.
  skipTrailingSlashRedirect: true,
  async redirects() {
    return [{ source: "/:path((?!ingest/).+)/", destination: "/:path", permanent: true }];
  },
  async rewrites() {
    return [
      { source: "/llms-full.txt", destination: "/docs/llms-full.txt" },
    ];
  },
  async headers() {
    return process.env.VERCEL_ENV === "preview"
      ? [{ source: "/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex" }] }]
      : [];
  },
};
export default nextConfig;
