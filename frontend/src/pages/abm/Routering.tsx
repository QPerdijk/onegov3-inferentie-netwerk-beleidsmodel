// How a request is routed in the ABM (criteria M2, auditability S1): build a request and see every check
// per provider. The checks mirror abm/agents.py (accepts, publish_offer) and abm/model.py (Router).
import { useMemo, useState, type ReactNode } from "react";
import { KIND_LABEL, MODES, MODE_COLOR, MODE_LABEL, MODEL_LABEL, PROPERTY_LABEL, RELATION_LABEL, useAbm, type AbmMode } from "../../abm";
import { Icon, Info, eur, nf, pct } from "../../ui";

type Check = { key: string; ok: boolean | null; text: string };
type Row = { org: string; checks: Check[]; allowed: boolean; usable: boolean; inWorld: boolean; perRef: number };

const TASK_LABEL: Record<string, string> = {
  zoeken: "Zoeken", classificeren: "Classificeren", samenvatten: "Samenvatten", chat: "Chat", vertalen: "Vertalen", analyse: "Analyse",
};
const COLUMNS = [
  { key: "world", label: "Doet mee", info: "Bij 'ieder voor zich' alleen de eigen organisatie; bij 'overheden delen' alleen overheden." },
  { key: "model", label: "Heeft het model", info: "De taak bepaalt welk model nodig is." },
  { key: "data", label: "Gegevens mogen erheen", info: "Vertrouwelijk blijft binnen de overheid, bijzonder bij de eigen organisatie. Naar de markt alleen met EU-recht, geen opslag en (bij intern) geen training." },
  { key: "accepts", label: "Neemt het aan", info: "Elke aanbieder kiest zelf welke gegevens en welke urgentie ze van anderen aanneemt." },
  { key: "room", label: "Heeft nu ruimte", info: "Eigen GPU's: vrij of vol. Een ander biedt hoogstens zijn deelplafond aan, en minder als zijn eigen werk druk is." },
] as const;

function Chip<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { id: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="rq-field">
      <span>{label}</span>
      <div className="rq-chips" role="radiogroup" aria-label={label}>
        {options.map((o) => (
          <button key={o.id} role="radio" aria-checked={value === o.id} className={value === o.id ? "on" : ""} onClick={() => onChange(o.id)}>{o.label}</button>
        ))}
      </div>
    </div>
  );
}

