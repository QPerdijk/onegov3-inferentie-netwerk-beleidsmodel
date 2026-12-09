import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, type Run, type SimResponse } from "../api";
import { Card, ErrorBox, Loading, OUTCOME_LABEL, Stat, eur, pct, seconds, siteColor, useApp } from "../ui";

type Mode = "naive" | "coordinated";
const MODE_LABEL: Record<Mode, string> = { naive: "Naïef", coordinated: "Gecoördineerd" };

export function useSimulation(scenario: string) {
  const { variant } = useApp();
  const [data, setData] = useState<SimResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setData(null);
    api
      .simulate(scenario, variant)
      .then((r) => {
        setData(r);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [scenario, variant]);
  return { data, error };
}

export function ScenarioPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const { catalog } = useApp();
  return (
    <div className="field" style={{ minWidth: 260 }}>
      <label>Scenario</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {catalog.scenarios.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </select>
    </div>
  );
}

function Delta({ a, b, lowerIsBetter, fmt }: { a: number | null; b: number | null; lowerIsBetter: boolean; fmt: (v: number) => string }) {
  if (a === null || b === null) return <>–</>;
  const better = lowerIsBetter ? b < a : b > a;
  const same = Math.abs(b - a) < 1e-9;
  return (
    <span className={same ? "muted" : better ? "pos" : "neg"}>
      {fmt(a)} → {fmt(b)}
    </span>
  );
}

export default function Scenario() {
  const { catalog, siteName } = useApp();
  const [scenario, setScenario] = useState(() => localStorage.getItem("scenario") ?? "drukke-dag");
  const [view, setView] = useState<Mode>("coordinated");
  const [metric, setMetric] = useState<"utilisation" | "backlog_s">("utilisation");
  const { data, error } = useSimulation(scenario);
  useEffect(() => localStorage.setItem("scenario", scenario), [scenario]);

  const info = catalog.scenarios.find((s) => s.id === scenario);
  const naive = data?.runs.naive;
  const coord = data?.runs.coordinated;
  const run: Run | undefined = data?.runs[view];
  const sites = catalog.network.sites.map((s) => s.id);

  const series = useMemo(() => {
    if (!run) return [];
    return run.timeseries.slots.map((label, i) => {
      const row: Record<string, number | string | null> = { t: label };
      for (const s of sites) {
        const v = run.timeseries.sites[s]?.[metric][i] ?? null;
        row[s] = metric === "utilisation" ? (v === null ? null : Math.round((v as number) * 1000) / 10) : Math.round(((v as number) ?? 0) / 60);
      }
      return row;
    });
  }, [run, metric, sites]);

  const orgTier = useMemo(() => {
    if (!naive || !coord) return [];
    return Object.keys(coord.summary.org_tier).map((key) => ({
      key,
      naive: naive.summary.org_tier[key]?.within_norm_share ?? null,
      coordinated: coord.summary.org_tier[key]?.within_norm_share ?? null,
      naive_delay: naive.summary.org_tier[key]?.mean_delay_s ?? null,
      coord_delay: coord.summary.org_tier[key]?.mean_delay_s ?? null,
    }));
  }, [naive, coord]);

  return (
    <>
      <Card>
        <div className="row" style={{ alignItems: "flex-end", gap: 16, flexWrap: "wrap" }}>
          <ScenarioPicker value={scenario} onChange={setScenario} />
          <p className="muted" style={{ flex: 1, minWidth: 260 }}>{info?.description}</p>
        </div>
      </Card>
      <ErrorBox error={error} />
      {!data && !error && <Loading text="Dag wordt gesimuleerd…" />}
      {naive && coord && (
        <>
          <Card title="Naïef tegenover gecoördineerd" subtitle="Naïef: elke gateway kiest de snelste plek. Gecoördineerd: minimale winst, bescherming van de ontvanger en wisseltol.">
            <div className="stats">
              <Stat label="Gemiddelde wachttijd" value={<Delta a={naive.summary.totals.mean_delay_s} b={coord.summary.totals.mean_delay_s} lowerIsBetter fmt={seconds} />} />
              <Stat label="Werk binnen norm" value={<Delta a={naive.summary.totals.within_norm_share} b={coord.summary.totals.within_norm_share} lowerIsBetter={false} fmt={(v) => pct(v)} />} />
              <Stat label="Elders uitgevoerd" value={<Delta a={naive.summary.totals.migrated_work_share} b={coord.summary.totals.migrated_work_share} lowerIsBetter fmt={(v) => pct(v)} />} />
              <Stat label="Betaald buiten overheid" value={<Delta a={naive.summary.totals.external_eur} b={coord.summary.totals.external_eur} lowerIsBetter fmt={(v) => eur(v, 0)} />} />
              <Stat label="Uitgesteld / geweigerd" value={`${coord.summary.totals.deferred_chunks} / ${coord.summary.totals.refused_chunks}`} hint={`naïef: ${naive.summary.totals.deferred_chunks} / ${naive.summary.totals.refused_chunks}`} />
            </div>
            <p className="note">Groen is beter, rood is slechter (van naïef naar gecoördineerd). Gecoördineerd ruilt soms wachttijd van de vrager in voor bescherming van de ontvanger.</p>
          </Card>

          <Card
            title={metric === "utilisation" ? "Bezetting per locatie" : "Wachtrij per locatie"}
            subtitle={metric === "utilisation" ? "Percentage van de capaciteit per kwartier" : "Werk in de wachtrij, in minuten rekenwerk"}
            actions={
              <div className="row">
                <div className="segmented">
                  <button className={metric === "utilisation" ? "on" : ""} onClick={() => setMetric("utilisation")}>Bezetting</button>
                  <button className={metric === "backlog_s" ? "on" : ""} onClick={() => setMetric("backlog_s")}>Wachtrij</button>
                </div>
                <div className="segmented">
                  {(["naive", "coordinated"] as Mode[]).map((m) => (
                    <button key={m} className={view === m ? "on" : ""} onClick={() => setView(m)}>{MODE_LABEL[m]}</button>
                  ))}
                </div>
              </div>
            }
          >
            <div style={{ height: 320 }}>
              <ResponsiveContainer>
                <LineChart data={series} margin={{ top: 4, right: 12, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="#eef1f4" vertical={false} />
                  <XAxis dataKey="t" interval={7} tick={{ fontSize: 11, fill: "#5b6876" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#5b6876" }} unit={metric === "utilisation" ? "%" : ""} width={44} />
                  <Tooltip formatter={(v, name) => [metric === "utilisation" ? `${v}%` : `${v} min`, siteName(String(name))]} />
                  <Legend formatter={(v) => siteName(String(v))} />
                  {sites.map((s, i) => (
                    <Line key={s} type="monotone" dataKey={s} stroke={siteColor(s, i)} dot={false} strokeWidth={2} connectNulls={false} isAnimationActive={false} />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid two">
            <Card title="Werk binnen norm per organisatie en urgentie" subtitle="Aandeel van het werk dat binnen de wachttijdnorm klaar was">
              <div style={{ height: 300 }}>
                <ResponsiveContainer>
                  <BarChart data={orgTier} layout="vertical" margin={{ left: 40, right: 12 }}>
                    <CartesianGrid stroke="#eef1f4" horizontal={false} />
                    <XAxis type="number" domain={[0, 1]} tickFormatter={(v) => pct(v)} tick={{ fontSize: 11, fill: "#5b6876" }} />
                    <YAxis type="category" dataKey="key" tick={{ fontSize: 11, fill: "#5b6876" }} width={130} />
                    <Tooltip formatter={(v) => pct(v as number)} />
                    <Legend formatter={(v) => MODE_LABEL[v as Mode]} />
                    <Bar dataKey="naive" fill="#b8c4d1" isAnimationActive={false} />
                    <Bar dataKey="coordinated" fill="#1f4e79" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
            <Card title="Locaties" subtitle={`Dagcijfers, ${MODE_LABEL[view].toLowerCase()}`}>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Locatie</th><th className="num">Bezetting</th><th className="num">Voor anderen</th><th className="num">Eigen gebruikers in norm</th><th className="num">Piek wachtrij</th></tr>
                  </thead>
                  <tbody>
                    {run && Object.entries(run.summary.sites).map(([id, s], i) => (
                      <tr key={id}>
                        <td><span className="swatch" style={{ background: siteColor(id, i) }} />{id}</td>
                        <td className="num">{pct(s.utilisation)}</td>
                        <td className="num">{pct(s.external_share)}</td>
                        <td className="num">{pct(s.own_users_within_norm_share)}</td>
                        <td className="num">{seconds(s.peak_backlog_s)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {run && (
                <div className="pills">
                  {Object.entries(run.outcomes).map(([k, v]) => (
                    <span key={k} className="pill">{OUTCOME_LABEL[k] ?? k}: {v}</span>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Card title="Wachttijd per organisatie en urgentie" subtitle="Gemiddelde gerealiseerde wachttijd">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Organisatie / urgentie</th><th className="num">Naïef</th><th className="num">Gecoördineerd</th><th className="num">In norm naïef</th><th className="num">In norm gecoördineerd</th></tr>
                </thead>
                <tbody>
                  {orgTier.map((r) => (
                    <tr key={r.key}>
                      <td>{r.key}</td>
                      <td className="num">{seconds(r.naive_delay)}</td>
                      <td className="num">{seconds(r.coord_delay)}</td>
                      <td className="num">{pct(r.naive)}</td>
                      <td className="num">{pct(r.coordinated)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </>
  );
}
