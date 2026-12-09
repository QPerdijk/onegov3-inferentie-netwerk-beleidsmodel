// Every provider in the ABM: what it has, the rules it publishes (abm/aanbieders.csv) and what its GPU's did.
import { useState, type ReactNode } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { CLASS_LABEL, KIND_LABEL, MODES, MODE_COLOR, MODE_LABEL, MODEL_LABEL, PROPERTY_LABEL, TIER_LABEL, n, useAbm, type AbmMode } from "../../abm";
import { CHART, Info, eur, nf, pct } from "../../ui";

const USE = [
  { key: "own", label: "Eigen werk", color: "#9887ef" },
  { key: "other", label: "Werk voor anderen", color: "#00a888" },
  { key: "idle", label: "Stond stil", color: "#2b3550" },
] as const;

function Rule({ label, value, info }: { label: string; value: ReactNode; info: string }) {
  return (
    <div className="org-rule">
      <span>{label}<Info>{info}</Info></span>
      <strong>{value}</strong>
    </div>
  );
}

export default function AbmOrganisaties() {
  const abm = useAbm();
  const { inputs, providers, orgName, orgColor } = abm;
  const [mode, setMode] = useState<AbmMode>("sharing");
  const [hover, setHover] = useState<string | null>(null);
  const data = abm[mode];

  const capRows = providers.map((o) => ({ org: o, name: orgName(o), cap: inputs.agents[o].capacity_ref_per_hour }));

  return (
    <div className="dash">
      <div className="mode-hero">
        <div className="mode-switch" role="tablist" aria-label="Welke wereld">
          {MODES.map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}
              style={mode === m ? { background: MODE_COLOR[m], color: m === "local" ? "#fff" : "#14112e" } : undefined}>
              {MODE_LABEL[m]}
            </button>
          ))}
        </div>
        <p className="muted">Zes fictieve aanbieders van GPU&apos;s. Hun spelregels zijn aannames uit <code>abm/aanbieders.csv</code>, geen metingen.</p>
      </div>

      <section className="card">
        <header className="card-head">
          <div>
            <h2>Wie heeft de rekenkracht?<Info>Rekenkracht per uur = aantal GPU&apos;s × snelheid tegenover een referentie-GPU. De commerciële aanbieder en het onderzoek hebben samen meer dan alle overheden.</Info></h2>
            <p className="muted">Rekenuur per uur, per aanbieder</p>
          </div>
        </header>
        <div style={{ height: 230 }}>
          <ResponsiveContainer>
            <BarChart data={capRows} layout="vertical" margin={{ top: 0, right: 30, bottom: 0, left: 0 }} barCategoryGap="22%">
              <CartesianGrid stroke={CHART.grid} horizontal={false} />
              <XAxis type="number" tick={CHART.tick} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="name" width={250} tick={{ ...CHART.tick, fill: "#e8ecf5", fontSize: 12.5 }} axisLine={false} tickLine={false} />
              <Tooltip
                cursor={CHART.barCursor}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null;
                  const o = String(payload[0].payload.org);
                  const a = inputs.agents[o];
                  return (
                    <div className="chart-tip">
                      <div className="chart-tip-title">{orgName(o)}</div>
                      <div className="chart-tip-row"><i style={{ background: orgColor(o) }} /><span>Rekenuur per uur</span><strong>{nf(1).format(a.capacity_ref_per_hour)}</strong></div>
                      <div className="chart-tip-row"><i style={{ background: "#9aa3b8" }} /><span>GPU&apos;s × snelheid</span><strong>{nf(0).format(a.gpus)} × {nf(2).format(a.speed_factor)}</strong></div>
                      <div className="chart-tip-note">{KIND_LABEL[a.kind]} · {a.model_classes.map((m) => MODEL_LABEL[m] ?? m).join(", ")}</div>
                    </div>
                  );
                }}
              />
              <Bar dataKey="cap" radius={[0, 4, 4, 0]} isAnimationActive={false}>
                {capRows.map((r) => <Cell key={r.org} fill={orgColor(r.org)} fillOpacity={hover && hover !== r.org ? 0.3 : 1} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="org-grid">
        {providers.map((o) => {
          const a = inputs.agents[o];
          const s = data.summary.organisations[o];
          const off = mode !== "sharing" && a.kind !== "overheid";
          const isGov = a.kind === "overheid";
          // Split what the GPU's did: work for others comes from the flows, the rest of the use is own work.
          const cap = n(s?.capacity_ref_gpu_hours) || 1;
          const forOthers = data.summary.flows.filter((f) => f.to === o && f.from !== o).reduce((t, f) => t + f.ref_gpu_hours, 0);
          const own = Math.max(0, n(s?.utilisation) * cap - forOthers);
          const parts = { own: own / cap, other: forOthers / cap, idle: Math.max(0, 1 - (own + forOthers) / cap) };
          return (
            <section key={o} className={`card org-card ${hover === o ? "on" : ""} ${off ? "off" : ""}`} style={{ borderTopColor: orgColor(o) }}
              onMouseEnter={() => setHover(o)} onMouseLeave={() => setHover(null)}>
              <header className="org-head">
                <span className="dot" style={{ background: orgColor(o) }} />
                <h2>{orgName(o)}</h2>
                <span className={`kind-tag ${a.kind}`}>{KIND_LABEL[a.kind]}</span>
              </header>

              <div className="org-cap">
                <div><strong>{nf(0).format(a.gpus)}</strong><span>GPU&apos;s</span></div>
                <div><strong>{nf(2).format(a.speed_factor)}×</strong><span>snelheid</span></div>
                <div><strong>{eur(a.rate_eur_per_gpu_hour)}</strong><span>{a.kind === "commercieel" ? "factuur per GPU-uur" : "kostprijs per GPU-uur"}</span></div>
              </div>

              <div className="org-use">
                <div className="org-use-head">
                  <span>Wat deden de GPU&apos;s?</span>
                  <strong>{off ? "doet niet mee" : `${pct(n(s?.utilisation), 1)} bezet`}</strong>
                </div>
                <div className="segbar" style={{ height: 12 }}>
                  {!off && USE.map((u) => {
                    const v = parts[u.key];
                    if (v <= 0.0005) return null;
                    return <span key={u.key} className="seg" style={{ flex: v, background: u.color }} title={`${u.label}: ${pct(v, 1)}`} />;
                  })}
                </div>
                <div className="legend compact">{USE.map((u) => <span key={u.key}><i style={{ background: u.color }} />{u.label}</span>)}</div>
              </div>

              <div className="org-rules">
                <Rule label="Modellen" value={a.model_classes.join(", ")} info="Welke modelklassen hier draaien. Zonder het juiste model kan een verzoek hier niet heen." />
                <Rule label="Deelt hoogstens" value={pct(a.max_share)} info="Plafond per uur voor alle anderen samen. Ook kritiek werk kan dit niet passeren." />
                {isGov && <Rule label="Beschermt eigen werk" value={pct(a.own_protection)} info="Dit deel van de eigen openstaande vraag gaat van de capaciteit af voordat er iets aan anderen wordt aangeboden." />}
                <Rule label="Neemt aan" value={a.accepts_from_others.data_classes.map((d) => CLASS_LABEL[d] ?? d).join(", ")} info="Welke soorten gegevens deze aanbieder van anderen aanneemt. De dataregels van het netwerk gelden daarbovenop." />
                <Rule label="Urgentie" value={a.accepts_from_others.tiers.length === 3 ? "alles" : a.accepts_from_others.tiers.map((t) => TIER_LABEL[t] ?? t).join(", ")} info="Welk werk deze aanbieder van anderen aanneemt." />
                {a.window && <Rule label="Niet beschikbaar" value={`${a.window.start}:00–${a.window.end}:00`} info="In dit dagelijkse venster biedt deze aanbieder geen inferentie aan (eigen gebruik)." />}
                {a.properties.length > 0 && <Rule label="Waarborgen" value={a.properties.map((p) => PROPERTY_LABEL[p] ?? p).join(", ")} info="Nodig om gegevens naar een commerciële aanbieder te mogen sturen: EU-recht, geen opslag, en voor interne gegevens ook niet trainen." />}
              </div>

              {!off && s && (
                <div className="org-result">
                  {isGov ? (
                    <>
                      <div><span>Liet elders doen</span><strong>{pct(s.own_demand_remote_work_share, 1)}</strong></div>
                      <div><span>Deed voor anderen</span><strong>{pct(s.executed_for_others_share, 1)}</strong></div>
                      <div><span>Saldo</span><strong className={s.net_credit_eur >= 0 ? "pos" : "neg"}>{eur(s.net_credit_eur, 0)}</strong></div>
                    </>
                  ) : (
                    <>
                      <div><span>Voor overheden</span><strong>{nf(0).format(forOthers)} uur</strong></div>
                      <div><span>{a.kind === "commercieel" ? "Gefactureerd" : "Vergoed"}</span><strong>{eur(s.received_eur, 0)}</strong></div>
                      <div><span>Energie</span><strong>{nf(0).format(s.energy_kwh)} kWh</strong></div>
                    </>
                  )}
                </div>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
