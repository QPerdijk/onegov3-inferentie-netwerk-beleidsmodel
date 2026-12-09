import { useCallback, useEffect, useMemo, useState, type ComponentType } from "react";
import { api, type Catalog, type Variant } from "./api";
import { AbmContext, abmApi, orgColorOf, runLabel, type AbmState, type RunDetail, type RunInfo } from "./abm";
import { AppContext, ErrorBox, Icon, Loading, SimulatedBadge, type IconName } from "./ui";
import AbmOverzicht from "./pages/abm/Overzicht";
import AbmCapaciteit from "./pages/abm/Capaciteit";
import AbmStromen from "./pages/abm/Stromen";
import AbmGeld from "./pages/abm/Geld";
import AbmOrganisaties from "./pages/abm/Organisaties";
import AbmRuns from "./pages/abm/Runs";
import Gateways from "./pages/Gateways";
import Jaar from "./pages/Jaar";

type Page = { id: string; group: string; icon: IconName; label: string; hint: string; kind: "abm" | "runs" | "starter"; component?: ComponentType };
const PAGES: Page[] = [
  { id: "overzicht", group: "Model", icon: "overview", label: "Overzicht", hint: "Wat levert delen op?", kind: "abm", component: AbmOverzicht },
  { id: "capaciteit", group: "Model", icon: "gpu", label: "Capaciteit", hint: "Hoe vol zit elke organisatie?", kind: "abm", component: AbmCapaciteit },
  { id: "stromen", group: "Model", icon: "route", label: "Werkstromen", hint: "Wie helpt wie, en waarom?", kind: "abm", component: AbmStromen },
  { id: "geld", group: "Model", icon: "settlement", label: "Geld", hint: "Wie betaalt wie?", kind: "abm", component: AbmGeld },
  { id: "organisaties", group: "Model", icon: "orgs", label: "Organisaties", hint: "Hoe gedraagt elke agent zich?", kind: "abm", component: AbmOrganisaties },
  { id: "runs", group: "Model", icon: "refresh", label: "Berekeningen", hint: "Nieuwe berekening starten of kiezen", kind: "runs" },
  { id: "gateways", group: "Starter-model", icon: "gateway", label: "Live gateways", hint: "HTTP-gateways van het starter-model", kind: "starter", component: Gateways },
  { id: "jaar", group: "Starter-model", icon: "calendar", label: "Jaarmodel", hint: "Het eerdere jaarmodel en de batchplanning", kind: "starter", component: Jaar },
];

function pageFromHash(): string {
  const id = window.location.hash.replace("#/", "").replace("#", "");
  return PAGES.find((p) => p.id === id)?.id ?? "overzicht";
}

