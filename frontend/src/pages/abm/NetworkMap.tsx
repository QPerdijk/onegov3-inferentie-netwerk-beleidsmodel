// The network as a picture: providers as circles (size = GPU capacity, ring = how busy),
// arrows for work one organisation did for another. The four government organisations form the
// inner diamond; research and the commercial EU cloud sit below, outlined with a dashed edge.
// Everything answers on hover.
import { useRef, useState, type ReactNode } from "react";
import { KIND_LABEL, n, type AbmMode, type ModeResult } from "../../abm";
import { eur, nf, pct } from "../../ui";

const POS: Record<string, { x: number; y: number }> = {
  ministerie: { x: 300, y: 82 },
  uitvoering: { x: 476, y: 186 },
  provincie: { x: 124, y: 186 },
  gemeenten: { x: 300, y: 282 },
  "onderzoek-ai": { x: 182, y: 432 },
  "eu-cloud": { x: 418, y: 432 },
};
const SPARE = [{ x: 60, y: 60 }, { x: 540, y: 60 }, { x: 60, y: 300 }, { x: 540, y: 300 }];
// Short names inside the picture; the full name is in the tooltip.
const SHORT: Record<string, string> = {
  ministerie: "Ministerie", uitvoering: "Uitvoering", provincie: "Provincie", gemeenten: "Gemeenten", "onderzoek-ai": "Onderzoek", "eu-cloud": "EU-cloud",
};
const BAND_Y = 362; // everything below this line is outside government
// Flows smaller than this share of all shared work are hidden until you hover one of their organisations.
const MINOR = 0.03;

type Props = {
  mode: AbmMode;
  data: ModeResult;
  orgs: string[];
  kindOf: (id: string) => string;
  orgName: (id: string) => string;
  orgColor: (id: string) => string;
  capacity: (id: string) => number;
  active: string | null;
  onHover: (id: string | null) => void;
  onPick: (id: string | null) => void;
};

