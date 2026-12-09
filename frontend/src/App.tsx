import { useCallback, useEffect, useMemo, useState } from "react";
import { api, gatewaysApi, type Catalog, type Variant } from "./api";
import { AppContext, ErrorBox, Icon, Loading, SimulatedBadge, type IconName } from "./ui";
import Overzicht from "./pages/Overzicht";
import Netwerk from "./pages/Netwerk";
import Routeer from "./pages/Routeer";
import Gateways from "./pages/Gateways";
import Scenario from "./pages/Scenario";
import Verrekening from "./pages/Verrekening";
import Regels from "./pages/Regels";
import Jaar from "./pages/Jaar";

const PAGES = [
  { id: "overzicht", group: null, icon: "overview", label: "Overzicht", hint: "Het netwerk in één oogopslag", component: Overzicht },
  { id: "netwerk", group: "Federatie", icon: "network", label: "Netwerk", hint: "Wie heeft welke capaciteit", component: Netwerk },
  { id: "gateways", group: "Federatie", icon: "gateway", label: "Gateways", hint: "De federatie aan het werk", component: Gateways },
  { id: "routeer", group: "Routering", icon: "route", label: "Routeer", hint: "Waarom gaat een aanvraag ergens heen", component: Routeer },
  { id: "regels", group: "Routering", icon: "rules", label: "Regels", hint: "Beleid en varianten", component: Regels },
  { id: "scenario", group: "Analyse", icon: "scenario", label: "Scenario", hint: "Een dag afspelen", component: Scenario },
  { id: "verrekening", group: "Analyse", icon: "settlement", label: "Verrekening", hint: "Wie levert, wie betaalt", component: Verrekening },
  { id: "jaar", group: "Analyse", icon: "calendar", label: "Jaar", hint: "Een heel jaar, met pieken", component: Jaar },
] as const;
type PageId = (typeof PAGES)[number]["id"];

function pageFromHash(): PageId {
  const id = window.location.hash.replace("#/", "").replace("#", "");
  return (PAGES.find((p) => p.id === id)?.id ?? "overzicht") as PageId;
}

export default function App() {
  const [page, setPage] = useState<PageId>(pageFromHash);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [variant, setVariant] = useState<string>(() => localStorage.getItem("variant") ?? "basis");
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [online, setOnline] = useState<{ up: number; total: number } | null>(null);

  useEffect(() => {
    const onHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    api
      .variants()
      .then((r) => {
        setVariants(r.variants);
        if (!r.variants.some((v) => v.id === variant)) setVariant("basis");
      })
      .catch((e: Error) => setError(`De API is niet bereikbaar: ${e.message}. Start de backend (zie README).`));
  }, [reloadKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    localStorage.setItem("variant", variant);
    setCatalog(null);
    api
      .catalog(variant)
      .then((c) => {
        setCatalog(c);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [variant, reloadKey]);

  // Live status for the sidebar: how many gateways answer.
  useEffect(() => {
    let alive = true;
    const poll = () =>
      gatewaysApi
        .state(variant)
        .then((s) => alive && setOnline({ up: s.gateways.length, total: s.gateways.length }))
        .catch(() => alive && setOnline({ up: 0, total: 4 }));
    poll();
    const t = window.setInterval(poll, 15000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, [variant, reloadKey]);

  const reload = useCallback(async () => {
    try {
      await api.reload();
      setReloadKey((k) => k + 1);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const state = useMemo(() => {
    if (!catalog) return null;
    const orgs = new Map(catalog.network.organisations.map((o) => [o.id, o.name.replace(" (fictief)", "")]));
    const sites = new Map(catalog.network.sites.map((s) => [s.id, s.name.replace(" (fictief)", "")]));
    return {
      catalog,
      variant,
      orgName: (id: string) => orgs.get(id) ?? sites.get(id) ?? id,
      siteName: (id: string) => sites.get(id) ?? id,
    };
  }, [catalog, variant]);

  const current = PAGES.find((p) => p.id === page)!;
  const Page = current.component;
  const activeVariant = variants.find((v) => v.id === variant);

  const groups: (string | null)[] = [];
  for (const p of PAGES) if (!groups.includes(p.group)) groups.push(p.group);

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-logo"><Icon name="network" size={20} /></div>
          <div>
            <div className="brand-title">Inferentie Netwerk</div>
            <div className="brand-sub">Gedeelde AI-rekenkracht · OneGov #3</div>
          </div>
        </div>
        <nav>
          {groups.map((g) => (
            <div key={g ?? "top"} style={{ display: "contents" }}>
              {g && <div className="nav-group">{g}</div>}
              {PAGES.filter((p) => p.group === g).map((p) => (
                <a key={p.id} href={`#/${p.id}`} className={p.id === page ? "active" : ""} title={p.hint}>
                  <Icon name={p.icon as IconName} />
                  <span>{p.label}</span>
                </a>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="side-card">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <strong style={{ color: "var(--ink)" }}>Federatie</strong>
              {online && online.up > 0 ? (
                <span className="row" style={{ gap: 6, color: "var(--good)" }}><span className="dot live" />Actief</span>
              ) : (
                <span className="row" style={{ gap: 6, color: "var(--bad)" }}><span className="dot down" />Niet bereikbaar</span>
              )}
            </div>
            <div className="kvrow"><span>Gateways online</span><strong>{online ? `${online.up}/${online.total}` : "–"}</strong></div>
            <div className="kvrow"><span>Beleid</span><strong>{activeVariant?.name ?? variant}</strong></div>
          </div>
          <SimulatedBadge />
          <p>Fictieve organisaties, capaciteit en vraag. Routering, prioriteit en verrekening zijn expliciete regels, geen AI-beslissingen.</p>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div className="topbar-title">
            <h1>{current.label}</h1>
            <span className="sep" />
            <p>{current.hint}</p>
          </div>
          <div className="topbar-right">
            <div className="variant-picker">
              <label htmlFor="variant">Beleidsvariant</label>
              <select id="variant" value={variant} onChange={(e) => setVariant(e.target.value)}>
                {variants.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
              <button className="ghost" onClick={reload} title="YAML opnieuw inlezen na een wijziging" aria-label="YAML opnieuw inlezen">
                <Icon name="refresh" size={16} />
              </button>
            </div>
          </div>
        </header>

        {activeVariant && activeVariant.id !== "basis" && <p className="variant-note">Variant actief: {activeVariant.description}</p>}

        <div className="sim-banner">
          <SimulatedBadge /> Alles op deze pagina is gesimuleerd. Er is geen live koppeling met echte organisaties.
        </div>

        <ErrorBox error={error} />
        {state ? (
          <AppContext.Provider value={state}>
            <Page key={`${page}-${variant}-${reloadKey}`} />
          </AppContext.Provider>
        ) : (
          !error && <Loading />
        )}
      </main>
    </div>
  );
}
