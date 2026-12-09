// Shared look: colours, number formats, labels and small components.
import { createContext, useContext, useState, type ReactNode } from "react";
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

export function Card({ title, subtitle, children, actions, info }: { title?: ReactNode; subtitle?: ReactNode; children: ReactNode; actions?: ReactNode; info?: ReactNode }) {
  return (
    <section className="card">
      {(title || actions) && (
        <header className="card-head">
          <div>
            {title && <h2>{title}{info && <Info>{info}</Info>}</h2>}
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
  info,
}: {
  icon: IconName;
  value: ReactNode;
  label: string;
  badge?: ReactNode;
  foot?: ReactNode;
  info?: ReactNode;
}) {
  return (
    <section className="kpi">
      <div className="kpi-top">
        <span className="kpi-icon"><Icon name={icon} size={16} /></span>
        <span className="kpi-label">{label}{info && <Info>{info}</Info>}</span>
        {badge && <span className="kpi-badge">{badge}</span>}
      </div>
      <div className="kpi-value">{value}</div>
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

// ---------- Calm-dashboard building blocks ----------

// Small (i) next to a term; the explanation appears on hover or keyboard focus.
export function Info({ children }: { children: ReactNode }) {
  return (
    <span className="info" tabIndex={0} aria-label="Uitleg">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v5M12 8h.01" strokeLinecap="round" />
      </svg>
      <span className="info-pop" role="tooltip">{children}</span>
    </span>
  );
}

// Page header: the one question this page answers, with the controls beside it.
export function PageIntro({ question, children, controls }: { question: ReactNode; children?: ReactNode; controls?: ReactNode }) {
  return (
    <section className="page-intro">
      <div className="page-intro-text">
        <h2>{question}</h2>
        {children && <p>{children}</p>}
      </div>
      {controls && <div className="page-intro-controls">{controls}</div>}
    </section>
  );
}

export function Field({ label, children, info }: { label: string; children: ReactNode; info?: ReactNode }) {
  return (
    <div className="field">
      <label>{label}{info && <Info>{info}</Info>}</label>
      {children}
    </div>
  );
}

export function Segmented<T extends string>({ value, options, onChange }: { value: T; options: { id: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="segmented" role="tablist">
      {options.map((o) => (
        <button key={o.id} role="tab" aria-selected={value === o.id} className={value === o.id ? "on" : ""} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

// Underlined tabs inside a card; only the active panel is rendered.
export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={value === t.id ? "on" : ""} onClick={() => onChange(t.id)}>
          {t.label}
          {t.count !== undefined && <span className="tab-count">{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

// Reference material stays closed until someone asks for it.
export function Details({ summary, children, open }: { summary: ReactNode; children: ReactNode; open?: boolean }) {
  return (
    <details className="details" open={open}>
      <summary>
        <svg className="chev" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true"><path d="M9 6l6 6-6 6" strokeLinecap="round" strokeLinejoin="round" /></svg>
        {summary}
      </summary>
      <div className="details-body">{children}</div>
    </details>
  );
}

export function Takeaway({ children }: { children: ReactNode }) {
  return (
    <div className="takeaway">
      <Icon name="bolt" size={16} />
      <div><strong>Wat zie je?</strong> {children}</div>
    </div>
  );
}

// Hover highlight shared by a legend and its chart: the hovered series stays, the rest fades.
export function useHighlight() {
  const [active, setActive] = useState<string | null>(null);
  return {
    active,
    set: setActive,
    opacity: (key: string) => (active === null || active === key ? 1 : 0.15),
  };
}

export function HoverLegend({ items, hl }: { items: { key: string; label: string; color: string; dashed?: boolean }[]; hl: ReturnType<typeof useHighlight> }) {
  return (
    <div className="legend interactive" onMouseLeave={() => hl.set(null)}>
      {items.map((it) => (
        <button
          key={it.key}
          type="button"
          className={hl.active && hl.active !== it.key ? "dim" : ""}
          onMouseEnter={() => hl.set(it.key)}
          onFocus={() => hl.set(it.key)}
          onBlur={() => hl.set(null)}
        >
          <i style={it.dashed ? { background: "transparent", border: `1.5px dashed ${it.color}` } : { background: it.color }} />
          {it.label}
        </button>
      ))}
    </div>
  );
}

// Custom recharts tooltip: a title, one row per series sorted by value, optional note.
type TipRow = { name?: string | number; value?: unknown; color?: string; dataKey?: unknown; payload?: Record<string, unknown> };
export function ChartTip({
  active,
  payload,
  label,
  labelFmt,
  name,
  value,
  note,
  sort = true,
}: {
  active?: boolean;
  payload?: TipRow[];
  label?: unknown;
  labelFmt?: (l: unknown) => ReactNode;
  name?: (key: string) => string;
  value?: (v: number, key: string) => string;
  note?: (row: Record<string, unknown> | undefined) => ReactNode;
  sort?: boolean;
}) {
  if (!active || !payload?.length) return null;
  const rows = payload.filter((p) => p.value !== null && p.value !== undefined);
  if (sort) rows.sort((a, b) => Number(b.value) - Number(a.value));
  const extra = note?.(payload[0]?.payload);
  return (
    <div className="chart-tip">
      <div className="chart-tip-title">{labelFmt ? labelFmt(label) : String(label ?? "")}</div>
      {rows.map((r) => {
        const key = String(r.dataKey ?? r.name);
        return (
          <div key={key} className="chart-tip-row">
            <i style={{ background: r.color }} />
            <span>{name ? name(key) : String(r.name)}</span>
            <strong>{value ? value(Number(r.value), key) : String(r.value)}</strong>
          </div>
        );
      })}
      {extra && <div className="chart-tip-note">{extra}</div>}
    </div>
  );
}
