import { useEffect, useState } from "react";
import { gatewaysApi, type Call, type ChatBody, type ChatResult, type FederationState } from "../api";
import { Card, ErrorBox, Loading, OUTCOME_LABEL, Pill, pct, siteColor, useApp } from "../ui";

const DEMO_TEXT = "Vat dit dossier samen. ".repeat(200);

// Steps that show the federation at work, in the spirit of examples/federation_demo.py.
type Step = { label: string; explain: string; setup?: { org: string; loads: Record<string, number> }[]; freeze?: string[]; chat: Partial<ChatBody> };
const STEPS: Step[] = [
  {
    label: "1. Rustig moment",
    explain: "De gemeenten hebben geen middelgroot model. Hun gateway vraagt de status van de anderen op en stuurt de aanvraag naar een partner.",
    chat: { org: "gemeenten", data_class: "vertrouwelijk", tier: "interactief", task: "chat" },
  },
  {
    label: "2. Geen dataklasse",
    explain: "Zonder X-Data-Class weigert de eigen gateway direct (fail closed). Er gaat niets het netwerk op.",
    chat: { org: "gemeenten", data_class: null, tier: "interactief", task: "chat" },
  },
  {
    label: "3. Uitvoering vol",
    explain: "De uitvoeringsorganisatie zit op 95% en publiceert dat. De provincie ziet het en kiest een andere route of weigert.",
    setup: [{ org: "uitvoering", loads: { "uvo-rc1": 0.95 } }],
    chat: { org: "provincie", data_class: "vertrouwelijk", tier: "interactief", task: "analyse" },
  },
  {
    label: "4. Verouderde status",
    explain: "De uitvoeringsorganisatie publiceert een rustige status maar is intussen vol. Haar externe gateway controleert zelf opnieuw en weigert (429). De provincie probeert de volgende kandidaat.",
    freeze: ["uitvoering"],
    setup: [{ org: "uitvoering", loads: { "uvo-rc1": 0.95 } }],
    chat: { org: "provincie", data_class: "vertrouwelijk", tier: "interactief", task: "analyse" },
  },
  {
    label: "5. Kritiek mag altijd",
    explain: "Zelfde drukte, maar nu kritiek: de 10% solidariteitsreserve laat het werk toch toe.",
    setup: [{ org: "uitvoering", loads: { "uvo-rc1": 0.95 } }],
    chat: { org: "provincie", data_class: "vertrouwelijk", tier: "kritiek", task: "analyse" },
  },
  {
    label: "6. Fiscale data",
    explain: "Bijzondere data verlaat de eigen organisatie nooit, ook niet als de eigen locatie overvol is. Er gaat geen aanvraag naar een partner.",
    setup: [{ org: "uitvoering", loads: { "uvo-rc1": 3.0 } }],
    chat: { org: "uitvoering", data_class: "bijzonder", tier: "interactief", task: "classificeren" },
  },
];

function laneOf(id: string, lanes: string[]): number {
  return id.startsWith("app:") ? 0 : lanes.indexOf(id);
}