export default function NetworkMap({ mode, data, orgs, kindOf, orgName, orgColor, capacity, active, onHover, onPick }: Props) {
  const wrap = useRef<HTMLDivElement>(null);
  const [tip, setTip] = useState<{ x: number; y: number; body: ReactNode } | null>(null);
  const S = data.summary;
  // Scale on the government organisations; a bigger outside provider is capped at the largest circle.
  const gov = orgs.filter((o) => kindOf(o) === "overheid");
  const maxCap = Math.max(...(gov.length ? gov : orgs).map(capacity));
  // Outside providers are capped so they fit the band; the tooltip gives the real capacity.
  const radius = (o: string) => (kindOf(o) === "overheid" ? 26 + 28 * Math.sqrt(capacity(o) / maxCap) : 34);
  const short = (o: string) => SHORT[o] ?? orgName(o);
  let spare = 0;
  const pos = Object.fromEntries(orgs.map((o) => [o, POS[o] ?? SPARE[spare++ % SPARE.length]]));
  // Does this provider take part in the chosen world at all?
  const inPlay = (o: string) => mode === "sharing" || kindOf(o) === "overheid";

  const allEdges = S.flows.filter((f) => f.from !== f.to && f.ref_gpu_hours > 0.05);
  const totalFlow = allEdges.reduce((t, e) => t + e.ref_gpu_hours, 0);
  const maxFlow = Math.max(1e-9, ...allEdges.map((e) => e.ref_gpu_hours));
  const major = (e: (typeof allEdges)[number]) => e.ref_gpu_hours >= MINOR * totalFlow;
  const edges = allEdges.filter((e) => major(e) || (active !== null && (e.from === active || e.to === active)));
  const hidden = allEdges.filter((e) => !major(e));

  const show = (e: React.MouseEvent, body: ReactNode) => {
    const r = wrap.current?.getBoundingClientRect();
    if (r) setTip({ x: e.clientX - r.left, y: e.clientY - r.top, body });
  };

  const edgePath = (from: string, to: string) => {
    const a = pos[from];
    const b = pos[to];
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const len = Math.hypot(dx, dy);
    const ux = dx / len;
    const uy = dy / len;
    // Bend to the right of the direction of travel, so A→B and B→A do not overlap.
    const bend = 34;
    const mx = (a.x + b.x) / 2 - uy * bend;
    const my = (a.y + b.y) / 2 + ux * bend;
    const ra = radius(from) + 10;
    const rb = radius(to) + 14;
    const sx = a.x + ux * ra - uy * 10;
    const sy = a.y + uy * ra + ux * 10;
    const ex = b.x - ux * rb - uy * 10;
    const ey = b.y - uy * rb + ux * 10;
    return `M${sx},${sy} Q${mx},${my} ${ex},${ey}`;
  };

  return (
    <div className="netmap" ref={wrap} onMouseLeave={() => { setTip(null); onHover(null); }}>
      <svg viewBox="0 0 600 490" role="img" aria-label="Netwerk van overheden, onderzoek en een commerciële aanbieder" onClick={() => onPick(null)}>
        <defs>
          {orgs.map((o) => (
            <marker key={o} id={`arrow-${o}`} viewBox="0 0 10 10" refX="6" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill={orgColor(o)} />
            </marker>
          ))}
          <radialGradient id="node-glow">
            <stop offset="0%" stopColor="#ffffff" stopOpacity="0.10" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
          </radialGradient>
        </defs>

        {/* The band below the line is outside government. */}
        <g className="net-band" aria-hidden="true">
          <rect x={12} y={BAND_Y} width={576} height={488 - BAND_Y} rx={16} />
          <text x={30} y={BAND_Y + 22}>Buiten de overheid</text>
          <text x={30} y={20}>Overheden</text>
        </g>

        {/* Arrows: work from the owner to the organisation that did it. Colour = who helped. */}
        {mode !== "local" &&
          edges.map((e) => {
            const big = major(e);
            const w = big ? 2.5 + 9 * Math.sqrt(e.ref_gpu_hours / maxFlow) : 1.5;
            const dim = active && active !== e.from && active !== e.to;
            const paid = S.settlement.find((s) => s.debtor === e.from && s.creditor === e.to);
            const d = edgePath(e.from, e.to);
            const body = (
              <>
                <div className="chart-tip-title">{orgName(e.to)} hielp {orgName(e.from)}</div>
                <div className="chart-tip-row"><i style={{ background: orgColor(e.to) }} /><span>Werk</span><strong>{nf(0).format(e.ref_gpu_hours)} rekenuur</strong></div>
                <div className="chart-tip-row"><i style={{ background: "#9aa3b8" }} /><span>Verzoeken klaar</span><strong>{nf(0).format(n(e.completed_requests))}</strong></div>
                {paid && <div className="chart-tip-row"><i style={{ background: "#338ced" }} /><span>{kindOf(e.to) === "commercieel" ? "Factuur" : "Kostenvergoeding"}</span><strong>{eur(paid.eur, 0)}</strong></div>}
              </>
            );
            return (
              <g key={`${e.from}-${e.to}`} className={`edge ${dim ? "dim" : ""} ${big ? "" : "minor"}`} onMouseMove={(ev) => show(ev, body)} onMouseLeave={() => setTip(null)}>
                <path d={d} stroke="transparent" strokeWidth={Math.max(18, w + 10)} fill="none" />
                <path d={d} stroke={orgColor(e.to)} strokeOpacity={0.75} strokeWidth={w} fill="none" strokeLinecap="round" markerEnd={`url(#arrow-${e.to})`} />
                {big && <path d={d} className="edge-flow" stroke="#ffffff" strokeWidth={Math.min(2, w / 3)} fill="none" strokeLinecap="round" />}
              </g>
            );
          })}

        {/* Organisations. */}
        {orgs.map((o) => {
          const { x, y } = pos[o];
          const r = radius(o);
          const s = S.organisations[o];
          if (!s) return null;
          const outside = kindOf(o) !== "overheid";
          const off = !inPlay(o);
          const util = n(s.utilisation);
          const rejected = n(s.rejected_ref_gpu_hours) / (n(s.demand_ref_gpu_hours) || 1);
          const remote = n(s.remote_ref_gpu_hours) / (n(s.demand_ref_gpu_hours) || 1);
          const ring = 2 * Math.PI * (r + 7);
          const dim = (active && active !== o) || off;
          const forOthers = S.flows.filter((f) => f.to === o && f.from !== o).reduce((t, f) => t + f.ref_gpu_hours, 0);
          const body = off ? (
            <>
              <div className="chart-tip-title">{orgName(o)}</div>
              <div className="chart-tip-note">{KIND_LABEL[kindOf(o)]} · doet in deze wereld niet mee</div>
            </>
          ) : outside ? (
            <>
              <div className="chart-tip-title">{orgName(o)}</div>
              <div className="chart-tip-row"><i style={{ background: orgColor(o) }} /><span>GPU&apos;s bezet</span><strong>{pct(util, 1)}</strong></div>
              <div className="chart-tip-row"><i style={{ background: "#9aa3b8" }} /><span>Werk voor overheden</span><strong>{nf(0).format(forOthers)} rekenuur</strong></div>
              <div className="chart-tip-row"><i style={{ background: "#338ced" }} /><span>{kindOf(o) === "commercieel" ? "Gefactureerd" : "Kostenvergoeding"}</span><strong>{eur(s.received_eur, 0)}</strong></div>
              <div className="chart-tip-note">{KIND_LABEL[kindOf(o)]} · klik om vast te zetten</div>
            </>
          ) : (
            <>
              <div className="chart-tip-title">{orgName(o)}</div>
              <div className="chart-tip-row"><i style={{ background: orgColor(o) }} /><span>GPU&apos;s bezet</span><strong>{pct(util)}</strong></div>
              <div className="chart-tip-row"><i style={{ background: "#9aa3b8" }} /><span>Rekenkracht per uur</span><strong>{nf(1).format(capacity(o))}</strong></div>
              {rejected > 0.0005 && <div className="chart-tip-row"><i style={{ background: "#eb6263" }} /><span>Eigen werk geweigerd</span><strong>{pct(rejected)}</strong></div>}
              {remote > 0.0005 && <div className="chart-tip-row"><i style={{ background: "#00a888" }} /><span>Eigen werk elders</span><strong>{pct(remote)}</strong></div>}
              {mode !== "local" && <div className="chart-tip-row"><i style={{ background: "#338ced" }} /><span>Saldo</span><strong>{eur(s.net_credit_eur, 0)}</strong></div>}
              <div className="chart-tip-note">Klik om vast te zetten</div>
            </>
          );
          return (
            <g
              key={o}
              className={`node ${dim ? "dim" : ""} ${active === o ? "on" : ""}`}
              transform={`translate(${x},${y})`}
              onMouseEnter={() => onHover(o)}
              onMouseMove={(ev) => show(ev, body)}
              onMouseLeave={() => { setTip(null); onHover(null); }}
              onClick={(ev) => { ev.stopPropagation(); if (!off) onPick(o); }}
            >
              <circle r={r + 7} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth={5} />
              <circle r={r + 7} fill="none" stroke={orgColor(o)} strokeWidth={5} strokeLinecap="round"
                strokeDasharray={`${ring * Math.min(1, util)} ${ring}`} transform="rotate(-90)" className="ring" />
              <circle r={r} fill="#131b2e" stroke={orgColor(o)} strokeOpacity={0.55} strokeWidth={1.5} strokeDasharray={outside ? "5 4" : undefined} />
              <circle r={r} fill="url(#node-glow)" />
              <text y={-2} textAnchor="middle" className="node-pct">{off ? "–" : `${util > 0 && util < 0.01 ? "<1" : Math.round(util * 100)}%`}</text>
              <text y={14} textAnchor="middle" className="node-sub">{off ? "doet niet mee" : "bezet"}</text>
              {outside ? (
                // Outside providers carry their label beside them, away from the middle.
                <>
                  <text x={x < 300 ? -(r + 18) : r + 18} y={0} textAnchor={x < 300 ? "end" : "start"} className="node-name">{short(o)}</text>
                  <text x={x < 300 ? -(r + 18) : r + 18} y={16} textAnchor={x < 300 ? "end" : "start"} className="node-sub">{KIND_LABEL[kindOf(o)].toLowerCase()}</text>
                </>
              ) : (
                <text y={y < 150 ? -(r + 18) : r + 28} textAnchor="middle" className="node-name">{short(o)}</text>
              )}
              {mode === "local" && rejected > 0.005 && (
                <g transform={`translate(${r * 0.72},${-r * 0.78})`}>
                  <rect x={-4} y={-12} width={96} height={22} rx={11} fill="#3a1a22" stroke="#eb6263" />
                  <text x={44} y={3} textAnchor="middle" className="badge-text">✕ {pct(rejected)} geweigerd</text>
                </g>
              )}
            </g>
          );
        })}
      </svg>
      {mode !== "local" && hidden.length > 0 && (
        <p className="net-note">
          {active ? <>Alle stromen van {short(active)}</> : <>{hidden.length} kleine stromen verborgen ({pct(hidden.reduce((t, e) => t + e.ref_gpu_hours, 0) / (totalFlow || 1))} van het gedeelde werk). Ga over een organisatie om alles te zien.</>}
        </p>
      )}
      {tip && <div className="chart-tip net-tip" style={{ left: tip.x + 14, top: tip.y + 14 }}>{tip.body}</div>}
    </div>
  );
}
