// PostHog analytics for the docs, set up like the landing site's
// (apps/front/notte-landing-v1/lib/posthog-proxy.ts and lib/cookie-consent.ts).
//
// The browser sends analytics to /ingest on this site and the proxy forwards
// it to PostHog, because ad blockers drop requests sent to PostHog's own
// domain. The forward drops this site's cookies and credentials.
export const POSTHOG_INGEST_PATH = "/ingest";
export const POSTHOG_UI_HOST = "https://us.posthog.com";

const POSTHOG_API_ORIGIN = "https://us.i.posthog.com";
const POSTHOG_ASSETS_ORIGIN = "https://us-assets.i.posthog.com";

// The docs have no cookie banner, so visitors from these countries (EU/EEA and
// UK, the landing site's list), or from an unknown one, are not tracked.
export const CONSENT_COOKIE = "needs-cookie-consent";
const CONSENT_COUNTRIES = new Set([
  "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR",
  "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL",
  "PL", "PT", "RO", "SK", "SI", "ES", "SE",
  "IS", "LI", "NO",
  "GB",
]);

export function needsConsent(country: string | null) {
  return !country || CONSENT_COUNTRIES.has(country);
}

export type PostHogProxyTarget = { url: URL; headers: Headers };

/** Where to forward a request under /ingest/, or null for any other request. */
export function posthogProxyTarget(requestUrl: string, requestHeaders: Headers): PostHogProxyTarget | null {
  const { pathname, search } = new URL(requestUrl);
  if (!pathname.startsWith(`${POSTHOG_INGEST_PATH}/`)) return null;
  const path = pathname.slice(POSTHOG_INGEST_PATH.length);
  const origin = path.startsWith("/static/") || path.startsWith("/array/")
    ? POSTHOG_ASSETS_ORIGIN
    : POSTHOG_API_ORIGIN;
  // Set on a URL that already has PostHog's origin: a path such as //other.host,
  // resolved as a reference, would replace the host.
  const url = new URL(origin);
  url.pathname = path;
  url.search = search;
  const headers = new Headers(requestHeaders);
  headers.delete("cookie");
  headers.delete("authorization");
  headers.set("host", url.host);
  return { url, headers };
}