export default function AbmRoutering() {
  const { inputs, orgs, providers, orgName, orgColor } = useAbm();
  const tasks = useMemo(() => [...new Set(inputs.task_models.map((t) => t.task))], [inputs]);
  const [mode, setMode] = useState<AbmMode>("sharing");
  const [owner, setOwner] = useState(orgs.includes("gemeenten") ? "gemeenten" : orgs[0]);
  const [task, setTask] = useState(tasks.includes("analyse") ? "analyse" : tasks[0] ?? "chat");
  const [dataClass, setDataClass] = useState("intern");
  const [tier, setTier] = useState("batch");
  const [ownFull, setOwnFull] = useState<"vrij" | "vol">("vrij");
  const [othersBusy, setOthersBusy] = useState<"rustig" | "druk">("rustig");
  const [daytime, setDaytime] = useState<"dag" | "nacht">("dag");
  const [hover, setHover] = useState<{ x: number; y: number; body: ReactNode } | null>(null);

  const modelClass = inputs.task_models.find((r) => r.task === task)?.model_class ?? "middel";
  const dc = inputs.data_classes.find((d) => d.id === dataClass)!;
  const tierInfo = inputs.tiers.find((t) => t.id === tier);
  const modelName = MODEL_LABEL[modelClass] ?? modelClass;
  const hour = daytime === "dag" ? 11 : 23;

  const rows: Row[] = providers.map((p) => {
    const a = inputs.agents[p];
    const own = p === owner;
    const relation = own ? "eigen" : a.kind === "overheid" ? "federatie" : a.kind;
    const inWorld = mode === "sharing" || (mode === "federation" ? a.kind === "overheid" : own);
    const checks: Check[] = [];
    checks.push({ key: "world", ok: inWorld, text: inWorld ? (own ? "eigen organisatie" : RELATION_LABEL[relation]) : `niet bij '${MODE_LABEL[mode].toLowerCase()}'` });

    const hasModel = a.model_classes.includes(modelClass);
    checks.push({ key: "model", ok: inWorld ? hasModel : null, text: hasModel ? modelName : `geen ${modelName}` });

    let dataOk = dc.allowed_relations.includes(relation);
    let dataText = dataOk ? (own ? "eigen organisatie" : `${dc.label.toLowerCase()} mag naar ${RELATION_LABEL[relation]}`) : `${dc.label.toLowerCase()} mag niet naar ${RELATION_LABEL[relation]}`;
    if (dataOk && relation === "commercieel") {
      const missing = dc.commercial_requires.filter((r) => !a.properties.includes(r));
      if (missing.length) {
        dataOk = false;
        dataText = `waarborg ontbreekt: ${missing.map((m) => PROPERTY_LABEL[m] ?? m).join(", ")}`;
      } else if (dc.commercial_requires.length) {
        dataText = `waarborgen: ${dc.commercial_requires.map((m) => PROPERTY_LABEL[m] ?? m).join(", ")}`;
      }
    }
    const reach = inWorld && hasModel;
    checks.push({ key: "data", ok: reach ? dataOk : null, text: dataText });

    let accepts = true;
    let acceptText = "eigen werk";
    if (!own) {
      const accData = a.accepts_from_others.data_classes.includes(dataClass);
      const accTier = a.accepts_from_others.tiers.includes(tier);
      accepts = accData && accTier;
      acceptText = !accData ? `neemt geen ${dc.label.toLowerCase()} aan` : !accTier ? `neemt geen ${tierInfo?.label.toLowerCase()} werk aan` : "ja";
    }
    checks.push({ key: "accepts", ok: reach && dataOk ? accepts : null, text: acceptText });
    const allowed = inWorld && hasModel && dataOk && accepts;

    // Capacity this hour: the availability window first, then the sharing offer.
    const share = a.window && hour >= a.window.start && hour < a.window.end ? a.window.share : 1;
    const cap = a.capacity_ref_per_hour * share;
    let free: boolean;
    let freeText: string;
    if (own) {
      free = ownFull === "vrij";
      freeText = free ? "eigen GPU's hebben ruimte" : "eigen GPU's zitten vol";
    } else {
      const ownWork = a.kind === "overheid" && othersBusy === "druk" ? cap : 0;
      const offer = Math.min(cap * a.max_share, Math.max(0, cap - ownWork * a.own_protection));
      free = offer > 1e-9;
      freeText = share === 0 && a.window ? `${a.window.start}:00–${a.window.end}:00 niet beschikbaar` : free ? `biedt ${nf(1).format(offer)} rekenuur per uur aan` : "biedt niets aan: eigen werk gaat voor";
    }
    checks.push({ key: "room", ok: allowed ? free : null, text: allowed ? freeText : "niet van belang" });
    return { org: p, checks, allowed, usable: allowed && free, inWorld, perRef: own ? 0 : a.rate_eur_per_gpu_hour / a.speed_factor };
  });

  // Router.choose: own capacity first; otherwise the lowest cost per reference GPU-hour.
  const ownRow = rows.find((r) => r.org === owner)!;
  const options = rows.filter((r) => r.org !== owner && r.usable).sort((a, b) => a.perRef - b.perRef);
  const anyAllowed = rows.some((r) => r.allowed);
  const chosen = ownRow.usable ? owner : options[0]?.org ?? null;
  const outcome = chosen === owner ? "lokaal" : chosen ? "elders" : anyAllowed ? "wacht" : "geweigerd";
  const chosenAgent = chosen ? inputs.agents[chosen] : null;

  const headline = {
    lokaal: <>Blijft bij {orgName(owner)}</>,
    elders: <>Gaat naar <span style={{ color: chosen ? orgColor(chosen) : undefined }}>{chosen && orgName(chosen)}</span></>,
    wacht: <>Wacht een uur</>,
    geweigerd: <>Geweigerd</>,
  }[outcome];
  const why = {
    lokaal: "Het eigen model is er en de eigen GPU's hebben ruimte. Eigen capaciteit gaat altijd eerst.",
    elders: `${ownRow.allowed ? "De eigen GPU's zitten vol" : "De eigen organisatie kan dit niet zelf"}. Van de aanbieders die het mogen en kunnen, is dit de goedkoopste${options.length > 1 ? ` (van ${options.length})` : ""}.`,
    wacht: "Het mag wel ergens draaien, maar nu is er nergens ruimte. Volgend uur probeert de router het opnieuw.",
    geweigerd: "Er is nergens een aanbieder die dit mag én kan doen. Het werk wordt niet uitgevoerd.",
  }[outcome];
  const tone = { lokaal: "good", elders: "info", wacht: "warn", geweigerd: "bad" }[outcome];
  const verdictIcon = ({ lokaal: "check", elders: "route", wacht: "clock", geweigerd: "bolt" } as const)[outcome];

  const tip = (e: React.MouseEvent, body: ReactNode) => {
    const box = (e.currentTarget.closest(".rq-matrix") as HTMLElement | null)?.getBoundingClientRect();
    if (box) setHover({ x: e.clientX - box.left, y: e.clientY - box.top, body });
  };

  return (
    <div className="dash">
      <div className="mode-hero">
        <div className="mode-switch" role="tablist" aria-label="Welke wereld">
          {MODES.map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}
              style={mode === m ? { background: MODE_COLOR[m], color: m === "local" ? "#fff" : "#14112e" } : undefined}>
              {MODE_LABEL[m]}
            </button>
          ))}
        </div>
        <p className="muted">Stel een verzoek samen en zie meteen waar het heen gaat. Dezelfde regels als in het model.</p>
      </div>

      <div className="rq-grid">
        <section className="card rq-form">
          <header className="card-head"><div><h2>Het verzoek<Info>Dit stuurt de afnemer mee. Zonder dataklasse wordt een verzoek geweigerd. De router ziet nooit de inhoud, alleen deze kenmerken.</Info></h2></div></header>
          <div className="rq-field">
            <span>Van</span>
            <div className="rq-chips">
              {orgs.map((o) => (
                <button key={o} className={owner === o ? "on" : ""} onClick={() => setOwner(o)}>
                  <i className="dot" style={{ background: orgColor(o) }} />{orgName(o)}
                </button>
              ))}
            </div>
          </div>
          <Chip label="Taak" value={task} onChange={setTask} options={tasks.map((t) => ({ id: t, label: TASK_LABEL[t] ?? t }))} />
          <Chip label="Gegevens" value={dataClass} onChange={setDataClass} options={inputs.data_classes.map((d) => ({ id: d.id, label: d.label }))} />
          <Chip label="Urgentie" value={tier} onChange={setTier} options={inputs.tiers.map((t) => ({ id: t.id, label: t.label }))} />
          <div className="rq-row">
            <Chip label="Eigen GPU's" value={ownFull} onChange={setOwnFull} options={[{ id: "vrij", label: "Ruimte" }, { id: "vol", label: "Vol" }]} />
            <Chip label="Andere overheden" value={othersBusy} onChange={setOthersBusy} options={[{ id: "rustig", label: "Rustig" }, { id: "druk", label: "Druk" }]} />
            <Chip label="Tijdstip" value={daytime} onChange={setDaytime} options={[{ id: "dag", label: "Overdag" }, { id: "nacht", label: "'s Nachts" }]} />
          </div>
        </section>

        <section className={`card rq-verdict ${tone}`} style={chosen ? { borderColor: orgColor(chosen) } : undefined}>
          <div className="rq-verdict-icon"><Icon name={verdictIcon} size={24} /></div>
          <h2>{headline}</h2>
          <p className="muted">{why}</p>
          <dl className="focus-stats">
            <div><dt>Nodig</dt><dd>{modelName}</dd><small>gekozen door de taak</small></div>
            <div><dt>Voorrang</dt><dd>{tierInfo?.label}</dd><small>{tier === "batch" ? "mag wachten" : "eerst aan de beurt"}</small></div>
            <div>
              <dt>Kosten</dt>
              <dd>{!chosenAgent ? "–" : chosen === owner ? "eigen" : eur(rows.find((r) => r.org === chosen)!.perRef)}</dd>
              <small>{!chosenAgent ? "niets uitgevoerd" : chosen === owner ? "eigen GPU's" : chosenAgent.kind === "commercieel" ? "factuur per rekenuur" : "kostprijs per rekenuur"}</small>
            </div>
          </dl>
        </section>
      </div>

      <section className="card">
        <header className="card-head">
          <div>
            <h2>Controle per aanbieder<Info>Van links naar rechts: valt een controle af, dan doen de volgende er niet meer toe (–). Ga over een vakje voor de reden.</Info></h2>
            <p className="muted">Eerst de eigen organisatie, daarna de goedkoopste die alles haalt</p>
          </div>
          <div className="legend"><span><i style={{ background: "#00a888" }} />Ja</span><span><i style={{ background: "#eb6263" }} />Nee</span><span><i style={{ background: "#4a5570" }} />Niet van belang</span></div>
        </header>
        <div className="rq-matrix" onMouseLeave={() => setHover(null)}>
          <div className="rq-mrow rq-mhead">
            <span />
            {COLUMNS.map((c) => <span key={c.key} title={c.info}>{c.label}</span>)}
            <span>Per rekenuur</span>
          </div>
          {rows.map((r) => {
            const a = inputs.agents[r.org];
            return (
              <div key={r.org} className={`rq-mrow ${r.org === chosen ? "chosen" : ""} ${!r.inWorld ? "out" : ""}`} style={r.org === chosen ? { borderColor: orgColor(r.org) } : undefined}>
                <span className="rq-org">
                  <i className="dot" style={{ background: orgColor(r.org) }} />
                  <span>
                    <b>{orgName(r.org)}</b>
                    <small>{r.org === owner ? "eigen organisatie" : KIND_LABEL[a.kind]}</small>
                  </span>
                </span>
                {r.checks.map((c) => (
                  <span key={c.key} className={`rq-cell ${c.ok === null ? "na" : c.ok ? "ok" : "no"}`}
                    onMouseMove={(e) => tip(e, <><div className="chart-tip-title">{orgName(r.org)}</div><div className="chart-tip-note">{COLUMNS.find((x) => x.key === c.key)?.label}: {c.text}</div></>)}
                    onMouseLeave={() => setHover(null)}>
                    <b>{c.ok === null ? "–" : c.ok ? "✓" : "✕"}</b>
                    <small>{c.text}</small>
                  </span>
                ))}
                <span className="rq-cost">
                  {r.org === owner ? <span className="muted">eigen</span> : <span>{eur(r.perRef)}{a.kind === "commercieel" && <small> factuur</small>}</span>}
                  {r.org === chosen && <em><Icon name="check" size={13} /> gekozen</em>}
                  {r.org !== chosen && r.usable && r.org !== owner && <em className="alt">kan ook</em>}
                </span>
              </div>
            );
          })}
          {hover && <div className="chart-tip net-tip" style={{ left: hover.x + 14, top: hover.y + 14 }}>{hover.body}</div>}
        </div>
      </section>

      <section className="card">
        <header className="card-head">
          <div>
            <h2>Wat elke aanbieder bekendmaakt<Info>De router gebruikt alleen deze gegevens, nooit de inhoud van een verzoek. Alles komt uit abm/aanbieders.csv; de getallen zijn fictief.</Info></h2>
            <p className="muted">Spelregels per aanbieder</p>
          </div>
        </header>
        <div className="table-wrap">
          <table className="kv-table rq-pub">
            <thead><tr><th />{providers.map((o) => <th key={o}><span className="swatch" style={{ background: orgColor(o) }} />{orgName(o)}</th>)}</tr></thead>
            <tbody>
              <tr><th>Soort</th>{providers.map((o) => <td key={o}>{KIND_LABEL[inputs.agents[o].kind]}</td>)}</tr>
              <tr><th>Modellen</th>{providers.map((o) => <td key={o}>{inputs.agents[o].model_classes.join(", ")}</td>)}</tr>
              <tr><th>Rekenuur per uur</th>{providers.map((o) => <td key={o}>{nf(1).format(inputs.agents[o].capacity_ref_per_hour)}</td>)}</tr>
              <tr><th>Deelt hoogstens</th>{providers.map((o) => <td key={o}>{pct(inputs.agents[o].max_share)}</td>)}</tr>
              <tr><th>Neemt aan</th>{providers.map((o) => <td key={o}>{inputs.agents[o].accepts_from_others.data_classes.join(", ")}</td>)}</tr>
              <tr><th>Urgentie</th>{providers.map((o) => <td key={o}>{inputs.agents[o].accepts_from_others.tiers.length === 3 ? "alles" : inputs.agents[o].accepts_from_others.tiers.join(", ")}</td>)}</tr>
              <tr><th>Waarborgen</th>{providers.map((o) => <td key={o}>{inputs.agents[o].properties.map((p) => PROPERTY_LABEL[p] ?? p).join(", ") || "–"}</td>)}</tr>
              <tr><th>Per GPU-uur</th>{providers.map((o) => <td key={o}>{eur(inputs.agents[o].rate_eur_per_gpu_hour)} <small className="muted">{inputs.agents[o].kind === "commercieel" ? "factuur" : "kostprijs"}</small></td>)}</tr>
            </tbody>
          </table>
        </div>
      </section>

      <a className="next-card" href="#/gateways" style={{ flexDirection: "row", alignItems: "center", gap: 14 }}>
        <Icon name="gateway" size={22} />
        <span style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <strong>Dit echt zien gebeuren? → Live gateways</strong>
          <span className="muted">Gateways praten via HTTP met elkaar: intern naar de eigen gateway, extern naar een andere organisatie, die zelf opnieuw controleert. Gesimuleerde GPU&apos;s.</span>
        </span>
      </a>
    </div>
  );
}