export default function App() {
  const [page, setPage] = useState<string>(pageFromHash);
  const [runs, setRuns] = useState<RunInfo[] | null>(null);
  const [runId, setRunId] = useState<string | null>(() => localStorage.getItem("abm-run"));
  const [run, setRun] = useState<RunDetail | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [runsKey, setRunsKey] = useState(0);

  // The starter model (catalog, policy variants) is only needed by the two starter pages.
  const [variants, setVariants] = useState<Variant[]>([]);
  const [variant, setVariant] = useState<string>(() => localStorage.getItem("variant") ?? "basis");
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [starterError, setStarterError] = useState<string | null>(null);

  useEffect(() => {
    const onHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Runs: newest finished one unless the user picked another.
  useEffect(() => {
    abmApi
      .runs()
      .then((r) => {
        setRuns(r.runs);
        const done = r.runs.filter((x) => x.status === "done");
        if (!runId || !done.some((x) => x.id === runId)) setRunId(done[0]?.id ?? null);
      })
      .catch((e: Error) => setRunError(`De API is niet bereikbaar: ${e.message}. Start de backend (zie README).`));
  }, [runsKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // A run that was started from the Berekeningen page is shown as soon as it is finished.
  useEffect(() => {
    const pending = localStorage.getItem("abm-pending");
    if (!pending) return;
    const t = window.setInterval(() => {
      abmApi.run(pending).then((r) => {
        if (r.status !== "running") {
          localStorage.removeItem("abm-pending");
          setRunsKey((k) => k + 1);
          if (r.status === "done") setRunId(pending);
        }
      }).catch(() => localStorage.removeItem("abm-pending"));
    }, 3000);
    return () => window.clearInterval(t);
  }, [runsKey]);

  useEffect(() => {
    if (!runId) return;
    localStorage.setItem("abm-run", runId);
    setRun(null);
    abmApi
      .run(runId)
      .then((r) => {
        setRun(r);
        setRunError(null);
      })
      .catch((e: Error) => setRunError(e.message));
  }, [runId]);

  const current = PAGES.find((p) => p.id === page)!;
  const needsStarter = current.kind === "starter";

  useEffect(() => {
    if (!needsStarter) return;
    api.variants().then((r) => setVariants(r.variants)).catch((e: Error) => setStarterError(e.message));
  }, [needsStarter]);
  useEffect(() => {
    if (!needsStarter) return;
    localStorage.setItem("variant", variant);
    api.catalog(variant).then((c) => { setCatalog(c); setStarterError(null); }).catch((e: Error) => setStarterError(e.message));
  }, [variant, needsStarter]);

  const abmState = useMemo<AbmState | null>(() => {
    if (!run?.modes?.local || !run.modes.sharing || !run.inputs) return null;
    const inputs = run.inputs;
    const orgs = Object.keys(inputs.agents);
    return {
      run,
      inputs,
      local: run.modes.local,
      sharing: run.modes.sharing,
      orgs,
      orgName: (id: string) => inputs.agents[id]?.name ?? id,
      orgColor: orgColorOf,
    };
  }, [run]);

  const starterState = useMemo(() => {
    if (!catalog) return null;
    const orgs = new Map(catalog.network.organisations.map((o) => [o.id, o.name.replace(" (fictief)", "")]));
    const sites = new Map(catalog.network.sites.map((s) => [s.id, s.name.replace(" (fictief)", "")]));
    return { catalog, variant, orgName: (id: string) => orgs.get(id) ?? sites.get(id) ?? id, siteName: (id: string) => sites.get(id) ?? id };
  }, [catalog, variant]);

  const select = useCallback((id: string) => {
    setRunId(id);
    window.location.hash = "#/overzicht";
  }, []);

  const doneRuns = (runs ?? []).filter((r) => r.status === "done");
  const running = (runs ?? []).filter((r) => r.status === "running").length;
  const groups = [...new Set(PAGES.map((p) => p.group))];

  let body;
  if (current.kind === "runs") {
    body = <AbmRuns active={runId} onSelect={select} onStarted={() => setRunsKey((k) => k + 1)} />;
  } else if (current.kind === "starter") {
    const C = current.component!;
    body = (
      <>
        <ErrorBox error={starterError} />
        {starterState ? <AppContext.Provider value={starterState}><C key={`${page}-${variant}`} /></AppContext.Provider> : !starterError && <Loading />}
      </>
    );
  } else if (runs && doneRuns.length === 0) {
    body = (
      <div className="empty">
        <h2>Nog geen berekening</h2>
        <p className="muted">Start eerst een berekening van het model. Een week duurt een paar seconden.</p>
        <a className="next-card" href="#/runs" style={{ maxWidth: 320 }}><strong>Naar Berekeningen →</strong></a>
      </div>
    );
  } else {
    const C = current.component!;
    body = (
      <>
        <ErrorBox error={runError} />
        {abmState ? <AbmContext.Provider value={abmState}><C key={`${page}-${runId}`} /></AbmContext.Provider> : !runError && <Loading text="De berekening wordt geladen… (een heel jaar de eerste keer ongeveer 15 seconden)" />}
      </>
    );
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Icon name="network" size={20} /></div>
          <div>
            <div className="brand-title">Inferentie Netwerk</div>
            <div className="brand-sub">Agent-based model · OneGov #3</div>
          </div>
        </div>
        <nav>
          {groups.map((g) => (
            <div key={g} style={{ display: "contents" }}>
              <div className="nav-group">{g}</div>
              {PAGES.filter((p) => p.group === g).map((p) => (
                <a key={p.id} href={`#/${p.id}`} className={p.id === page ? "active" : ""} title={p.hint}>
                  <Icon name={p.icon} />
                  <span>{p.label}</span>
                  {p.id === "runs" && running > 0 && <span className="nav-badge">{running}</span>}
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          {run && (
            <div className="side-card">
              <strong style={{ color: "var(--ink)" }}>Getoonde berekening</strong>
              <div className="kvrow"><span>Periode</span><strong>{runLabel(run).split(" · ")[0]}</strong></div>
              <div className="kvrow"><span>Deelplafond</span><strong>{run.max_share === null ? "per locatie" : `${Math.round(run.max_share * 100)}%`}</strong></div>
              <div className="kvrow"><span>Seed</span><strong>{run.inputs?.seed ?? run.seed ?? "–"}</strong></div>
            </div>
          )}
          <SimulatedBadge />
          <p>Vier fictieve organisaties als agents (Mesa). Routering, prioriteit en verrekening zijn expliciete regels, geen AI-beslissingen.</p>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div className="topbar-title">
            <h1>{current.label}</h1>
            <SimulatedBadge />
          </div>
          <div className="topbar-right">
            {current.kind === "starter" ? (
              <div className="variant-picker">
                <label htmlFor="variant">Beleidsvariant (starter)</label>
                <select id="variant" value={variant} onChange={(e) => setVariant(e.target.value)}>
                  {variants.map((v) => <option key={v.id} value={v.id}>{v.name}</option>)}
                </select>
              </div>
            ) : (
              doneRuns.length > 0 && (
                <div className="variant-picker">
                  <label htmlFor="run">Berekening</label>
                  <select id="run" value={runId ?? ""} onChange={(e) => setRunId(e.target.value)}>
                    {doneRuns.map((r) => <option key={r.id} value={r.id}>{runLabel(r)} · {r.created?.slice(5, 16).replace("T", " ")}</option>)}
                  </select>
                  <a href="#/runs" className="ghost-link" title="Nieuwe berekening starten">+ Nieuw</a>
                </div>
              )
            )}
          </div>
        </header>
        {body}
      </main>
    </div>
  );
}
