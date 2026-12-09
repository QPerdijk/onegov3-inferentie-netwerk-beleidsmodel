import { useEffect, useState } from "react";
import { api, type RouteBody, type RouteResult } from "../api";
import { Card, ErrorBox, OUTCOME_LABEL, Pill, RELATION_LABEL, eur, nf, pct, seconds, siteColor, useApp } from "../ui";

const PRESETS: { label: string; body: Partial<RouteBody> }[] = [
  {
    label: "Gemeente, vertrouwelijk, uitvoering vol",
    body: { org: "gemeenten", tier: "interactief", data_class: "vertrouwelijk", task: "chat", loads: { "uvo-rc1": 0.95 } },
  },
  {
    label: "Fiscale data blijft thuis",
    body: { org: "uitvoering", tier: "interactief", data_class: "bijzonder", task: "chat", loads: { "uvo-rc1": 1.5 } },
  },
  {
    label: "Handhaving, kritiek",
    body: { org: "provincie", tier: "kritiek", data_class: "vertrouwelijk", task: "analyse", loads: {} },
  },
  {
    label: "Nachtelijke batch",
    body: { org: "ministerie", tier: "batch", data_class: "openbaar", task: "samenvatten", hour: 2, loads: {} },
  },
];

export default function Routeer() {
  const { catalog, variant, orgName, siteName } = useApp();
  const { policy, network } = catalog;
  const [body, setBody] = useState<RouteBody>({
    variant,
    org: network.organisations[3]?.id ?? network.organisations[0].id,
    tier: "interactief",
    data_class: "vertrouwelijk",
    task: "chat",
    tokens_in: 4000,
    tokens_out: 400,
    requests: 1,
    hour: 10,
    mode: null,
    loads: { "uvo-rc1": 0.95 },
  });
  const [result, setResult] = useState<RouteResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const t = setTimeout(() => {
      api
        .route({ ...body, variant })
        .then((r) => {
          setResult(r);
          setError(null);
        })
        .catch((e: Error) => setError(e.message));
    }, 150);
    return () => clearTimeout(t);
  }, [body, variant]);

  const set = <K extends keyof RouteBody>(key: K, value: RouteBody[K]) => setBody((b) => ({ ...b, [key]: value }));
  const setLoad = (site: string, value: number) => setBody((b) => ({ ...b, loads: { ...b.loads, [site]: value } }));
  const d = result?.decision;
  const tier = policy.tiers.find((t) => t.id === body.tier);

  return (
    <div className="grid side">
      <div className="grid">
        <Card title="Aanvraag" subtitle="Wat vraagt de organisatie aan haar eigen gateway?">
          <div className="pills">
            {PRESETS.map((p) => (
              <button key={p.label} className="ghost" style={{ padding: "4px 10px", fontSize: 12 }}
                onClick={() => setBody((b) => ({ ...b, hour: 10, ...p.body, loads: p.body.loads ?? {} }))}>
                {p.label}
              </button>
            ))}
          </div>
          <div className="form">
            <div className="field">
              <label>Organisatie</label>
              <select value={body.org} onChange={(e) => set("org", e.target.value)}>
                {network.organisations.map((o) => (
                  <option key={o.id} value={o.id}>{orgName(o.id)}</option>
                ))}
              </select>
            </div>
            <div className="grid two">
              <div className="field">
                <label>Dataklasse</label>
                <select value={body.data_class} onChange={(e) => set("data_class", e.target.value)}>
                  {policy.data_classes.map((c) => (
                    <option key={c.id} value={c.id}>{c.label}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Urgentie</label>
                <select value={body.tier} onChange={(e) => set("tier", e.target.value)}>
                  {policy.tiers.map((t) => (
                    <option key={t.id} value={t.id}>{t.label}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Taak</label>
                <select value={body.task} onChange={(e) => set("task", e.target.value)}>
                  {catalog.tasks.map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label>Tijdstip (uur)</label>
                <input type="number" min={0} max={23.75} step={0.25} value={body.hour}
                  onChange={(e) => set("hour", Number(e.target.value))} />
              </div>
              <div className="field">
                <label>Tokens in</label>
                <input type="number" min={0} step={500} value={body.tokens_in}
                  onChange={(e) => set("tokens_in", Number(e.target.value))} />
              </div>
              <div className="field">
                <label>Tokens uit</label>
                <input type="number" min={0} step={100} value={body.tokens_out}
                  onChange={(e) => set("tokens_out", Number(e.target.value))} />
              </div>
              <div className="field">
                <label>Aantal aanvragen</label>
                <input type="number" min={1} step={1} value={body.requests}
                  onChange={(e) => set("requests", Math.max(1, Number(e.target.value)))} />
              </div>
            </div>
            <div className="field">
              <label>Coördinatie</label>
              <div className="segmented">
                {([[null, "Volgens beleid"], ["coordinated", "Gecoördineerd"], ["naive", "Naïef"]] as const).map(([m, l]) => (
                  <button key={String(m)} className={body.mode === m ? "on" : ""} onClick={() => set("mode", m)}>{l}</button>
                ))}
              </div>
            </div>
            {tier && <p className="note">{tier.label}: {tier.description} Norm: {seconds(tier.max_delay_s)} wachttijd.</p>}
          </div>
        </Card>

        <Card title="Bezetting nu" subtitle="Hoe vol is elke locatie al in dit kwartier? (demo-instelling)">
          {network.sites.map((s, i) => (
            <div className="slider" key={s.id}>
              <span><span className="swatch" style={{ background: siteColor(s.id, i) }} />{s.id}</span>
              <input type="range" min={0} max={1.5} step={0.05} value={body.loads[s.id] ?? 0}
                onChange={(e) => setLoad(s.id, Number(e.target.value))} />
              <span className="val">{pct(body.loads[s.id] ?? 0)}</span>
            </div>
          ))}
          <p className="note">Boven 100% betekent een wachtrij: er ligt meer werk dan in één kwartier past.</p>
        </Card>
      </div>

      <div className="grid">
        <ErrorBox error={error} />
        {d && (
          <Card title="Besluit" subtitle="Uitkomst van de regels in policy.yaml en network.yaml. Geen AI.">
            <div className={`decision-head ${d.site ? "" : "none"}`}>
              <div>
                <div className="big">
                  {d.site ? <>→ {siteName(d.site)} <code>{d.site}</code></> : OUTCOME_LABEL[d.outcome] ?? d.outcome}
                </div>
                <div className="muted">
                  {d.model && <>model {d.model} ({d.model_class}) · </>}
                  {d.relation && <>relatie {RELATION_LABEL[d.relation] ?? d.relation} · </>}
                  modus {d.mode === "naive" ? "naïef" : "gecoördineerd"}
                </div>
              </div>
              <div style={{ marginLeft: "auto" }} className="row">
                <Pill tone={d.outcome === "lokaal" ? "good" : d.site ? "info" : "bad"}>{OUTCOME_LABEL[d.outcome] ?? d.outcome}</Pill>
                {d.site && <Pill tone={d.within_norm ? "good" : "bad"}>{d.within_norm ? "binnen norm" : "buiten norm"}</Pill>}
              </div>
            </div>
            <div className="stats">
              <div className="stat"><div className="stat-label">Verwachte wachttijd</div><div className="stat-value">{seconds(d.est_delay_s)}</div></div>
              <div className="stat"><div className="stat-label">Rekenwerk</div><div className="stat-value">{nf(2).format(d.work_s)} s</div><div className="stat-hint">referentie-GPU-seconden</div></div>
              <div className="stat"><div className="stat-label">Kosten</div><div className="stat-value">{eur(d.cost_eur, 4)}</div><div className="stat-hint">fictief tarief</div></div>
            </div>
            <div>
              <h3 style={{ marginBottom: 8 }}>Waarom</h3>
              <ol className="steps">
                {d.steps.map((s, i) => <li key={i}>{s}</li>)}
              </ol>
            </div>
          </Card>
        )}
        {d && (
          <Card title="Alle kandidaten" subtitle="Elke locatie, met wat de router berekende of waarom ze afviel.">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Locatie</th><th>Relatie</th><th>Model</th>
                    <th className="num">Wachttijd</th><th className="num">Tol</th><th className="num">Kosten</th>
                    <th className="num">Bezetting na</th><th>Opmerking</th>
                  </tr>
                </thead>
                <tbody>
                  {d.candidates.map((c) => (
                    <tr key={c.site} className={c.site === d.site ? "chosen" : c.excluded.length ? "excluded" : ""}>
                      <td><span className="swatch" style={{ background: siteColor(c.site) }} />{c.site}</td>
                      <td>{RELATION_LABEL[c.relation] ?? c.relation}</td>
                      <td>{c.model || "–"}</td>
                      <td className="num">{c.excluded.length ? "–" : seconds(c.est_delay_s)}</td>
                      <td className="num">{c.excluded.length ? "–" : seconds(c.toll_s)}</td>
                      <td className="num">{c.excluded.length ? "–" : eur(c.cost_eur, 4)}</td>
                      <td className="num">{c.excluded.length ? "–" : pct(c.utilisation_after)}</td>
                      <td style={{ maxWidth: 360 }}>
                        {c.excluded.join("; ")}
                        {c.protected && <div>{c.protected}</div>}
                        {c.note && <div>{c.note}</div>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </div>
  );
}
