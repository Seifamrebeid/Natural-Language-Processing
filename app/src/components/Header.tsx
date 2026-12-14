import type { ReactNode } from "react";

export function Header({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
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
          <span className="pill">Not an official AASTMT service</span>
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
