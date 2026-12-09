// Shared look: colours, number formats, labels and small components.
import { createContext, useContext, type ReactNode } from "react";
import type { Catalog } from "./api";

// Categorical colours per site, in a fixed order, validated for colour-vision deficiency on the dark card
// surface (#121a2b) with the dataviz palette validator. Colour follows the site, never its rank.
export const SITE_COLORS: Record<string, string> = {
  "min-rc1": "#338ced",
  "uvo-rc1": "#e76624",
  "prov-dc1": "#00a888",
  "gem-shared": "#d28e05",
  "onderzoek-ai": "#e24d8b",
  "eu-cloud": "#0aac23",
};
const FALLBACK = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
export function siteColor(id: string, index = 0): string {
  return SITE_COLORS[id] ?? FALLBACK[index % FALLBACK.length];
}

// Chart chrome for the dark theme: recessive grid and axes, text in text inks.
export const CHART = {
  grid: "rgba(255,255,255,0.06)",
  axis: "rgba(255,255,255,0.14)",
  tick: { fontSize: 11, fill: "#7d879d" },
  cursor: { stroke: "rgba(255,255,255,0.25)", strokeWidth: 1 },
  barCursor: { fill: "rgba(255,255,255,0.04)" },
  positive: "#338ced",
  negative: "#eb6263",
  muted: "#4a5570",
};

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

export function Kpi({
  icon,
  value,
  label,
  badge,
  foot,
}: {
  icon: IconName;
  value: ReactNode;
  label: string;
  badge?: ReactNode;
  foot?: ReactNode;
}) {
  return (
    <section className="kpi">
      <div className="kpi-top">
        <div className="kpi-icon"><Icon name={icon} size={22} /></div>
        {badge}
      </div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-label">{label}</div>
      {foot && <div className="kpi-foot">{foot}</div>}
    </section>
  );
}

export function Bar({ value, color, max = 1 }: { value: number | null | undefined; color: string; max?: number }) {
  const w = Math.max(0, Math.min(1, (value ?? 0) / max)) * 100;
  return (
    <div className="bar" role="img" aria-label={pct(value)}>
      <span style={{ width: `${w}%`, background: color }} />
    </div>
  );
}

const ICONS = {
  overview: "M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z",
  network: "M12 3v4M5.5 17.5 9 14M18.5 17.5 15 14M12 7a3 3 0 1 0 0 .01M5 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM19 21a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  route: "M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM6 15V9a4 4 0 0 1 4-4h6M18 9v6a4 4 0 0 1-4 4H8",
  gateway: "M4 5h16v5H4zM4 14h16v5H4zM8 7.5h.01M8 16.5h.01M12 10v4",
  scenario: "M4 19V5M4 19h16M8 15l3-4 3 2 5-6",
  settlement: "M12 3v18M17 7.5C17 5.6 14.8 4.5 12 4.5S7 5.6 7 7.5 9.2 10.5 12 11s5 1.6 5 3.5-2.2 3-5 3-5-1.1-5-3",
  rules: "M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12M20 18h0M16 4v4M10 10v4M18 16v4",
  gpu: "M7 7h10v10H7zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4",
  orgs: "M3 21h18M5 21V8l7-4 7 4v13M9 21v-6h6v6M9 11h.01M15 11h.01",
  check: "M5 12.5l4.5 4.5L19 7",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  bolt: "M13 3 5 14h6l-1 7 8-11h-6z",
  refresh: "M20 11a8 8 0 1 0-2.3 5.7M20 5v6h-6",
  calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 14h.01M12 14h.01M16 14h.01M8 17h.01M12 17h.01",
} as const;
export type IconName = keyof typeof ICONS;

export function Icon({ name, size = 18 }: { name: IconName; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[name]} />
    </svg>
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

export function Pill({ children, tone }: { children: ReactNode; tone?: "good" | "bad" | "warn" | "info" | "accent" | "plain" }) {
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
