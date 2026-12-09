// Overview: one simulated day told in three questions. Every block has a plain question as title and a
// one-sentence answer ("Wat zie je?") computed from the data.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  Area,
  AreaChart,
  Bar as RBar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Run } from "../api";
import { CHART, Card, ErrorBox, Icon, Kpi, Loading, Pill, eur, nf, pct, useApp } from "../ui";
import { useSimulation } from "./Scenario";

type Mode = "naive" | "coordinated";
const MODE_LABEL: Record<Mode, string> = { coordinated: "Met afstemming", naive: "Zonder afstemming" };
const MODE_HINT: Record<Mode, string> = {
  coordinated: "De gateways houden rekening met elkaar: eigen locatie eerst, en een partner wordt niet overbelast.",
  naive: "Elke gateway kiest gewoon de snelste plek, ook als die partner daardoor vol loopt.",
};

// Where the work of an organisation ran. Three colours that pass the colour-vision check for every pair.
const WHERE = [
  { key: "lokaal", label: "Eigen locatie", color: "#9887ef" },
  { key: "federatie", label: "Bij een partner", color: "#00a888" },
  { key: "extern", label: "Buiten de overheid", color: "#d28e05" },
] as const;
const BUSY = "#338ced";
const DAY_SLOTS = 96;

function Takeaway({ children }: { children: ReactNode }) {
  return (
    <div className="takeaway">
      <Icon name="bolt" size={16} />
      <div><strong>Wat zie je?</strong> {children}</div>
    </div>
  );
}

function hourly(values: (number | null)[]): { h: string; v: number | null }[] {
  const out = [];
  for (let h = 0; h < 24; h++) {
    const slot = values.slice(h * 4, h * 4 + 4).filter((v): v is number => v !== null && v !== undefined);
    out.push({ h: `${String(h).padStart(2, "0")}:00`, v: slot.length ? Math.round((slot.reduce((a, b) => a + b, 0) / slot.length) * 100) : null });
  }
  return out;
}

function workWhere(run: Run, org: string): { lokaal: number; federatie: number; extern: number } {
  const totals: Record<string, number> = { lokaal: 0, federatie: 0, extern: 0 };
  let all = 0;
  for (const [key, v] of Object.entries(run.summary.org_tier)) {
    if (!key.startsWith(`${org}/`)) continue;
    const share = (v as { work_share?: Record<string, number> }).work_share ?? {};
    for (const [k, s] of Object.entries(share)) totals[k] = (totals[k] ?? 0) + s * v.gpu_hours_ref;
    all += v.gpu_hours_ref;
  }
  const share = (k: string) => (all ? Math.round((totals[k] / all) * 1000) / 10 : 0);
  return { lokaal: share("lokaal"), federatie: share("federatie"), extern: share("extern") };
}

