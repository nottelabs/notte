"use client";

import { BrandLogo } from "@/components/BrandLogo";
import { logoForLink, logoForPage } from "@/lib/logos";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, ChevronRight } from "lucide-react";
import type { NavGroup, NavTab } from "@/lib/content";
import { Icon } from "./Icon";

const url = (p: string) => (p === "" ? "/docs" : `/docs/${p}`);

export function Sidebar({ tab, help }: { tab: NavTab; help?: NavGroup }) {
  const pathname = usePathname();
  const sections = tab.sections.filter((s) => !help || !s.groups?.includes(help));
  if (help) sections.push({ label: help.title, items: help.items });
  const [selectedGroup, setSelectedGroup] = useState<string>();
  const [endpoint, setEndpoint] = useState("");
  const matchingGroups = sections
    .flatMap((s) => s.groups ?? [])
    .filter((g) => g.items.some((i) => url(i.path) === pathname));
  const endpointGroup = endpoint && matchingGroups.find(g =>
    g.items.some(item => url(item.path) === pathname && item.anchor === endpoint));
  const activeGroup = (endpointGroup || matchingGroups.find(g => g.id === selectedGroup) || matchingGroups[0])?.id;
  const [open, setOpen] = useState<Record<string, boolean>>({});

  useEffect(() => {
    if (activeGroup) setOpen((o) => ({ ...o, [activeGroup]: true }));
  }, [activeGroup]);

  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!pathname.startsWith("/docs/reference/api/")) { setEndpoint(""); return; }
    const main = document.querySelector(".main");
    if (!main) return;
    const headings = Array.from(main.querySelectorAll(".prose h2[id]"));
    const sync = () => {
      const top = main.getBoundingClientRect().top + 64;
      const current = headings.filter(h => h.getBoundingClientRect().top <= top).at(-1);
      setEndpoint(current?.id ?? "");
    };
    sync();
    main.addEventListener("scroll", sync, { passive: true });
    return () => main.removeEventListener("scroll", sync);
  }, [pathname]);

  useEffect(() => {
    if (endpoint && activeGroup && open[activeGroup]) {
      list.current?.querySelector('.side-child[data-active="true"]')?.scrollIntoView({ block: "nearest" });
    }
  }, [endpoint, activeGroup, open]);

  return (
    <nav className="sidebar" aria-label="Docs">
      <div className="sidebar-scroll" ref={list}>
        {sections.map((section, si) => (
          <div className="side-section" key={si}>
            {section.label && <div className="side-label">{section.label}</div>}
            {section.items?.filter(item => !item.hideInSidebar).map((item) => (
              <Link key={item.path} href={url(item.path)} className="side-link side-top" data-active={url(item.path) === pathname}>
                <Icon name={item.icon} logo={logoForPage(item.path)} />
                <span>{item.title}</span>
              </Link>
            ))}
            {section.groups?.map((g) => {
              const isOpen = !!open[g.id];
              return (
                <div key={g.id} className="side-group">
                  <button
                    className="side-link side-top side-group-btn"
                    aria-expanded={isOpen}
                    onClick={() => setOpen((o) => ({ ...o, [g.id]: !isOpen }))}
                  >
                    {g.icon && <Icon name={g.icon} />}
                    <span>{g.title}</span>
                    <ChevronRight size={14} className="chev" data-open={isOpen} aria-hidden />
                  </button>
                  {isOpen && (
                    <div className="side-children">
                      {g.items.filter(item => !item.hideInSidebar).map((item) => (
                        <Link key={item.path + "#" + (item.anchor ?? "")} href={url(item.path) + (item.anchor ? "#" + item.anchor : "")} className="side-link side-child"
                          prefetch={item.anchor ? false : undefined}
                          onClick={() => setSelectedGroup(g.id)}
                          data-active={activeGroup === g.id && url(item.path) === pathname && (!item.anchor || item.anchor === endpoint)}>
                          {item.method && <span className={`method-pill method-${item.method.toLowerCase()}`} aria-label={item.method}>
                            {item.method === "DELETE" ? "DEL" : item.method}
                          </span>}
                          {!item.path.startsWith("reference/") && <BrandLogo file={logoForPage(item.path)} />}
                          <span>{item.title}</span>
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
            {section.links?.map((l) => (
              <a key={l.url} href={l.url} target="_blank" rel="noreferrer" className="side-link side-top side-ext">
                <Icon name={l.icon} logo={logoForLink(l.url)} />
                <span>{l.title}</span>
                <ArrowUpRight size={13} className="ext" aria-hidden />
              </a>
            ))}
          </div>
        ))}
      </div>
    </nav>
  );
}