function Flow({ calls, lanes, labels, sublabels }: { calls: Call[]; lanes: string[]; labels: string[]; sublabels: string[] }) {
  const W = 1000;
  const rowH = 52;
  const top = 56;
  const x = (i: number) => ((i + 0.5) / lanes.length) * W;
  const H = top + calls.length * rowH + 16;
  return (
    <div className="table-wrap">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", minWidth: 720 }} role="img" aria-label="Berichtenstroom tussen de gateways">
        <defs>
          {["ok", "bad", "muted"].map((k) => (
            <marker key={k} id={`arrow-${k}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" fill={k === "ok" ? "#53c556" : k === "bad" ? "#f07071" : "#7d879d"} />
            </marker>
          ))}
        </defs>
        {lanes.map((l, i) => (
          <g key={l}>
            <rect x={x(i) - 92} y={4} width={184} height={40} rx={7} fill={i === 0 ? "rgba(251,179,21,0.10)" : "#172036"} stroke={i === 0 ? "rgba(251,179,21,0.35)" : "rgba(124,108,242,0.35)"} />
            <text x={x(i)} y={21} textAnchor="middle" fontSize={12.5} fontWeight={600} fill="#e8ecf5">{labels[i]}</text>
            <text x={x(i)} y={36} textAnchor="middle" fontSize={11} fill="#7d879d">{sublabels[i]}</text>
            <line x1={x(i)} x2={x(i)} y1={44} y2={H} stroke="rgba(255,255,255,0.12)" strokeDasharray="4 4" />
          </g>
        ))}
        {calls.map((c, n) => {
          const a = laneOf(c.from, lanes);
          const b = laneOf(c.to, lanes);
          const y = top + n * rowH + 26;
          const isStatus = c.path.endsWith("/status");
          const ok = c.status >= 200 && c.status < 300;
          const kind = isStatus ? "muted" : ok ? "ok" : "bad";
          const color = kind === "ok" ? "#53c556" : kind === "bad" ? "#f07071" : "#7d879d";
          const x1 = x(a) + (b > a ? 6 : -6);
          const x2 = x(b) + (b > a ? -6 : 6);
          const mid = (x(a) + x(b)) / 2;
          return (
            <g key={n}>
              <text x={mid} y={y - 18} textAnchor="middle" fontSize={12} fill="#e8ecf5">
                {n + 1}. {c.method} {c.path}
              </text>
              <line x1={x1} x2={x2} y1={y} y2={y} stroke={color} strokeWidth={2} strokeDasharray={isStatus ? "5 4" : undefined} markerEnd={`url(#arrow-${kind})`} />
              <text x={mid} y={y + 15} textAnchor="middle" fontSize={11} fill={color}>
                HTTP {c.status || "geen verbinding"}{c.summary ? ` · ${c.summary.length > 70 ? c.summary.slice(0, 68) + "…" : c.summary}` : ""}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default function Gateways() {
  const { catalog, variant, orgName } = useApp();
  const { policy, network } = catalog;
  const [state, setState] = useState<FederationState | null>(null);
  const [result, setResult] = useState<ChatResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [explain, setExplain] = useState<string | null>(null);
  const [body, setBody] = useState<ChatBody>({
    variant,
    org: "gemeenten",
    data_class: "vertrouwelijk",
    tier: "interactief",
    task: "chat",
    text: DEMO_TEXT,
    max_tokens: 400,
    model: "auto",
  });

  const run = async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
    setBusy(true);
    try {
      const r = await fn();
      setError(null);
      return r;
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    run(() => gatewaysApi.state(variant)).then((s) => s && setState(s));
  }, [variant]); // eslint-disable-line react-hooks/exhaustive-deps

  const send = async (b: ChatBody = body) => {
    const r = await run(() => gatewaysApi.chat({ ...b, variant }));
    if (r) {
      setResult(r);
      setState(r.state);
    }
  };

  const playStep = async (step: Step) => {
    await run(async () => {
      let s = await gatewaysApi.reset(variant);
      for (const org of step.freeze ?? []) s = await gatewaysApi.freeze(variant, org, true);
      for (const l of step.setup ?? []) s = await gatewaysApi.load(variant, l.org, l.loads);
      setState(s);
      return s;
    });
    const next = { ...body, ...step.chat, text: DEMO_TEXT } as ChatBody;
    setBody(next);
    setExplain(step.explain);
    await send(next);
  };

  const lanes = ["app", ...network.organisations.map((o) => o.id)];
  const appOrg = result?.org ?? body.org;
  const short = (id: string) => {
    const name = orgName(id);
    return name.length > 22 ? id : name;
  };
  const labels = ["Applicatie", ...network.organisations.map((o) => short(o.id))];
  const sublabels = [`van ${short(appOrg)}`, ...network.organisations.map(() => "gateway")];
  const d = result?.decision;

  return (
    <>
      <Card
        title="Federatie van gateways"
        subtitle="Vier echte HTTP-gateways, één per organisatie, die elkaar aanroepen. Intern routeert elke gateway voor de eigen gebruikers; extern controleert hij zijn eigen regels opnieuw en mag weigeren."
        actions={
          <div className="row">
            <span className="muted">Demo-klok: {Math.round((state?.clock_s ?? 0) / 60)} min</span>
            <button className="ghost" disabled={busy} onClick={() => run(() => gatewaysApi.advance(variant, 60)).then((s) => s && setState(s))}>+1 min</button>
            <button className="ghost" disabled={busy} onClick={() => run(() => gatewaysApi.advance(variant, 900)).then((s) => s && setState(s))}>+15 min</button>
            <button className="ghost" disabled={busy} onClick={() => run(() => gatewaysApi.reset(variant)).then((s) => { if (s) { setState(s); setResult(null); setExplain(null); } })}>Reset</button>
          </div>
        }
      >
        {!state && <Loading />}
        {state && (
          <div className="grid two">
            {state.gateways.map((g) => (
              <div key={g.org} className="org-card">
                <div className="row" style={{ justifyContent: "space-between" }}>
                  <div>
                    <strong>Gateway {orgName(g.org)}</strong>
                    <div className="muted"><code>{g.url}</code></div>
                  </div>
                  <label className="row" style={{ fontSize: 12, gap: 6 }} title="De gateway blijft de huidige status publiceren, ook als de bezetting verandert">
                    <input type="checkbox" checked={g.status_frozen} disabled={busy}
                      onChange={(e) => run(() => gatewaysApi.freeze(variant, g.org, e.target.checked)).then((s) => s && setState(s))} />
                    status bevriezen
                  </label>
                </div>
                {Object.entries(g.own).map(([sid, st]) => (
                  <div key={sid} className="slider" style={{ gridTemplateColumns: "100px 1fr 120px" }}>
                    <span><span className="swatch" style={{ background: siteColor(sid) }} />{sid}</span>
                    <input type="range" min={0} max={1.5} step={0.05} value={st.utilisation ?? 0} disabled={busy}
                      onChange={(e) => run(() => gatewaysApi.load(variant, g.org, { [sid]: Number(e.target.value) })).then((s) => s && setState(s))} />
                    <span className="val">
                      {pct(st.utilisation)}
                      {g.status_frozen && <> · publiceert {pct(g.published[sid]?.utilisation)}</>}
                    </span>
                  </div>
                ))}
                {Object.keys(g.own).length === 0 && <p className="muted">Geen eigen locatie.</p>}
              </div>
            ))}
          </div>
        )}
        <p className="note">
          Onderzoek en commercieel worden door elke gateway apart nagebootst. Er is geen authenticatie tussen de gateways; in een echte federatie hoort daar wederzijdse TLS of een vertrouwensraamwerk bij.
        </p>
      </Card>

      <Card title="Demo in stappen" subtitle="Elke stap zet de federatie terug, stelt de bezetting in en stuurt één aanvraag.">
        <div className="pills">
          {STEPS.map((s) => (
            <button key={s.label} className="ghost" disabled={busy} style={{ padding: "5px 12px" }} onClick={() => playStep(s)}>{s.label}</button>
          ))}
        </div>
        {explain && <p>{explain}</p>}
      </Card>

      <div className="grid side">
        <Card title="Aanvraag van een applicatie" subtitle="Gaat naar de interne gateway van de eigen organisatie (OpenAI-compatibel)">
          <div className="form">
            <div className="field">
              <label>Organisatie</label>
              <select value={body.org} onChange={(e) => setBody({ ...body, org: e.target.value })}>
                {network.organisations.map((o) => <option key={o.id} value={o.id}>{orgName(o.id)}</option>)}
              </select>
            </div>
            <div className="grid two">
              <div className="field">
                <label>X-Data-Class</label>
                <select value={body.data_class ?? ""} onChange={(e) => setBody({ ...body, data_class: e.target.value || null })}>
                  <option value="">(ontbreekt)</option>
                  {policy.data_classes.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label>X-Tier</label>
                <select value={body.tier} onChange={(e) => setBody({ ...body, tier: e.target.value })}>
                  {policy.tiers.map((t) => <option key={t.id} value={t.id}>{t.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label>X-Task</label>
                <select value={body.task} onChange={(e) => setBody({ ...body, task: e.target.value })}>
                  {catalog.tasks.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div className="field">
                <label>max_tokens</label>
                <input type="number" min={1} value={body.max_tokens} onChange={(e) => setBody({ ...body, max_tokens: Number(e.target.value) })} />
              </div>
            </div>
            <p className="note">Bericht: een fictief dossier van ongeveer {Math.round(body.text.length / 4)} tokens.</p>
            <button disabled={busy} onClick={() => { setExplain(null); send(); }}>Versturen</button>
          </div>
        </Card>

        <div className="grid">
          <ErrorBox error={error} />
          {result && (
            <Card title="Antwoord" subtitle="Wat de applicatie terugkrijgt van haar eigen gateway">
              <div className={`decision-head ${result.status === 200 ? "" : "none"}`}>
                <div>
                  <div className="big">HTTP {result.status}{result.response_headers["X-Route-Site"] ? ` · ${result.response_headers["X-Route-Site"]}` : ""}</div>
                  <div className="muted">
                    {Object.entries(result.response_headers)
                      .filter(([k]) => k.startsWith("X-Route") || k === "X-Simulated" || k === "Retry-After")
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(" · ")}
                  </div>
                </div>
                {result.response_headers["X-Route-Outcome"] && (
                  <div style={{ marginLeft: "auto" }}>
                    <Pill tone={result.status === 200 ? "good" : "bad"}>{OUTCOME_LABEL[result.response_headers["X-Route-Outcome"]] ?? result.response_headers["X-Route-Outcome"]}</Pill>
                  </div>
                )}
              </div>
              <pre className="yaml">{JSON.stringify(result.response, null, 2)}</pre>
            </Card>
          )}
        </div>
      </div>

      {result && (
        <Card title="Berichtenstroom" subtitle="Elke HTTP-aanroep in volgorde. Grijs gestreept: status opvragen. Groen: geaccepteerd. Rood: geweigerd.">
          <Flow calls={result.calls} lanes={lanes} labels={labels} sublabels={sublabels} />
        </Card>
      )}

      {d && (
        <Card title="Routeringsbesluit van de eigen gateway" subtitle={`Op te vragen bij de gateway via /decisions/${d.request_id}`}>
          <ol className="steps">{d.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
        </Card>
      )}

      {state && state.history.length > 0 && (
        <Card title="Logboek" subtitle="De laatste aanvragen in deze federatie">
          <div className="table-wrap">
            <table>
              <thead><tr><th>Besluit</th><th>Organisatie</th><th>Dataklasse</th><th>Urgentie</th><th>Taak</th><th className="num">HTTP</th><th>Uitkomst</th><th>Locatie</th><th className="num">Aanroepen</th></tr></thead>
              <tbody>
                {state.history.map((h, i) => (
                  <tr key={i}>
                    <td><code>{h.decision_id ?? "–"}</code></td>
                    <td>{orgName(h.org)}</td>
                    <td>{h.data_class ?? <span className="neg">ontbreekt</span>}</td>
                    <td>{h.tier}</td>
                    <td>{h.task}</td>
                    <td className={`num ${h.status === 200 ? "pos" : "neg"}`}>{h.status}</td>
                    <td>{h.outcome ? OUTCOME_LABEL[h.outcome] ?? h.outcome : "–"}</td>
                    <td>{h.site || "–"}</td>
                    <td className="num">{h.calls}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
