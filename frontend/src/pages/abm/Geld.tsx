// ABM money: who pays whom, and what does the network cost with and without sharing?
import { useMemo } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MODE_LABEL, n, shortTick, ticksFor, timeLabel, useAbm } from "../../abm";
import { CHART, Card, ChartTip, HoverLegend, Info, Kpi, PageIntro, Takeaway, eur, nf, pct, useHighlight } from "../../ui";
import { Compare, Matrix, ModeLegend } from "./parts";

export default function AbmGeld() {
  const { local, sharing, orgs, orgName, orgColor } = useAbm();
  const L = local.summary;
  const S = sharing.summary;
  const hl = useHighlight();
  const res = sharing.series.resolution;
  const ticks = ticksFor(sharing.series.labels, res);

  const net = useMemo(
    () => orgs.map((o) => ({ org: o, name: orgName(o), net: Math.round(S.organisations[o].net_credit_eur * 100) / 100 })).sort((a, b) => b.net - a.net),
    [orgs, orgName, S],
  );
  const netSeries = useMemo(
    () =>
      sharing.series.labels.map((t, i) => ({
        t,
        ...Object.fromEntries(orgs.map((o) => [o, Math.round(((sharing.series.received_eur_cumulative[o]?.[i] ?? 0) - (sharing.series.paid_eur_cumulative[o]?.[i] ?? 0)) * 100) / 100])),
      })),
    [sharing, orgs],
  );
  const debt = (a: string, b: string) => S.settlement.find((s) => s.debtor === a && s.creditor === b);

  const perMillion = (s: typeof S) => s.totals.resource_cost_eur / ((s.totals.completed_requests || 1) / 1e6);
  const unused = (s: typeof S) => orgs.reduce((x, o) => x + n(s.organisations[o].unused_ref_gpu_hours), 0);
  const cost = (s: typeof S, o: string) => s.organisations[o].total_cost_after_settlement_eur;
  const maxCost = Math.max(...orgs.flatMap((o) => [cost(L, o), cost(S, o)]));
  const winner = [...orgs].sort((a, b) => cost(L, b) - cost(S, b) - (cost(L, a) - cost(S, a)))[0];

  return (
    <>
      <PageIntro question="Wie betaalt wie, en wat kost het netwerk?">
        Draait werk bij een partner, dan betaalt de eigenaar van het werk de partner per echt GPU-uur. Die betaling is een uitgave voor de één en
        precies dezelfde ontvangst voor de ander: voor de overheid als geheel kost het niets extra. Wat wel telt, zijn de <strong>vaste kosten</strong> van
        de GPU&apos;s en de <strong>gebruikskosten</strong> per uur dat ze rekenen. Alle bedragen zijn fictief.
      </PageIntro>

      <div className="kpis">
        <Kpi icon="settlement" label="Onderling verrekend" value={eur(S.totals.federation_eur, 0)} info="Som van alle betalingen tussen organisaties, met delen." foot={<>in {nf(0).format(S.settlement.length)} relaties tussen koper en aanbieder</>} />
        <Kpi icon="gpu" label="Kosten van het netwerk" value={eur(S.totals.resource_cost_eur, 0)} info="Vaste kosten per beschikbaar GPU-uur plus gebruikskosten per gebruikt GPU-uur, voor alle vier samen. Onderlinge betalingen tellen niet mee."
          foot={<>{MODE_LABEL.local.toLowerCase()}: <strong>{eur(L.totals.resource_cost_eur, 0)}</strong></>} />
        <Kpi icon="check" label="Kosten per miljoen afgeronde verzoeken" value={eur(perMillion(S), 2)} info="Netwerkkosten gedeeld door het aantal afgeronde verzoeken. Delen kost meer in totaal, omdat er meer werk wordt gedaan in plaats van geweigerd."
          foot={<>{MODE_LABEL.local.toLowerCase()}: <strong>{eur(perMillion(L), 2)}</strong></>} />
        <Kpi icon="clock" label="Ongebruikte capaciteit" value={`${nf(0).format(unused(S))}`} info="Referentie-GPU-uren die beschikbaar waren maar niet gebruikt, opgeteld over de vier organisaties."
          foot={<>GPU-uur · {MODE_LABEL.local.toLowerCase()}: <strong>{nf(0).format(unused(L))}</strong></>} />
      </div>

      <div className="grid two">
        <Card title="Per saldo, na de hele periode" subtitle="Ontvangen min betaald, met delen. Blauw ontvangt per saldo, rood betaalt per saldo.">
          <div className="diverge">
            {net.map((p) => {
              const max = Math.max(1, ...net.map((x) => Math.abs(x.net)));
              const w = (Math.abs(p.net) / max) * 50;
              const o = S.organisations[p.org];
              return (
                <div key={p.org} className="dv-row" tabIndex={0}>
                  <span className="dv-name">{p.name}</span>
                  <div className="dv-track">
                    <span className="dv-zero" />
                    <span className="dv-bar" style={{ width: `${w}%`, [p.net >= 0 ? "left" : "right"]: "50%", background: p.net >= 0 ? CHART.positive : CHART.negative }} />
                  </div>
                  <span className={`dv-val ${p.net >= 0 ? "pos" : "neg"}`}>{p.net >= 0 ? "ontvangt" : "betaalt"} {eur(Math.abs(p.net), 0)}</span>
                  <span className="info-pop" role="tooltip">Ontvangen {eur(o.received_eur, 0)}, betaald {eur(o.paid_eur, 0)}.</span>
                </div>
              );
            })}
          </div>
        </Card>

        <Card title="Wie is wie wat schuldig?" subtitle="Bruto bedragen met delen. Rij: wie betaalt. Kolom: wie ontvangt.">
          <Matrix
            rows={orgs}
            cols={orgs}
            diagonal="–"
            name={orgName}
            rowTitle="Betaalt"
            colTitle="Aan"
            value={(a, b) => n(debt(a, b)?.eur)}
            fmt={(v) => eur(v, 0)}
            explain={(a, b, v) => {
              const d = debt(a, b);
              return v > 0 && d ? (
                <><strong>{orgName(a)}</strong> betaalt {eur(v)} aan <strong>{orgName(b)}</strong> voor {nf(1).format(d.actual_gpu_hours)} echte GPU-uren ({eur(v / (d.actual_gpu_hours || 1))} per uur gemiddeld).</>
              ) : <>Geen betalingen.</>;
            }}
          />
        </Card>
      </div>

      <Card
        title="Wat kost elke organisatie, na verrekening?"
        subtitle="Vaste kosten + gebruikskosten + betaald − ontvangen. Grijs: alleen lokaal. Paars: met delen."
        info="Met delen kunnen de kosten van een organisatie stijgen omdat ze meer werk laat doen dat lokaal geweigerd zou zijn. Kijk dus ook naar het afgeronde werk."
      >
        <div className="grid two">
          {orgs.map((o) => {
            const so = S.organisations[o];
            return (
              <div key={o}>
                <div className="row" style={{ marginBottom: 6, justifyContent: "space-between" }}>
                  <span className="row"><span className="dot" style={{ background: orgColor(o) }} /><strong>{orgName(o)}</strong></span>
                  <span className="muted" style={{ fontSize: 12 }}>
                    vast {eur(so.fixed_cost_eur, 0)} · gebruik {eur(so.operating_cost_eur, 0)} · betaald {eur(so.paid_eur, 0)} · ontvangen {eur(so.received_eur, 0)}
                    <Info>Vast: {eur(so.fixed_cost_eur)}. Gebruik: {eur(so.operating_cost_eur)}. Betaald aan partners: {eur(so.paid_eur)}. Ontvangen van partners: {eur(so.received_eur)}.</Info>
                  </span>
                </div>
                <Compare local={cost(L, o)} sharing={cost(S, o)} fmt={(v) => eur(v, 0)} max={maxCost} better="lower" />
              </div>
            );
          })}
        </div>
        <ModeLegend />
        <Takeaway>
          <strong>{orgName(winner)}</strong> gaat er met delen het meest op vooruit: {eur(cost(L, winner) - cost(S, winner), 0)} minder kosten, omdat het
          zijn vrije capaciteit verhuurt. Het netwerk als geheel kost met delen {eur(S.totals.resource_cost_eur - L.totals.resource_cost_eur, 0)} meer, maar doet
          ook {pct((S.totals.completed_requests - L.totals.completed_requests) / (L.totals.completed_requests || 1), 1)} meer verzoeken.
        </Takeaway>
      </Card>

      <Card title="Hoe loopt het saldo op?" subtitle="Ontvangen min betaald, opgeteld vanaf 1 januari. Met delen. Wijs een naam aan om die lijn uit te lichten.">
        <div style={{ height: 260 }}>
          <ResponsiveContainer>
            <LineChart data={netSeries} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
              <CartesianGrid stroke={CHART.grid} vertical={false} />
              <XAxis dataKey="t" ticks={ticks} tickFormatter={(v) => shortTick(String(v), res)} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
              <YAxis tick={CHART.tick} width={60} tickFormatter={(v) => `€${nf(0).format(v)}`} axisLine={false} tickLine={false} />
              <ReferenceLine y={0} stroke="rgba(255,255,255,0.3)" />
              <Tooltip cursor={CHART.cursor} content={<ChartTip labelFmt={(l) => timeLabel(String(l))} name={orgName} value={(v) => eur(v, 0)} />} />
              {orgs.map((o) => (
                <Line key={o} type="monotone" dataKey={o} stroke={orgColor(o)} strokeOpacity={hl.opacity(o)} strokeWidth={hl.active === o ? 2.5 : 2} dot={false} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <HoverLegend hl={hl} items={orgs.map((o) => ({ key: o, label: orgName(o), color: orgColor(o) }))} />
      </Card>
    </>
  );
}
