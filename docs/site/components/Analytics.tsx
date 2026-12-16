"use client";

import { useEffect } from "react";

import { CONSENT_COOKIE, POSTHOG_INGEST_PATH, POSTHOG_UI_HOST } from "@/lib/posthog";

const posthogKey = process.env.NEXT_PUBLIC_POSTHOG_KEY;

// Only when the proxy said this visitor's country needs no consent banner.
function mayTrack() {
  return document.cookie.split("; ").includes(`${CONSENT_COOKIE}=false`);
}

function pageLoaded() {
  if (document.readyState === "complete") return Promise.resolve();
  return new Promise<void>(resolve => window.addEventListener("load", () => resolve(), { once: true }));
}

// posthog-js is fetched after the page's load event, so it never holds up the
// page. It records the first pageview and every client-side navigation itself.
export default function Analytics() {
  useEffect(() => {
    const key = posthogKey;
    if (!key || !mayTrack()) return;
    pageLoaded()
      .then(() => import("posthog-js"))
      .then(({ default: posthog }) => {
        posthog.init(key, {
          api_host: POSTHOG_INGEST_PATH,
          ui_host: POSTHOG_UI_HOST,
          capture_pageview: "history_change",
        });
      })
      .catch(() => undefined);
  }, []);
  return null;
}
