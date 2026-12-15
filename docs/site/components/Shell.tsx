"use client";

import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { usePathname } from "next/navigation";
import type { NavTab } from "@/lib/content";
import { Header, type SearchEntry } from "./Header";
import { SystemStatus } from "./SystemStatus";
import { Sidebar } from "./Sidebar";

const url = (p: string) => (p === "" ? "/docs" : `/docs/${p}`);

function tabItems(t: NavTab) {
  return t.sections.flatMap((s) => [...(s.items ?? []), ...(s.groups ?? []).flatMap((g) => g.items)]);
}

export function Shell({
  tabs, index, consoleUrl, children,
}: { tabs: NavTab[]; index: SearchEntry[]; consoleUrl: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const slack = tabs.flatMap(t => t.sections.flatMap(s => s.links ?? [])).find(link => link.icon === "slack");
  // Keep one canonical Help group for search, breadcrumbs and Markdown exports.
  const help = tabs.flatMap((t) => t.sections).flatMap((s) => s.groups ?? []).find((g) => g.id === "help");
  const inHelp = help?.items.some((item) => url(item.path) === pathname);
  const matches = tabs.filter((t) => tabItems(t).some((i) => url(i.path) === pathname));
  const current = matches.find((t) => tabItems(t).some((i) => !i.alias && url(i.path) === pathname)) ?? tabs[0];
  const [lastTabId, setLastTabId] = useState(current.id);
  const active = (inHelp ? tabs : matches).find((t) => t.id === lastTabId) ?? current;
  useEffect(() => {
    setLastTabId(active.id);
  }, [active.id]);
  const drawer = useRef<HTMLDialogElement>(null);
  const [menuTab, setMenuTab] = useState<string>();
  useEffect(() => {
    const desktop = matchMedia("(min-width: 901px)");
    const close = () => drawer.current?.close();
    desktop.addEventListener("change", close);
    return () => desktop.removeEventListener("change", close);
  }, []);
  return (
    <div className="shell">
      <dialog onClose={() => setMenuTab(undefined)} ref={drawer} className="nav-drawer" aria-label="Navigation"
        onClick={e => {
          if (e.target === e.currentTarget || (e.target as Element).closest("a")) drawer.current?.close();
        }}>
        <div className="drawer-head">
          <select aria-label="Documentation section" value={menuTab ?? active.id} onChange={e => setMenuTab(e.target.value)}>
            {tabs.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
          </select>
          <button aria-label="Close navigation" onClick={() => drawer.current?.close()}><X size={18} /></button>
        </div>
        {menuTab && <Sidebar key={menuTab} tab={tabs.find(t => t.id === menuTab)!} help={help} />}
      </dialog>
      <Header
        onMenu={() => { setMenuTab(active.id); drawer.current?.showModal(); }}
        tabs={tabs.map((t) => ({ id: t.id, label: t.label, href: t.href }))}
        activeTab={active.id}
        index={index}
        consoleUrl={consoleUrl}
        slackUrl={slack?.url}
      />
      <div className="body">
        <Sidebar tab={active} help={help} />
        <main className="main">{children}</main>
        <SystemStatus />
      </div>
    </div>
  );
}
