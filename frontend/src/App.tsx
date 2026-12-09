import { useCallback, useEffect, useMemo, useState } from "react";
import { api, type Catalog, type Variant } from "./api";
import { AppContext, ErrorBox, Loading, SimulatedBadge } from "./ui";
import Netwerk from "./pages/Netwerk";
import Routeer from "./pages/Routeer";
import Gateways from "./pages/Gateways";
import Scenario from "./pages/Scenario";
import Verrekening from "./pages/Verrekening";
import Regels from "./pages/Regels";
import Jaar from "./pages/Jaar";

const PAGES = [
  { id: "netwerk", label: "Netwerk", hint: "Wie heeft welke capaciteit", component: Netwerk },
  { id: "routeer", label: "Routeer", hint: "Waarom gaat een aanvraag ergens heen", component: Routeer },
  { id: "gateways", label: "Gateways", hint: "De federatie aan het werk", component: Gateways },
  { id: "scenario", label: "Scenario", hint: "Een dag afspelen", component: Scenario },
  { id: "verrekening", label: "Verrekening", hint: "Wie levert, wie betaalt", component: Verrekening },
  { id: "jaar", label: "Jaar", hint: "Een heel jaar, met pieken", component: Jaar },
  { id: "regels", label: "Regels", hint: "Beleid en varianten", component: Regels },
] as const;
type PageId = (typeof PAGES)[number]["id"];

function pageFromHash(): PageId {
  const id = window.location.hash.replace("#/", "").replace("#", "");
  return (PAGES.find((p) => p.id === id)?.id ?? "netwerk") as PageId;
}

export default function App() {
  const [page, setPage] = useState<PageId>(pageFromHash);
  const [variants, setVariants] = useState<Variant[]>([]);
  const [variant, setVariant] = useState<string>(() => localStorage.getItem("variant") ?? "basis");
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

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

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <img src="/favicon.svg" alt="" width={28} height={28} />
          <div>
            <div className="brand-title">Inferentie Netwerk</div>
            <div className="brand-sub">OneGov #3 prototype</div>
          </div>
        </div>
        <nav>
          {PAGES.map((p) => (
            <a key={p.id} href={`#/${p.id}`} className={p.id === page ? "active" : ""}>
              <span>{p.label}</span>
              <small>{p.hint}</small>
            </a>
          ))}
        </nav>
        <div className="sidebar-foot">
          <SimulatedBadge />
          <p>Fictieve organisaties, capaciteit en vraag. Routing, prioriteit en verrekening zijn expliciete regels, geen AI-beslissingen.</p>
        </div>
      </aside>

      <main>
        <header className="topbar">
          <div>
            <h1>{current.label}</h1>
            <p className="muted">{current.hint}</p>
          </div>
          <div className="variant-picker">
            <label htmlFor="variant">Beleidsvariant</label>
            <div className="row">
              <select id="variant" value={variant} onChange={(e) => setVariant(e.target.value)}>
                {variants.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </select>
              <button className="ghost" onClick={reload} title="YAML opnieuw inlezen na een wijziging">
                ↻
              </button>
            </div>
            {activeVariant && activeVariant.id !== "basis" && <small className="muted">{activeVariant.description}</small>}
          </div>
        </header>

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
