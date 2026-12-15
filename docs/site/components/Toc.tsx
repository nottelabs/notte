"use client";

import { useEffect, useState } from "react";
import type { TocItem } from "@/lib/markdown";

export function Toc({ items }: { items: TocItem[] }) {
  const [active, setActive] = useState(items[0]?.id);

  useEffect(() => {
    const scroller = document.querySelector(".main");
    if (!scroller) return;
    const onScroll = () => {
      let current = items[0]?.id;
      for (const it of items) {
        const el = document.getElementById(it.id);
        if (el && el.getBoundingClientRect().top < 140) current = it.id;
      }
      setActive(current);
    };
    onScroll();
    scroller.addEventListener("scroll", onScroll, { passive: true });
    return () => scroller.removeEventListener("scroll", onScroll);
  }, [items]);

  if (!items.length) return null;
  return (
    <aside className="toc" aria-label="On this page">
      <ul>
        {items.map((it) => (
          <li key={it.id} data-depth={it.depth} data-active={it.id === active}>
            <a href={`#${it.id}`}>{it.text}</a>
          </li>
        ))}
      </ul>
    </aside>
  );
}
