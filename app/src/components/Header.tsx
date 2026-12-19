import { useState, type ReactNode } from "react";

export function Header({
  title,
  subtitle,
  notice = "Not an official AASTMT service",
  children,
}: {
  title: string;
  subtitle: string;
  notice?: string;
  children?: ReactNode;
}) {
  return (
    <header className="topbar">
      <div className="topbar-inner topbar-main">
        <div className="brand">
          <span className="brand-mark">
            <Logo alt="AASTMT logo" />
          </span>
          <div>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
        </div>
        <div className="topbar-right">
          {children}
          <ThemeToggle />
          <span className="pill">{notice}</span>
        </div>
      </div>
    </header>
  );
}

// The AASTMT logo (app/public/aastmt-logo.png). Always shown next to the
// "Not an official AASTMT service" notice in the header.
export function Logo({ alt = "" }: { alt?: string }) {
  return <img className="logo" src="/aastmt-logo.png" alt={alt} draggable={false} />;
}

// Light or dark theme. The choice is kept in localStorage; the first visit follows
// the device setting. index.html applies it before the page paints, so it does not flash.
function ThemeToggle() {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  const toggle = () => {
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("theme", next);
    } catch {
      // Storage can be blocked; the theme still changes for this visit.
    }
    setDark(!dark);
  };
  return (
    <button
      type="button"
      className="theme-toggle"
      onClick={toggle}
      aria-label={dark ? "Switch to light theme" : "Switch to dark theme"}
      title={dark ? "Light theme" : "Dark theme"}
    >
      <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
        {dark ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </>
        ) : (
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        )}
      </svg>
    </button>
  );
}
