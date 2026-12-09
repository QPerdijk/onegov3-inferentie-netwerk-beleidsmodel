// Shared look: colours, number formats, labels and small components.
import { createContext, useContext, type ReactNode } from "react";
import type { Catalog } from "./api";

export const SITE_COLORS: Record<string, string> = {
  "min-rc1": "#2a6fb0",
  "uvo-rc1": "#c2410c",
  "prov-dc1": "#15803d",
  "gem-shared": "#7c3aed",
  "onderzoek-ai": "#0e7490",
  "eu-cloud": "#9f1239",
};
const FALLBACK = ["#2a6fb0", "#c2410c", "#15803d", "#7c3aed", "#0e7490", "#9f1239", "#a16207", "#4d7c0f"];
export function siteColor(id: string, index = 0): string {
  return SITE_COLORS[id] ?? FALLBACK[index % FALLBACK.length];
}

export const OUTCOME_LABEL: Record<string, string> = {
  lokaal: "Lokaal",
  federatie: "Federatie",
  extern: "Extern",
  uitgesteld: "Uitgesteld",
  geweigerd: "Geweigerd",
};
export const RELATION_LABEL: Record<string, string> = {
  eigen: "Eigen",
  federatie: "Federatie",
  onderzoek: "Onderzoek",
  commercieel: "Commercieel",
};
export const KIND_LABEL: Record<string, string> = {
  overheid: "Overheid",
  onderzoek: "Onderzoek",
  commercieel: "Commercieel",
};

export const nf = (digits = 0) =>
  new Intl.NumberFormat("nl-NL", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const pct = (v: number | null | undefined, digits = 0) =>
  v === null || v === undefined ? "–" : `${nf(digits).format(v * 100)}%`;
export const eur = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "–" : `€ ${nf(digits).format(v)}`;
export function seconds(v: number | null | undefined): string {
  if (v === null || v === undefined) return "–";
  if (v < 1) return `${nf(2).format(v)} s`;
  if (v < 120) return `${nf(0).format(v)} s`;
  if (v < 7200) return `${nf(0).format(v / 60)} min`;
  return `${nf(1).format(v / 3600)} uur`;
}

// The catalogue of the active variant, shared by all pages.
export type AppState = {
  catalog: Catalog;
  variant: string;
  orgName: (id: string) => string;
  siteName: (id: string) => string;
};
export const AppContext = createContext<AppState | null>(null);
export function useApp(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("AppContext missing");
  return ctx;
}

export function Card({ title, subtitle, children, actions }: { title?: string; subtitle?: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2>{title}</h2>}
            {subtitle && <p className="muted">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      {children}
    </section>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: "good" | "bad" }) {
  return (
    <div className={`stat ${tone ?? ""}`}>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint">{hint}</div>}
    </div>
  );
}

export function Pill({ children, tone }: { children: ReactNode; tone?: "good" | "bad" | "warn" | "info" | "plain" }) {
  return <span className={`pill ${tone ?? "plain"}`}>{children}</span>;
}

export function SimulatedBadge() {
  return (
    <span className="sim-badge" title="Fictieve organisaties, capaciteit en vraag. Geen echte data of koppelingen.">
      Gesimuleerd
    </span>
  );
}

export function ErrorBox({ error }: { error: string | null }) {
  if (!error) return null;
  return <div className="error">{error}</div>;
}

export function Loading({ text = "Laden…" }: { text?: string }) {
  return <div className="loading">{text}</div>;
}
