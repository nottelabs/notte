"use client";

import { preferredLanguage, rememberLanguage } from "@/lib/codePreference";

import { logoProps, tabLogos } from "@/lib/logos";
import { useEffect } from "react";

const COPY = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>';
const CHECK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6 9 17l-5-5"/></svg>';

/** Turns server-rendered code groups into tabs (synced across the page) and adds copy buttons. */
export function DocEnhancer() {
  useEffect(() => {
    const root = document.querySelector(".article");
    if (!root) return;

    const groups = Array.from(root.querySelectorAll<HTMLElement>(".code-group"));
    const select = (lang: string, response?: HTMLElement) => {
      for (const g of groups) {
        if (response ? g !== response : g.classList.contains("response-group")) continue;
        const panes = Array.from(g.querySelectorAll<HTMLElement>(":scope > .code-block"));
        const has = panes.some((p) => p.dataset.tab === lang);
        if (!has && g.querySelector('[aria-selected="true"]')) continue;
        const pick = has ? lang : panes[0]?.dataset.tab;
        panes.forEach((p) => (p.hidden = p.dataset.tab !== pick));
        g.querySelectorAll<HTMLButtonElement>(".code-tabs button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.tab === pick)));
      }
    };

    for (const g of groups) {
      if (g.querySelector(".code-tabs")) continue;
      const bar = document.createElement("div");
      bar.className = "code-tabs";
      const response = g.classList.contains("response-group");
      bar.setAttribute("role", "tablist");
      bar.setAttribute("aria-label", response ? "Example response status" : "Code language");
      for (const p of Array.from(g.querySelectorAll<HTMLElement>(":scope > .code-block"))) {
        const b = document.createElement("button");
        const label = p.dataset.tab ?? "";
        const logo = tabLogos[label];
        if (logo === "agents") {
          const icons = document.createElement("span");
          icons.className = "agent-logos";
          for (const agent of ["Claude Code", "Codex", "Cursor"]) {
            icons.append(Object.assign(document.createElement("img"), logoProps(tabLogos[agent])));
          }
          b.append(icons);
        } else if (logo) b.append(Object.assign(document.createElement("img"), logoProps(logo)));
        b.append(label);
        b.dataset.tab = p.dataset.tab;
        b.setAttribute("role", "tab");
        b.onclick = () => {
          if (!response) rememberLanguage(label);
          const top = b.getBoundingClientRect().top;
          select(b.dataset.tab!, response ? g : undefined);
          const main = document.querySelector(".main");
          if (main) main.scrollTop += b.getBoundingClientRect().top - top;
        };
        bar.appendChild(b);
      }
      g.prepend(bar);
      if (response) select(g.querySelector<HTMLElement>(".code-block")!.dataset.tab!, g);
    }
    select(preferredLanguage(!!root.querySelector('[data-tab="cURL"]')) ?? groups[0]?.querySelector<HTMLElement>(".code-block")?.dataset.tab ?? "");

    for (const block of Array.from(root.querySelectorAll<HTMLElement>(".code-block"))) {
      if (block.querySelector(".copy-btn")) continue;
      const pre = block.querySelector("pre");
      if (!pre) continue;
      if (block.dataset.file) {
        const cap = document.createElement("div");
        cap.className = "code-file";
        cap.textContent = block.dataset.file;
        block.prepend(cap);
      }
      const btn = document.createElement("button");
      btn.className = "copy-btn";
      const setup = block.dataset.prompt;
      const label = setup === "setup" ? "Copy setup prompt" : setup ? "Copy prompt" : "Copy code";
      btn.setAttribute("aria-label", label);
      if (setup) btn.setAttribute("aria-live", "polite");
      const show = (copied: boolean) => {
        btn.innerHTML = copied ? CHECK : COPY;
        if (setup) btn.append(copied ? "Prompt copied" : label);
      };
      show(false);
      btn.onclick = async () => {
        const text = pre.innerText.replace(/\n$/, "");
        try {
          await navigator.clipboard.writeText(text);
          show(true);
        } catch {
          if (!setup) return;
          window.getSelection()?.selectAllChildren(pre);
          btn.textContent = "Select and copy manually";
        }
        setTimeout(() => show(false), 1800);
      };
      block.appendChild(btn);
    }
    // Tab selection changes the height above a deep link after Next scrolls.
    const target = document.getElementById(location.hash.slice(1));
    if (!target || !root.contains(target)) return;
    const hash = location.hash;
    let cancelled = false;
    const align = () => {
      if (!cancelled && location.hash === hash) target.scrollIntoView({ behavior: "instant" });
    };
    align();
    void document.fonts.ready.then(align);
    return () => { cancelled = true; };
  }, []);
  return null;
}
