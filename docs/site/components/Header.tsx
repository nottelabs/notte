"use client";

import { BrandLogo } from "./BrandLogo";
import { logoForPage, logoForLink } from "@/lib/logos";
import Link from "next/link";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Menu, Search, X, Moon, Sun, ArrowUpRight, CornerDownLeft } from "lucide-react";

export type SearchEntry = { path: string; title: string; description: string; section: string };
type Tab = { id: string; label: string; href: string };

export function Header({ tabs, activeTab, index, consoleUrl, slackUrl, onMenu }: { onMenu: () => void; tabs: Tab[]; activeTab: string; index: SearchEntry[]; consoleUrl: string; slackUrl?: string }) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const typing = /input|textarea/i.test((e.target as HTMLElement)?.tagName ?? "");
      if ((e.key === "k" && (e.metaKey || e.ctrlKey)) || (e.key === "/" && !typing)) {
        e.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <header className="topbar">
      <button className="menu-trigger" onClick={onMenu} aria-label="Open navigation" aria-haspopup="dialog"><Menu size={19} /></button>
      <Link href="/docs" className="brand" aria-label="Notte docs">
        <img src="/notte-mark.svg" alt="" className="brand-mark only-light" />
        <img src="/notte-mark-white.svg" alt="" className="brand-mark only-dark" />
        <span className="brand-word">Documentation</span>
      </Link>
      <nav className="tabs" aria-label="Sections">
        {tabs.map((t) => (
          <Link key={t.id} href={t.href} className="tab" data-active={t.id === activeTab}>
            {t.label}
          </Link>
        ))}
      </nav>
      <div className="top-actions">
        <button className="search-btn" aria-label="Search" onClick={(event) => { event.currentTarget.focus(); setOpen(true); }}>
          <Search size={14} aria-hidden />
          <span>Search</span>
          <kbd>/</kbd>
        </button>
        <ThemeToggle />
        {slackUrl && (
          <a className="slack-support" href={slackUrl} target="_blank" rel="noreferrer"
             aria-label="Slack support" title="Slack support">
            <BrandLogo file={logoForLink(slackUrl)} />
            <span>Slack support</span>
          </a>
        )}
        <a className="btn btn-solid" href={consoleUrl} target="_blank" rel="noreferrer">
          Console
          <span className="console-arrow" aria-hidden>
            <ArrowUpRight size={16} />
            <ArrowUpRight size={16} />
          </span>
        </a>
      </div>
      {open && <SearchDialog index={index} onClose={() => setOpen(false)} />}
    </header>
  );
}

function ThemeToggle() {
  const toggle = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme
      ? root.dataset.theme === "dark"
      : window.matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch {}
  };
  return (
    <button className="icon-btn" onClick={toggle} aria-label="Toggle theme">
      <Moon size={15} className="only-light" aria-hidden />
      <Sun size={15} className="only-dark" aria-hidden />
    </button>
  );
}

function SearchDialog({ index, onClose }: { index: SearchEntry[]; onClose: () => void }) {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    input.current?.focus();
    return () => modal.close();
  }, []);

  const results = useMemo(() => {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) return index.slice(0, 8);
    return index
      .map((e) => {
        const t = e.title.toLowerCase();
        const d = e.description.toLowerCase();
        let score = 0;
        for (const term of terms) {
          if (t.startsWith(term)) score += 6;
          else if (t.includes(term)) score += 4;
          else if (d.includes(term) || e.section.toLowerCase().includes(term)) score += 1;
          else return null;
        }
        return { e, score };
      })
      .filter(Boolean)
      .sort((a, b) => b!.score - a!.score)
      .slice(0, 10)
      .map((r) => r!.e);
  }, [q, index]);

  const go = (p: string) => {
    onClose();
    window.location.href = p === "" ? "/docs" : `/docs/${p}`;
  };

  return (
    <dialog ref={dialog} className="search-overlay" aria-label="Search docs" onCancel={onClose} onClick={onClose}>
      <div className="search-panel" onClick={(e) => e.stopPropagation()}>
        <div className="search-input">
          <Search size={15} aria-hidden />
          <input
            ref={input}
            value={q}
            placeholder="Search the docs"
            onChange={(e) => { setQ(e.target.value); setSel(0); }}
            onKeyDown={(e) => {
              if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, results.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
              if (e.key === "Enter" && results[sel]) go(results[sel].path);
            }}
          />
          <kbd>esc</kbd>
          <button className="search-close" aria-label="Close search" onClick={onClose}><X size={18} /></button>
        </div>
        <ul className="search-results">
          {results.map((r, i) => (
            <li key={r.path} data-active={i === sel} onMouseEnter={() => setSel(i)} onClick={() => go(r.path)}>
              <div className="sr-section">{r.section}</div>
              <div className="sr-title"><BrandLogo file={logoForPage(r.path)} />{r.title}</div>
              <div className="sr-desc">{r.description}</div>
              {i === sel && <CornerDownLeft size={13} className="sr-enter" aria-hidden />}
            </li>
          ))}
          {!results.length && <li className="sr-empty">No pages match “{q}”.</li>}
        </ul>
      </div>
    </dialog>
  );
}