export default function Overzicht() {
  const { catalog, orgName, siteName } = useApp();
  const { organisations, sites } = catalog.network;
  const [scenario, setScenario] = useState(() => localStorage.getItem("scenario") ?? "drukke-dag");
  const [mode, setMode] = useState<Mode>("coordinated");
  useEffect(() => localStorage.setItem("scenario", scenario), [scenario]);
  const { data: sim, error } = useSimulation(scenario);

  const run = sim?.runs[mode];
  const other = sim?.runs[mode === "coordinated" ? "naive" : "coordinated"];
  const info = catalog.scenarios.find((s) => s.id === scenario);
  const maxUtil = Number((catalog.policy.coordination as { receiving_protection?: { max_utilisation?: number } }).receiving_protection?.max_utilisation ?? 0.85);
  const gov = sites.filter((s) => s.owner);

  // 1. How busy was each site?
  const busy = useMemo(() => {
    if (!run) return [];
    return gov.map((s) => {
      const values = (run.timeseries.sites[s.id]?.utilisation ?? []).slice(0, DAY_SLOTS);
      const over = values.filter((v) => v !== null && v >= maxUtil - 1e-9).length / 4;
      const peak = Math.max(0, ...values.map((v) => v ?? 0));
      return { site: s, data: hourly(values), over, peak };
    });
  }, [run, gov, maxUtil]);
  const busiest = busy.length ? busy.reduce((a, b) => (b.over > a.over ? b : a)) : null;

  // 2. Where did the work of each organisation run?
  const where = useMemo(
    () => (run ? organisations.map((o) => ({ org: o.id, name: orgName(o.id), ...workWhere(run, o.id) })) : []),
    [run, organisations, orgName],
  );
  const mostElsewhere = where.length ? where.reduce((a, b) => (100 - b.lokaal > 100 - a.lokaal ? b : a)) : null;

  // 3. Who owes whom?
  const positions = useMemo(
    () =>
      run
        ? Object.entries(run.summary.settlement)
            .map(([org, p]) => ({ org, name: orgName(org), net: Math.round(p.net_eur * 100) / 100 }))
            .sort((a, b) => b.net - a.net)
        : [],
    [run, orgName],
  );
  const flows = useMemo(() => (run ? [...run.flows].sort((a, b) => b.amount_eur - a.amount_eur).slice(0, 5) : []), [run]);
  const maxFlow = Math.max(1, ...flows.map((f) => f.amount_eur));

  const t = run?.summary.totals;
  const o = other?.summary.totals;
  const otherLabel = MODE_LABEL[mode === "coordinated" ? "naive" : "coordinated"].toLowerCase();

  return (
    <>
      <Card>
        <div className="intro">
          <div>
            <h2>Wat laat dit overzicht zien?</h2>
            <p className="muted" style={{ marginTop: 6, maxWidth: 680 }}>
              Vier overheidsorganisaties delen hun AI-rekenkracht. Kies een dag en of de gateways onderling afstemmen.
              Daarna zie je in drie stappen: <strong>hoe druk</strong> het was, <strong>waar het werk terechtkwam</strong>, en <strong>wie wie moet betalen</strong>.
            </p>
          </div>
          <div className="intro-controls">
            <div className="field">
              <label htmlFor="dag">Welke dag?</label>
              <select id="dag" value={scenario} onChange={(e) => setScenario(e.target.value)}>
                {catalog.scenarios.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Stemmen de gateways af?</label>
              <div className="segmented">
                {(["coordinated", "naive"] as Mode[]).map((m) => (
                  <button key={m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}>{MODE_LABEL[m]}</button>
                ))}
              </div>
            </div>
          </div>
        </div>
        <p className="note">{info?.description} {MODE_HINT[mode]}</p>
      </Card>

      <ErrorBox error={error} />
      {!run || !t ? (
        !error && <Loading text="De dag wordt gesimuleerd…" />
      ) : (
        <>
          <div className="kpis">
            <Kpi icon="check" value={pct(t.within_norm_share)} label="Werk op tijd klaar" foot={`${otherLabel}: ${pct(o?.within_norm_share)}`} />
            <Kpi icon="route" value={pct(t.migrated_work_share)} label="Werk door een ander uitgevoerd" foot={`${otherLabel}: ${pct(o?.migrated_work_share)}`} />
            <Kpi icon="settlement" value={eur(t.federation_eur, 0)} label="Verrekend tussen overheden" foot={`${otherLabel}: ${eur(o?.federation_eur, 0)}`} />
            <Kpi icon="bolt" value={eur(t.external_eur, 0)} label="Ingekocht buiten de overheid" foot={`${otherLabel}: ${eur(o?.external_eur, 0)}`} />
          </div>

          <Card
            title="1. Hoe druk was het bij elke locatie?"
            subtitle={`Bezetting per uur. Boven de stippellijn (${pct(maxUtil)}) neemt een locatie geen werk van anderen meer aan.`}
          >
            <div className="minis">
              {busy.map(({ site, data, over, peak }) => (
                <div key={site.id} className="mini">
                  <div className="mini-head">
                    <strong>{siteName(site.id)}</strong>
                    <span className="muted">{orgName(site.owner ?? "")} · {site.gpus} GPU's</span>
                  </div>
                  <div style={{ height: 130 }}>
                    <ResponsiveContainer>
                      <AreaChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: -26 }}>
                        <defs>
                          <linearGradient id={`fill-${site.id}`} x1="0" y1="0" x2="0" y2="1">
                            <stop offset="0%" stopColor={BUSY} stopOpacity={0.45} />
                            <stop offset="100%" stopColor={BUSY} stopOpacity={0.03} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid stroke={CHART.grid} vertical={false} />
                        <XAxis dataKey="h" ticks={["00:00", "06:00", "12:00", "18:00"]} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
                        <YAxis domain={[0, 100]} ticks={[0, 50, 100]} unit="%" tick={CHART.tick} axisLine={false} tickLine={false} />
                        <Tooltip cursor={CHART.cursor} formatter={(v) => [`${v}%`, "Bezetting"]} />
                        <ReferenceLine y={maxUtil * 100} stroke="rgba(255,255,255,0.4)" strokeDasharray="4 4" />
                        <Area type="monotone" dataKey="v" stroke={BUSY} strokeWidth={2} fill={`url(#fill-${site.id})`} isAnimationActive={false} connectNulls={false} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="mini-foot">
                    <span>Piek <strong>{pct(peak)}</strong></span>
                    <span className={over > 0 ? "warn-text" : ""}>{over > 0 ? <><strong>{nf(over % 1 ? 1 : 0).format(over)} uur</strong> boven de grens</> : "Nooit boven de grens"}</span>
                  </div>
                </div>
              ))}
            </div>
            {busiest && (
              <Takeaway>
                {busiest.over > 0
                  ? <>De drukte zat vooral bij <strong>{siteName(busiest.site.id)}</strong>: {nf(busiest.over % 1 ? 1 : 0).format(busiest.over)} uur boven de grens. In die uren moet werk van anderen ergens anders heen, of wachten.</>
                  : <>Geen enkele locatie kwam boven de grens. Iedereen kon zijn eigen werk aan.</>}
              </Takeaway>
            )}
          </Card>

          <Card title="2. Waar werd het werk van elke organisatie uitgevoerd?" subtitle="Aandeel van het rekenwerk van elke organisatie, over de hele dag">
            <div className="legend">
              {WHERE.map((w) => <span key={w.key}><i style={{ background: w.color }} />{w.label}</span>)}
            </div>
            <div style={{ height: 56 * where.length + 30 }}>
              <ResponsiveContainer>
                <BarChart data={where} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 8 }} barCategoryGap={14}>
                  <XAxis type="number" domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} unit="%" tick={CHART.tick} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="name" width={190} tick={{ ...CHART.tick, fill: "#c9d1e3", fontSize: 12 }} axisLine={false} tickLine={false} />
                  <Tooltip cursor={CHART.barCursor} formatter={(v, name) => [`${nf(0).format(Number(v))}%`, WHERE.find((w) => w.key === name)?.label ?? name]} />
                  {WHERE.map((w, i) => (
                    <RBar key={w.key} dataKey={w.key} stackId="a" fill={w.color} stroke="#121a2b" strokeWidth={2} radius={i === 0 ? [4, 0, 0, 4] : i === WHERE.length - 1 ? [0, 4, 4, 0] : 0} isAnimationActive={false}>
                      <LabelList dataKey={w.key} position="center" formatter={(v) => (Number(v) >= 9 ? `${nf(0).format(Number(v))}%` : "")} style={{ fill: "#0b1020", fontSize: 11, fontWeight: 700 }} />
                    </RBar>
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
            {mostElsewhere && (
              <Takeaway>
                {100 - mostElsewhere.lokaal > 1
                  ? <><strong>{mostElsewhere.name}</strong> liet het meeste werk elders doen: {nf(0).format(100 - mostElsewhere.lokaal)}%{mostElsewhere.federatie >= mostElsewhere.extern ? ", vooral bij partners binnen de overheid." : ", vooral buiten de overheid."} Organisaties met genoeg eigen GPU's doen bijna alles zelf.</>
                  : <>Iedere organisatie deed vrijwel al haar werk op de eigen locatie.</>}
              </Takeaway>
            )}
          </Card>

          <Card title="3. Wie moet wie betalen?" subtitle="Werk op de locatie van een ander wordt verrekend tegen het tarief van die locatie (fictieve bedragen)">
            <div className="grid two">
              <div>
                <h3 style={{ marginBottom: 10 }}>Per saldo, na een dag</h3>
                <div style={{ height: 48 * positions.length + 20 }}>
                  <ResponsiveContainer>
                    <BarChart data={positions} layout="vertical" margin={{ top: 0, right: 120, bottom: 0, left: 8 }}>
                      <XAxis type="number" hide />
                      <YAxis type="category" dataKey="name" width={190} tick={{ ...CHART.tick, fill: "#c9d1e3", fontSize: 12 }} axisLine={false} tickLine={false} />
                      <Tooltip cursor={CHART.barCursor} formatter={(v) => [eur(v as number), Number(v) >= 0 ? "Ontvangt" : "Betaalt"]} />
                      <ReferenceLine x={0} stroke="rgba(255,255,255,0.3)" />
                      <RBar dataKey="net" radius={4} barSize={18} isAnimationActive={false}>
                        {positions.map((p) => <Cell key={p.org} fill={p.net >= 0 ? CHART.positive : CHART.negative} />)}
                        <LabelList dataKey="net" position="right" formatter={(v) => `${Number(v) >= 0 ? "ontvangt" : "betaalt"} ${eur(Math.abs(Number(v)), 0)}`} style={{ fill: "#aab3c7", fontSize: 11 }} />
                      </RBar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
              <div>
                <h3 style={{ marginBottom: 10 }}>De grootste stromen</h3>
                {flows.length === 0 ? (
                  <p className="muted">Niemand gebruikte capaciteit van een ander.</p>
                ) : (
                  <div className="list">
                    {flows.map((f, i) => (
                      <div key={i} className="flow">
                        <div className="flow-text">
                          <strong>{orgName(f.consumer)}</strong> <span className="muted">gebruikte</span> <strong>{orgName(f.provider)}</strong>
                          <Pill tone={f.relation === "federatie" ? "info" : "warn"}>{f.relation === "federatie" ? "partner" : f.relation}</Pill>
                        </div>
                        <div className="bar"><span style={{ width: `${(f.amount_eur / maxFlow) * 100}%`, background: f.relation === "federatie" ? WHERE[1].color : WHERE[2].color }} /></div>
                        <div className="flow-val">{eur(f.amount_eur)} <span className="muted">· {nf(1).format(f.gpu_hours)} GPU-uur</span></div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
            {positions.length > 0 && (
              <Takeaway>
                <strong>{positions[0].name}</strong> ontvangt per saldo het meest ({eur(positions[0].net, 0)}), omdat het rekenkracht leverde aan anderen.{" "}
                <strong>{positions[positions.length - 1].name}</strong> betaalt per saldo het meest ({eur(Math.abs(positions[positions.length - 1].net), 0)}).
              </Takeaway>
            )}
          </Card>

          <p className="note" style={{ textAlign: "center" }}>
            Wil je zien hoe één aanvraag door het netwerk gaat? Kijk bij <a href="#/gateways">Gateways</a>. Waarom een aanvraag ergens heen gaat, zie je bij <a href="#/routeer">Routeer</a>.
          </p>
        </>
      )}
    </>
  );
}
