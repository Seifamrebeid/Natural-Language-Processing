// Accessible tabs with a sliding indicator. Arrow keys move between tabs
// (WAI-ARIA tabs pattern). Panels re-mount on change, which replays their
// fade-in animation.

import { useLayoutEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

export interface TabItem {
  id: string;
  label: ReactNode;
  count?: number;
}

interface TabsProps {
  items: TabItem[];
  active: string;
  onChange: (id: string) => void;
  idPrefix: string;
  variant?: "primary" | "secondary";
}

export function Tabs({ items, active, onChange, idPrefix, variant = "secondary" }: TabsProps) {
  const listRef = useRef<HTMLDivElement>(null);
  const [indicator, setIndicator] = useState({ left: 0, width: 0 });

  // Measure the active tab after every render (labels and counts change width).
  useLayoutEffect(() => {
    const list = listRef.current;
    if (!list) return;
    const measure = () => {
      const tab = list.querySelector<HTMLButtonElement>(`[data-tab="${active}"]`);
      // No active tab (a closed DetailTabs): hide the indicator where it is.
      const next = tab ? { left: tab.offsetLeft, width: tab.offsetWidth } : { left: indicatorLeft(list), width: 0 };
      setIndicator((prev) => (prev.left === next.left && prev.width === next.width ? prev : next));
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(list);
    return () => observer.disconnect();
  });

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = items.findIndex((item) => item.id === active);
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (!step) return;
    event.preventDefault();
    const next = items[(index + step + items.length) % items.length];
    onChange(next.id);
    listRef.current?.querySelector<HTMLButtonElement>(`[data-tab="${next.id}"]`)?.focus();
  }

  return (
    <div className={`tabs tabs-${variant}`} role="tablist" ref={listRef} onKeyDown={onKeyDown}>
      {items.map((item) => {
        const selected = item.id === active;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            data-tab={item.id}
            id={`${idPrefix}-tab-${item.id}`}
            aria-selected={selected}
            aria-controls={`${idPrefix}-panel-${item.id}`}
            tabIndex={selected ? 0 : -1}
            className={selected ? "tab active" : "tab"}
            onClick={() => onChange(item.id)}
          >
            {item.label}
            {item.count !== undefined && <span className="tab-count">{item.count}</span>}
          </button>
        );
      })}
      <span
        className="tab-indicator"
        aria-hidden="true"
        style={{ transform: `translateX(${indicator.left}px)`, width: indicator.width }}
      />
    </div>
  );
}

function indicatorLeft(list: HTMLElement): number {
  const match = /translateX\((-?[\d.]+)px\)/.exec(
    list.querySelector<HTMLElement>(".tab-indicator")?.style.transform ?? "",
  );
  return match ? Number(match[1]) : 0;
}

export function TabPanel({ idPrefix, id, children }: { idPrefix: string; id: string; children: ReactNode }) {
  return (
    <div role="tabpanel" id={`${idPrefix}-panel-${id}`} aria-labelledby={`${idPrefix}-tab-${id}`} className="tab-panel">
      {children}
    </div>
  );
}
