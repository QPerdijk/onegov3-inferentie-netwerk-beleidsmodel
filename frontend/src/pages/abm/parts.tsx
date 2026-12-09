// Small building blocks shared by the ABM pages.
import type { ReactNode } from "react";
import { MODE_COLOR, MODE_LABEL, type AbmMode } from "../../abm";

// Outcome of an organisation's own work. Three hues pass the colour-vision check (with labels as
// secondary encoding); "nog open" is neutral and striped because it is a state, not a category.
export const OUTCOME = [
  { key: "self", label: "Zelf uitgevoerd", color: "#9887ef" },
  { key: "partner", label: "Andere overheid", color: "#00a888" },
  { key: "external", label: "Onderzoek of markt", color: "#e24d8b" },
  { key: "rejected", label: "Geweigerd", color: "#eb6263" },
  { key: "open", label: "Nog niet klaar", color: "#4a5570", striped: true },
] as const;
export type OutcomeKey = (typeof OUTCOME)[number]["key"];

export function SegBar({ parts, label, height = 22 }: { parts: Record<OutcomeKey, number>; label?: ReactNode; height?: number }) {
  const total = Object.values(parts).reduce((a, b) => a + b, 0) || 1;
  return (
    <div className="segbar-row">
      {label && <span className="segbar-label">{label}</span>}
      <div className="segbar" style={{ height }}>
        {OUTCOME.map((o) => {
          const v = parts[o.key] / total;
          if (v <= 0.0005) return null;
          return (
            <span
              key={o.key}
              className="seg"
              style={{
                flex: v,
                background: "striped" in o ? `repeating-linear-gradient(45deg, ${o.color} 0 5px, transparent 5px 9px)` : o.color,
              }}
              tabIndex={0}
            >
              {v >= 0.07 && <b>{Math.round(v * 100)}%</b>}
              <span className="info-pop" role="tooltip">
                <strong>{o.label}</strong>: {(v * 100).toLocaleString("nl-NL", { maximumFractionDigits: 1 })}% van het eigen werk
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}

export function OutcomeLegend() {
  return (
    <div className="legend">
      {OUTCOME.map((o) => (
        <span key={o.key}>
          <i style={{ background: "striped" in o ? `repeating-linear-gradient(45deg, ${o.color} 0 3px, transparent 3px 5px)` : o.color }} />
          {o.label}
        </span>
      ))}
    </div>
  );
}

// Two values side by side: "alleen lokaal" (grey baseline) and "met delen".
export function Compare({ local, sharing, fmt, max, better }: { local: number; sharing: number; fmt: (v: number) => string; max?: number; better?: "higher" | "lower" }) {
  const m = max ?? Math.max(local, sharing, 1e-9);
  const diff = sharing - local;
  const good = better === undefined || Math.abs(diff) < 1e-9 ? null : better === "higher" ? diff > 0 : diff < 0;
  return (
    <div className="compare-bars">
      {(["local", "sharing"] as AbmMode[]).map((mode) => {
        const v = mode === "local" ? local : sharing;
        return (
          <div key={mode} className="cb-row" title={`${MODE_LABEL[mode]}: ${fmt(v)}`}>
            <span className="cb-name">{MODE_LABEL[mode]}</span>
            <div className="bar"><span style={{ width: `${Math.max(0, Math.min(1, v / m)) * 100}%`, background: MODE_COLOR[mode] }} /></div>
            <span className={`cb-val ${mode === "sharing" && good !== null ? (good ? "pos" : "neg") : ""}`}>{fmt(v)}</span>
          </div>
        );
      })}
    </div>
  );
}

export function ModeLegend() {
  return (
    <div className="legend">
      {(["local", "sharing"] as AbmMode[]).map((m) => (
        <span key={m}><i style={{ background: MODE_COLOR[m] }} />{MODE_LABEL[m]}</span>
      ))}
    </div>
  );
}

// Square matrix (rows → columns) with a one-hue ramp and a hover explanation per cell.
const RAMP = ["#232c46", "#342d68", "#4f3fa3", "#7a66de", "#b4a8ff"];
export function Matrix({
  rows,
  cols,
  value,
  name,
  fmt,
  explain,
  rowTitle,
  colTitle,
  diagonal,
}: {
  rows: string[];
  cols: string[];
  value: (r: string, c: string) => number;
  name: (id: string) => string;
  fmt: (v: number) => string;
  explain: (r: string, c: string, v: number) => ReactNode;
  rowTitle: string;
  colTitle: string;
  diagonal?: string;
}) {
  const all = rows.flatMap((r) => cols.filter((c) => !(diagonal && r === c)).map((c) => value(r, c)));
  const max = Math.max(1e-9, ...all);
  const level = (v: number) => (v <= 0 ? 0 : Math.min(4, 1 + Math.floor((v / max) * 3.999)));
  return (
    <div className="matrix-wrap">
      <table className="heat">
        <thead>
          <tr>
            <th className="corner"><span>{rowTitle} ↓</span><span>{colTitle} →</span></th>
            {cols.map((c) => <th key={c}>{name(c)}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r}>
              <th>{name(r)}</th>
              {cols.map((c) => {
                if (diagonal && r === c) return <td key={c} className="diag">{diagonal}</td>;
                const v = value(r, c);
                const lv = level(v);
                return (
                  <td key={c} tabIndex={0} style={{ background: RAMP[lv], color: lv >= 3 ? "#0b1020" : undefined }}>
                    {v > 0 ? fmt(v) : "–"}
                    <span className="info-pop" role="tooltip">{explain(r, c, v)}</span>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
