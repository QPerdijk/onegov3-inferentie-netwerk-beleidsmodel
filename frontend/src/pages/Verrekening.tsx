import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, ErrorBox, Loading, RELATION_LABEL, Stat, eur, nf, useApp } from "../ui";
import { ScenarioPicker, useSimulation } from "./Scenario";

type Mode = "naive" | "coordinated";

export default function Verrekening() {
  const { catalog, orgName } = useApp();
  const [scenario, setScenario] = useState(() => localStorage.getItem("scenario") ?? "drukke-dag");
  const [mode, setMode] = useState<Mode>("coordinated");
  const { data, error } = useSimulation(scenario);
  useEffect(() => localStorage.setItem("scenario", scenario), [scenario]);
  const run = data?.runs[mode];

  const positions = useMemo(
    () => (run ? Object.entries(run.summary.settlement).map(([org, p]) => ({ org, name: orgName(org), ...p })) : []),
    [run, orgName],
  );
  const tiers = catalog.policy.tiers;

  return (
    <>
      <Card>
        <div className="row" style={{ alignItems: "flex-end", gap: 16, flexWrap: "wrap" }}>
          <ScenarioPicker value={scenario} onChange={setScenario} />
          <div className="field">
            <label>Routering</label>
            <div className="segmented">
              <button className={mode === "naive" ? "on" : ""} onClick={() => setMode("naive")}>Naïef</button>
              <button className={mode === "coordinated" ? "on" : ""} onClick={() => setMode("coordinated")}>Gecoördineerd</button>
            </div>
          </div>
          <p className="muted" style={{ flex: 1, minWidth: 260 }}>
            Huidig model: vast tarief van de leverancier × prijsfactor van de urgentie ({tiers.map((t) => `${t.label} ${nf(1).format(t.price_multiplier)}×`).join(", ")}). Bedragen zijn fictief.
          </p>
        </div>
      </Card>
      <ErrorBox error={error} />
      {!data && !error && <Loading text="Dag wordt gesimuleerd…" />}
      {run && (
        <>
          <div className="stats">
            <Stat label="Binnen de federatie verrekend" value={eur(run.summary.totals.federation_eur)} />
            <Stat label="Betaald aan onderzoek en commercieel" value={eur(run.summary.totals.external_eur)} />
            <Stat label="Totaal rekenwerk" value={`${nf(1).format(run.summary.totals.gpu_hours_ref)} uur`} hint="referentie-GPU-uren" />
          </div>
          <div className="grid two">
            <Card title="Netto positie per organisatie" subtitle="Positief: de anderen zijn deze organisatie geld schuldig">
              <div style={{ height: 260 }}>
                <ResponsiveContainer>
                  <BarChart data={positions} margin={{ left: 8, right: 12 }}>
                    <CartesianGrid stroke="#eef1f4" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#5b6876" }} />
                    <YAxis tickFormatter={(v) => `€${v}`} tick={{ fontSize: 11, fill: "#5b6876" }} width={56} />
                    <Tooltip formatter={(v) => eur(v as number)} />
                    <ReferenceLine y={0} stroke="#9aa6b2" />
                    <Bar dataKey="net_eur" name="Netto" isAnimationActive={false}>
                      {positions.map((p) => (
                        <Cell key={p.org} fill={p.net_eur >= 0 ? "#15803d" : "#b42318"} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title="Posities" subtitle="Geleverd en gebruikt binnen de federatie, plus inkoop daarbuiten">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Organisatie</th><th className="num">Geleverd (GPU-uur)</th><th className="num">Gebruikt (GPU-uur)</th>
                      <th className="num">Te ontvangen</th><th className="num">Te betalen</th><th className="num">Extern</th><th className="num">Netto</th>
                    </tr>
                  </thead>
                  <tbody>
                    {positions.map((p) => (
                      <tr key={p.org}>
                        <td>{p.name}</td>
                        <td className="num">{nf(2).format(p.supplied_gpu_hours)}</td>
                        <td className="num">{nf(2).format(p.used_gpu_hours)}</td>
                        <td className="num">{eur(p.receivable_eur)}</td>
                        <td className="num">{eur(p.payable_eur)}</td>
                        <td className="num">{eur(p.external_eur)}</td>
                        <td className={`num ${p.net_eur >= 0 ? "pos" : "neg"}`}>{eur(p.net_eur)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
          <Card title="Stromen" subtitle="Wie gebruikte capaciteit van wie (grootboek, opgeteld over de dag)">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Gebruiker</th><th>Leverancier</th><th>Relatie</th><th className="num">GPU-uur</th><th className="num">Energie (kWh)</th><th className="num">Bedrag</th></tr>
                </thead>
                <tbody>
                  {run.flows.map((f, i) => (
                    <tr key={i}>
                      <td>{orgName(f.consumer)}</td>
                      <td>{orgName(f.provider)}</td>
                      <td>{RELATION_LABEL[f.relation] ?? f.relation}</td>
                      <td className="num">{nf(2).format(f.gpu_hours)}</td>
                      <td className="num">{nf(1).format(f.energy_kwh)}</td>
                      <td className="num">{eur(f.amount_eur)}</td>
                    </tr>
                  ))}
                  {run.flows.length === 0 && <tr><td colSpan={6} className="muted">Geen werk buiten de eigen organisatie.</td></tr>}
                </tbody>
              </table>
            </div>
            <p className="note">Uitbreidingen om te modelleren: verrekening per token, marktprijs (engine/inferentienet/market.py), of verrekening in natura (capaciteit tegen capaciteit).</p>
          </Card>
        </>
      )}
    </>
  );
}
