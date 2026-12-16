"use client";

import { preferredLanguage, rememberLanguage } from "@/lib/codePreference";

import { useEffect, useState } from "react";
import { Copy, Check } from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import { tabLogos } from "@/lib/logos";

type Example = { label: string; code: string; html: string; note: string };

export function Starter({ examples }: { examples: Example[] }) {
  const [selected, setSelected] = useState(0);
  const [copied, setCopied] = useState(false);
  const example = examples[selected];
  useEffect(() => {
    const lang = preferredLanguage();
    const index = examples.findIndex(example => example.label === lang);
    if (index >= 0) setSelected(index);
  }, [examples]);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 1600);
    return () => clearTimeout(timer);
  }, [copied]);

  function choose(index: number) {
    setSelected(index);
    setCopied(false);
    rememberLanguage(examples[index].label);
  }

  return (
    <div className="starter">
      <div className="starter-tabs" role="tablist" aria-label="Setup method">
        {examples.map(({ label }, index) => {
          return (
            <button key={label} role="tab" id={`method-${index}`} aria-selected={index === selected}
              aria-controls="setup-panel" tabIndex={index === selected ? 0 : -1}
              onClick={() => choose(index)}
              onKeyDown={(event) => {
                if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
                event.preventDefault();
                const count = examples.length;
                const next = event.key === "Home" ? 0 : event.key === "End" ? count - 1 :
                  (index + (event.key === "ArrowRight" ? 1 : -1) + count) % count;
                choose(next);
                document.getElementById(`method-${next}`)?.focus();
              }}>
              <BrandLogo file={tabLogos[label]} /><span>{label}</span>
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id="setup-panel" aria-labelledby={`method-${selected}`}>
        <div className="starter-note" dangerouslySetInnerHTML={{ __html: example.note }} />
        <div className="starter-code">
          <div dangerouslySetInnerHTML={{ __html: example.html }} />
          <button aria-label="Copy code" onClick={async () => {
            await navigator.clipboard.writeText(example.code);
            setCopied(true);
          }}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
            <span aria-live="polite">{copied ? "Copied" : "Copy"}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
