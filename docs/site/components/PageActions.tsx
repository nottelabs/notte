"use client";

import { preferredLanguage } from "@/lib/codePreference";

import { useState } from "react";
import { BrandLogo } from "./BrandLogo";
import { Copy, Check, FileText } from "lucide-react";

export function PageActions({ mdUrl, agentPrompt }: { mdUrl: string; agentPrompt: string }) {
  const [done, setDone] = useState<string | null>(null);
  const flash = (k: string) => {
    setDone(k);
    setTimeout(() => setDone(null), 1400);
  };

  const copyMd = async () => {
    const lang = preferredLanguage(mdUrl.startsWith("/docs/reference/api"));
    const res = await fetch(lang ? `${mdUrl}?lang=${encodeURIComponent(lang.toLowerCase())}` : mdUrl);
    await navigator.clipboard.writeText(await res.text());
    flash("md");
  };
  const copyPrompt = async () => {
    await navigator.clipboard.writeText(agentPrompt);
    flash("agent");
  };

  return (
    <div className="page-actions">
      <button onClick={copyMd} aria-label="Copy as Markdown">
        {done === "md" ? <Check size={14} aria-hidden /> : <Copy size={14} aria-hidden />}
        {done === "md" ? "Copied" : <span>Copy<span className="md-label"> as Markdown</span></span>}
      </button>
      <a href={mdUrl} aria-label="View as Markdown" target="_blank" rel="noreferrer">
        <FileText size={14} aria-hidden />
        <span>View<span className="md-label"> as Markdown</span></span>
      </a>
      {mdUrl !== "/docs/get-started/agent-setup.md" && <button onClick={copyPrompt} title={agentPrompt}>
        {done === "agent" ? <Check size={14} aria-hidden /> : <BrandLogo file="agents" />}
        {done === "agent" ? "Prompt copied" : "Set up agent"}
      </button>}
    </div>
  );
}
