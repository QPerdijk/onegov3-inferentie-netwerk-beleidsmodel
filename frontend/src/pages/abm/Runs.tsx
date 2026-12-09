// ABM runs: start a new calculation and choose which one the dashboard shows.
import { useEffect, useState } from "react";
import { MODES, MODE_COLOR, MODE_LABEL, abmApi, runLabel, type RunInfo } from "../../abm";
import { ErrorBox, Icon, Info, Loading } from "../../ui";

const DURATIONS = [
  { id: "168", label: "1 week", hint: "een paar seconden" },
  { id: "672", label: "4 weken", hint: "ongeveer een halve minuut" },
  { id: "year", label: "Heel jaar", hint: "ongeveer 5 minuten" },
];

export default function AbmRuns({ active, onSelect, onStarted }: { active: string | null; onSelect: (id: string) => void; onStarted: () => void }) {
  const [runs, setRuns] = useState<RunInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [duration, setDuration] = useState("168");
  const [shareMode, setShareMode] = useState<"site" | "uniform">("site");
  const [share, setShare] = useState(25);
  const [busy, setBusy] = useState(false);

  const load = () => abmApi.runs().then((r) => { setRuns(r.runs); setError(null); }).catch((e: Error) => setError(e.message));
  useEffect(() => {
    load();
    const t = window.setInterval(load, 3000);
    return () => window.clearInterval(t);
  }, []);

  const start = async () => {
    setBusy(true);
    try {
      const r = await abmApi.start({ hours: duration === "year" ? null : Number(duration), max_share: shareMode === "site" ? null : share / 100 });
      await load();
      onStarted();
      setError(null);
      localStorage.setItem("abm-pending", r.id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const visible = (runs ?? []).filter((r) => r.status !== "outdated");
  const outdated = (runs ?? []).length - visible.length;

  return (
    <div className="dash">
      <div className="rq-grid">
        <section className="card rq-form">
          <header className="card-head">
            <div>
              <h2>Nieuwe berekening<Info>Het model draait als apart proces; je kunt intussen verder kijken. Elke berekening krijgt een eigen map onder results/abm/ met een kopie van de invoer, zodat je hem later precies kunt herhalen.</Info></h2>
              <p className="muted">Dezelfde vraag, drie werelden</p>
            </div>
          </header>
          <div className="rq-field">
            <span>Hoe lang?</span>
            <div className="rq-chips">
              {DURATIONS.map((d) => <button key={d.id} className={duration === d.id ? "on" : ""} onClick={() => setDuration(d.id)}>{d.label}</button>)}
            </div>
          </div>
          <div className="rq-field">
            <span>Deelplafond<Info>Hoeveel van zijn capaciteit een overheid per uur hoogstens aan alle anderen samen geeft. Standaard verschilt dat per aanbieder (zie Organisaties).</Info></span>
            <div className="rq-chips">
              <button className={shareMode === "site" ? "on" : ""} onClick={() => setShareMode("site")}>Per aanbieder</button>
              <button className={shareMode === "uniform" ? "on" : ""} onClick={() => setShareMode("uniform")}>Voor iedereen gelijk</button>
            </div>
          </div>
          {shareMode === "uniform" && (
            <div className="rq-field">
              <span>Plafond: <strong style={{ color: "var(--ink)" }}>{share}%</strong></span>
              <input type="range" min={0} max={100} step={5} value={share} onChange={(e) => setShare(Number(e.target.value))} style={{ width: "100%", accentColor: "var(--accent)" }} />
            </div>
          )}
          <div className="run-go">
            <button onClick={start} disabled={busy}><Icon name="refresh" size={16} /> {busy ? "Starten…" : "Bereken"}</button>
            <span className="muted">Duurt {DURATIONS.find((d) => d.id === duration)?.hint}.</span>
          </div>
        </section>

        <section className="card">
          <header className="card-head"><div><h2>Wat wordt er berekend?</h2><p className="muted">Elke berekening rekent dezelfde periode drie keer door</p></div></header>
          <ol className="run-worlds">
            {MODES.map((m, i) => (
              <li key={m}>
                <span className="run-step" style={{ background: MODE_COLOR[m], color: m === "sharing" ? "#1b1640" : "#fff" }}>{i + 1}</span>
                <span><strong>{MODE_LABEL[m]}</strong><small className="muted">{m === "local" ? "Iedere overheid alleen op eigen GPU's." : m === "federation" ? "Overheden helpen elkaar, tegen kostprijs." : "Ook onderzoek en een EU-cloud, binnen de dataregels."}</small></span>
              </li>
            ))}
          </ol>
          <p className="muted" style={{ fontSize: 12.5, margin: 0 }}>Invoer: <code>abm/aanbieders.csv</code> en <code>abm/vraag.csv</code>. Alle getallen zijn fictief.</p>
        </section>
      </div>

      <ErrorBox error={error} />
      <section className="card">
        <header className="card-head">
          <div>
            <h2>Berekeningen</h2>
            <p className="muted">Nieuwste bovenaan{outdated > 0 ? ` · ${outdated} oude berekening${outdated > 1 ? "en" : ""} van een eerdere modelversie verborgen` : ""}</p>
          </div>
        </header>
        {!runs ? <Loading /> : visible.length === 0 ? <p className="muted">Nog geen berekeningen. Start er hierboven een.</p> : (
          <div className="run-list">
            {visible.map((r) => {
              const isActive = r.id === active;
              return (
                <div key={r.id} className={`run-row ${isActive ? "chosen" : ""}`}>
                  <span className={`run-dot ${r.status}`} />
                  <span className="run-main">
                    <strong>{runLabel(r)}</strong>
                    <small className="muted">{r.created?.replace("T", " ").slice(0, 16)} · <code>{r.id}</code></small>
                  </span>
                  <span className="run-progress">
                    {r.status === "running" && (
                      <>
                        {MODES.map((m) => <i key={m} title={MODE_LABEL[m]} style={{ background: r.progress?.includes(m) ? MODE_COLOR[m] : "rgba(255,255,255,0.1)" }} />)}
                        <small className="muted">bezig</small>
                      </>
                    )}
                    {r.status === "failed" && <small className="neg" title={r.log?.join("\n")}>mislukt{r.log?.length ? `: ${r.log[r.log.length - 1]}` : ""}</small>}
                  </span>
                  <span className="run-action">
                    {isActive ? <span className="muted">getoond</span> : <button className="ghost" disabled={r.status !== "done"} onClick={() => onSelect(r.id)}>Bekijk</button>}
                  </span>
                </div>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
