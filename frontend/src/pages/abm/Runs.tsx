// ABM runs: start a new calculation and choose which one the dashboard shows.
import { useEffect, useState } from "react";
import { abmApi, runLabel, type RunInfo } from "../../abm";
import { Card, ErrorBox, Field, Loading, PageIntro, Pill, Segmented, Takeaway } from "../../ui";

const DURATIONS = [
  { id: "168", label: "1 week", hint: "ongeveer 5 seconden" },
  { id: "672", label: "4 weken", hint: "ongeveer 20 seconden" },
  { id: "year", label: "Heel jaar", hint: "ongeveer 4 minuten" },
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

  return (
    <>
      <PageIntro question="Welke berekening bekijk je?">
        Elke berekening rekent dezelfde periode twee keer door: alleen lokaal en met delen. De uitkomst komt in een eigen map onder{" "}
        <code>results/abm/</code>, met een kopie van alle invoer, zodat je hem later precies kunt herhalen.
      </PageIntro>

      <Card title="Nieuwe berekening" subtitle="Het model draait als apart proces; je kunt intussen gewoon verder kijken.">
        <div className="row" style={{ gap: 24, flexWrap: "wrap", alignItems: "flex-end" }}>
          <Field label="Hoe lang?" info="Een kortere periode begint op 1 januari. Een heel jaar bevat ook de pieken rond de belastingaangifte in maart en april.">
            <Segmented value={duration} onChange={setDuration} options={DURATIONS.map((d) => ({ id: d.id, label: d.label }))} />
          </Field>
          <Field label="Deelplafond" info="Hoeveel van zijn capaciteit een organisatie per uur hoogstens aan alle anderen samen geeft. Standaard verschilt dat per locatie (25% tot 40%).">
            <Segmented value={shareMode} onChange={setShareMode} options={[{ id: "site", label: "Per locatie (standaard)" }, { id: "uniform", label: "Voor iedereen gelijk" }]} />
          </Field>
          {shareMode === "uniform" && (
            <Field label={`Plafond: ${share}%`}>
              <input type="range" min={0} max={100} step={5} value={share} onChange={(e) => setShare(Number(e.target.value))} style={{ width: 200, accentColor: "var(--accent)" }} />
            </Field>
          )}
          <button onClick={start} disabled={busy}>{busy ? "Starten…" : "Bereken"}</button>
        </div>
        <p className="note">Duur: {DURATIONS.find((d) => d.id === duration)?.hint}. Andere gedragsparameters pas je aan in <code>abm/config.yaml</code>.</p>
      </Card>

      <ErrorBox error={error} />
      <Card title="Berekeningen" subtitle="Nieuwste bovenaan. Klik op 'Bekijk' om het dashboard op die berekening te zetten.">
        {!runs ? <Loading /> : runs.length === 0 ? <p className="muted">Nog geen berekeningen. Start er hierboven een.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Berekening</th><th>Gestart</th><th>Status</th><th></th></tr></thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} className={r.id === active ? "chosen" : ""}>
                    <td><strong>{runLabel(r)}</strong><div className="muted" style={{ fontSize: 12 }}><code>{r.id}</code></div></td>
                    <td>{r.created?.replace("T", " ").slice(0, 16)}</td>
                    <td>
                      {r.status === "done" && <Pill tone="good">klaar</Pill>}
                      {r.status === "running" && <Pill tone="info">bezig{r.progress?.includes("local") ? " (lokaal klaar)" : ""}…</Pill>}
                      {r.status === "failed" && <Pill tone="bad">mislukt</Pill>}
                      {r.status === "failed" && r.log && r.log.length > 0 && <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>{r.log[r.log.length - 1]}</div>}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      {r.id === active ? <span className="muted">getoond</span> : (
                        <button className="ghost" disabled={r.status !== "done"} onClick={() => onSelect(r.id)}>Bekijk</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Takeaway>Vergelijk bijvoorbeeld een run met het standaard deelplafond met een run waarin iedereen maar 10% deelt: hoeveel meer werk wordt er dan geweigerd of te laat?</Takeaway>
      </Card>
    </>
  );
}
