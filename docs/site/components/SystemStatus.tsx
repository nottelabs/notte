"use client";

import { useEffect, useState } from "react";

const labels = new Map([
  ["operational", "Systems operational"],
  ["degraded", "Degraded performance"],
  ["downtime", "Service disruption"],
  ["maintenance", "Under maintenance"],
]);

export function SystemStatus() {
  const [state, setState] = useState("unknown");
  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      if (document.hidden) return;
      try {
        const response = await fetch("/api/status", { signal: controller.signal });
        const { state } = await response.json();
        setState(labels.has(state) ? state : "unknown");
      } catch {
        if (!controller.signal.aborted) setState("unknown");
      }
    }
    refresh();
    const timer = window.setInterval(refresh, 60_000);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      controller.abort();
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, []);

  return (
    <a className="system-status" data-state={state} href="https://status.notte.cc"
       title="Core APIs and Product websites" target="_blank" rel="noreferrer" aria-live="polite">
      {labels.get(state) ?? "System status"}
    </a>
  );
}
