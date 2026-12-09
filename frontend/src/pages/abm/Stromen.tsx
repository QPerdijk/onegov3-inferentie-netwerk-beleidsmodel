// ABM flows: who did work for whom, why work moved, and why work was refused or late.
import { useMemo, useState } from "react";
import { CLASS_LABEL, MODE_LABEL, MODEL_LABEL, TIER_LABEL, n, useAbm, type AbmMode } from "../../abm";
import { Card, Details, PageIntro, Pill, Tabs, Takeaway, nf, pct } from "../../ui";
import { Matrix } from "./parts";

const REASON_TEXT: Record<string, string> = {
  "model ontbreekt": "heeft het benodigde model niet",
  "dataclassificatie verbiedt bestemming": "mag deze gegevens niet ontvangen",
  "ontvanger accepteert dataclass niet": "neemt deze dataklasse niet aan",
  "ontvanger accepteert urgentie niet": "neemt deze urgentie niet aan",
};

type Tab = "routes" | "refused" | "late" | "groups";

export default function AbmStromen() {
  const { local, sharing, orgs, orgName, orgColor } = useAbm();
  const [tab, setTab] = useState<Tab>("routes");
  const flows = sharing.summary.flows;
  const flow = (a: string, b: string) => flows.find((f) => f.from === a && f.to === b);
  const totalRemote = flows.filter((f) => f.from !== f.to).reduce((s, f) => s + f.ref_gpu_hours, 0);
  const totalAll = flows.reduce((s, f) => s + f.ref_gpu_hours, 0);
  const biggest = [...flows].filter((f) => f.from !== f.to).sort((a, b) => b.ref_gpu_hours - a.ref_gpu_hours)[0];

  const readable = (reason: string) =>
    reason
      .split(";")
      .map((part) => {
        const [org, why] = part.split(":").map((s) => s.trim());
        return why ? `${orgName(org)} ${REASON_TEXT[why] ?? why}` : part.trim();
      })
      .join("; ");

  const routes = sharing.routes;
  const maxRoute = Math.max(1, ...routes.map((r) => r.items));
  const refusals = (m: AbmMode) => (m === "local" ? local : sharing).refusals;
  const groups = useMemo(
    () =>
      sharing.summary.groups
        .map((g) => {
          const lg = local.summary.groups.find((x) => x.owner === g.owner && x.urgency === g.urgency && x.classification === g.classification);
          return { ...g, local: lg };
        })
        .sort((a, b) => a.owner.localeCompare(b.owner) || a.urgency.localeCompare(b.urgency)),
    [local, sharing],
  );

  return (
    <>
      <PageIntro question="Wie helpt wie, en waarom?">
        Werk gaat alleen naar een partner als de eigen capaciteit vol is of het model ontbreekt, de gegevens daar mogen komen en de prijs binnen de
        kooplimiet blijft. Met delen draaide <strong>{pct(totalRemote / (totalAll || 1), 1)}</strong> van al het rekenwerk bij een partner.
      </PageIntro>

      <Card
        title="Wie deed werk voor wie?"
        subtitle="Rekenwerk in referentie-GPU-uren, met delen. Rij: van wie het werk is. Kolom: wie het uitvoerde. Wijs een vakje aan voor details."
      >
        <Matrix
          rows={orgs}
          cols={orgs}
          diagonal="zelf"
          name={orgName}
          rowTitle="Werk van"
          colTitle="Uitgevoerd door"
          value={(a, b) => n(flow(a, b)?.ref_gpu_hours)}
          fmt={(v) => nf(v < 10 ? 1 : 0).format(v)}
          explain={(a, b, v) => {
            const f = flow(a, b);
            return v > 0 ? (
              <><strong>{orgName(b)}</strong> deed {nf(1).format(v)} GPU-uur werk voor <strong>{orgName(a)}</strong>: {nf(0).format(n(f?.completed_items))} stuks, {nf(0).format(n(f?.completed_requests))} verzoeken afgerond.</>
            ) : (
              <>{orgName(b)} deed geen werk voor {orgName(a)}.</>
            );
          }}
        />
        {biggest && (
          <Takeaway>
            De grootste stroom: <strong>{orgName(biggest.to)}</strong> deed {nf(0).format(biggest.ref_gpu_hours)} GPU-uur werk voor{" "}
            <strong>{orgName(biggest.from)}</strong>. Zelf gedaan werk (de diagonaal) blijft verreweg het grootst: delen vangt pieken en ontbrekende
            modellen op, het vervangt de eigen capaciteit niet.
          </Takeaway>
        )}
      </Card>

      <Card>
        <Tabs
          value={tab}
          onChange={setTab}
          tabs={[
            { id: "routes", label: "Waarom naar een partner?", count: routes.length },
            { id: "refused", label: "Geweigerd werk", count: refusals("local").length + refusals("sharing").length },
            { id: "late", label: "Wachten en te laat" },
            { id: "groups", label: "Per soort werk" },
          ]}
        />

        {tab === "routes" && (
          <div className="tab-panel" key="routes">
            <p className="muted">Elk stuk werk dat bij een partner begon, gegroepeerd naar van, naar, urgentie en dataklasse. Met delen.</p>
            {routes.length === 0 ? <p className="muted">Geen werk naar partners.</p> : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>Van</th><th>Naar</th><th>Urgentie</th><th>Dataklasse</th><th className="num">Stuks werk</th><th style={{ width: "28%" }}></th></tr></thead>
                  <tbody>
                    {routes.slice(0, 25).map((r, i) => (
                      <tr key={i}>
                        <td><span className="swatch" style={{ background: orgColor(r.from) }} />{orgName(r.from)}</td>
                        <td><span className="swatch" style={{ background: orgColor(r.to) }} />{orgName(r.to)}</td>
                        <td>{TIER_LABEL[r.urgency] ?? r.urgency}</td>
                        <td>{CLASS_LABEL[r.classification] ?? r.classification}</td>
                        <td className="num">{nf(0).format(r.items)}</td>
                        <td><div className="bar"><span style={{ width: `${(r.items / maxRoute) * 100}%`, background: orgColor(r.to) }} /></div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <p className="note">De router kiest de toegestane partner met de laagste prijs per referentie-GPU-uur. Werk dat eenmaal ergens begint, blijft daar tot het klaar is.</p>
          </div>
        )}

        {tab === "refused" && (
          <div className="tab-panel" key="refused">
            {(["local", "sharing"] as AbmMode[]).map((m) => (
              <div key={m}>
                <h3 style={{ margin: "4px 0 10px" }}>{MODE_LABEL[m]}: {nf(0).format((m === "local" ? local : sharing).summary.totals.rejected_items)} stuks geweigerd</h3>
                {refusals(m).length === 0 ? (
                  <p className="muted">Niets geweigerd.</p>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Van</th><th>Soort werk</th><th>Waarom geweigerd</th><th className="num">Stuks</th><th className="num">Verzoeken</th></tr></thead>
                      <tbody>
                        {refusals(m).slice(0, 15).map((r, i) => (
                          <tr key={i}>
                            <td><span className="swatch" style={{ background: orgColor(r.owner) }} />{orgName(r.owner)}</td>
                            <td>{TIER_LABEL[r.urgency]} · {CLASS_LABEL[r.classification]} · {MODEL_LABEL[r.model_class] ?? r.model_class}</td>
                            <td>{readable(r.reason)}</td>
                            <td className="num">{nf(0).format(r.items)}</td>
                            <td className="num">{nf(0).format(r.requests)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            ))}
            <Takeaway>
              Weigeren gebeurt alleen als er nergens een toegestane plek is: het model ontbreekt, of de gegevens mogen niet weg. Met delen kan een
              partner met het juiste model het overnemen. Bijzondere gegevens blijven altijd bij de eigen organisatie, ook als ze dan geweigerd worden.
            </Takeaway>
          </div>
        )}

        {tab === "late" && (
          <div className="tab-panel" key="late">
            <p className="muted">Werk dat minstens een uur moest wachten voor het begon, en werk dat na zijn deadline klaar kwam.</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Organisatie</th><th>Urgentie</th><th className="num">Moest wachten (lokaal)</th><th className="num">Moest wachten (delen)</th><th className="num">Langste wachttijd (delen)</th><th className="num">Te laat (lokaal)</th><th className="num">Te laat (delen)</th></tr>
                </thead>
                <tbody>
                  {orgs.flatMap((o) =>
                    ["kritiek", "interactief", "batch"].map((u) => {
                      const l = local.waits.find((w) => w.owner === o && w.urgency === u);
                      const s = sharing.waits.find((w) => w.owner === o && w.urgency === u);
                      if (!l && !s) return null;
                      return (
                        <tr key={o + u}>
                          <td><span className="swatch" style={{ background: orgColor(o) }} />{orgName(o)}</td>
                          <td>{TIER_LABEL[u]}</td>
                          <td className="num">{nf(0).format(n(l?.items_waited))}</td>
                          <td className="num">{nf(0).format(n(s?.items_waited))}</td>
                          <td className="num">{s ? `${nf(0).format(s.max_wait_h)} uur` : "–"}</td>
                          <td className="num">{nf(0).format(n(l?.late_items))}</td>
                          <td className={`num ${n(s?.late_items) > n(l?.late_items) ? "neg" : ""}`}>{nf(0).format(n(s?.late_items))}</td>
                        </tr>
                      );
                    }),
                  )}
                </tbody>
              </table>
            </div>
            <p className="note">Deadlines: 1 uur voor kritiek en interactief; batch volgens de batchplanning, met een plafond van 120 uur. Te laat werk wordt niet verwijderd of voorgetrokken.</p>
          </div>
        )}

        {tab === "groups" && (
          <div className="tab-panel" key="groups">
            <p className="muted">Per organisatie, urgentie en dataklasse: hoeveel stuks werk er waren en wat ermee gebeurde.</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Organisatie</th><th>Urgentie</th><th>Dataklasse</th><th className="num">Stuks</th><th className="num">Klaar (lokaal)</th><th className="num">Klaar (delen)</th><th className="num">Bij partner (delen)</th><th className="num">Te laat (delen)</th></tr>
                </thead>
                <tbody>
                  {groups.map((g, i) => {
                    const done = (x?: typeof g.local) => (x ? n(x.completed_items) / (n(x.created_items) || 1) : 0);
                    const remote = n(g.remote_ref_gpu_hours) / (n(g.demand_ref_gpu_hours) || 1);
                    return (
                      <tr key={i}>
                        <td><span className="swatch" style={{ background: orgColor(g.owner) }} />{orgName(g.owner)}</td>
                        <td>{TIER_LABEL[g.urgency]}</td>
                        <td>{g.classification === "bijzonder" ? <Pill tone="warn">Bijzonder</Pill> : CLASS_LABEL[g.classification]}</td>
                        <td className="num">{nf(0).format(n(g.created_items))}</td>
                        <td className={`num ${done(g.local) < 0.99 ? "neg" : ""}`}>{pct(done(g.local))}</td>
                        <td className={`num ${done(g) < 0.99 ? "neg" : ""}`}>{pct(done(g))}</td>
                        <td className="num">{remote > 0 ? pct(remote) : "–"}</td>
                        <td className="num">{n(g.completed_late_items) || "–"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      <Details summary="Hoe kiest de router?">
        <ol className="steps">
          <li>Harde filters: dataklasse, passend model en of de ontvangende gateway deze urgentie en dataklasse aanneemt.</li>
          <li>Kritiek eerst, dan interactief, dan batch. Binnen een urgentie gaat ouder werk voor; daarna beslist een vast lotnummer, nooit de naam van een organisatie.</li>
          <li>Vrije eigen capaciteit eerst, ook voor batch.</li>
          <li>Anders de toegestane, betaalbare partner met de laagste prijs per referentie-GPU-uur.</li>
          <li>Alleen uitvoeren wat binnen de vrije capaciteit én het gepubliceerde aanbod past; de rest wacht een uur.</li>
        </ol>
      </Details>
    </>
  );
}
