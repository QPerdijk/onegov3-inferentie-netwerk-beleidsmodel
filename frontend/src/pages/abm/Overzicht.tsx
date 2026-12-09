// ABM overview: what does sharing deliver compared to every organisation on its own?
import { useMemo } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MODE_COLOR, MODE_LABEL, MODEL_LABEL, n, runLabel, shortTick, ticksFor, timeLabel, useAbm, type AbmMode, type OrgSummary } from "../../abm";
import { CHART, Card, ChartTip, Details, Icon, Kpi, PageIntro, Takeaway, eur, nf, pct, type IconName } from "../../ui";
import { ModeLegend, OutcomeLegend, SegBar, type OutcomeKey } from "./parts";

const PHASES: { icon: IconName; title: string; text: string; more: string }[] = [
  { icon: "orgs", title: "1. Werk komt binnen", text: "Elke organisatie maakt elk uur haar eigen werk aan.", more: "Uit de dataset van een werkdag, geschaald met de jaarkalender: groei, weekend, feestdagen en pieken rond wettelijke termijnen." },
  { icon: "gpu", title: "2. Aanbod publiceren", text: "Elke agent zegt hoeveel hij vrij heeft voor anderen.", more: "Eerst eigen werk beschermen, nooit meer dan het deelplafond. Hoe drukker het zelf is, hoe hoger de vraagprijs." },
  { icon: "route", title: "3. De router verdeelt", text: "Kritiek eerst, dan interactief, dan batch.", more: "Eigen capaciteit eerst. Anders de goedkoopste partner die het model heeft, de data mag ontvangen en binnen de kooplimiet blijft." },
  { icon: "settlement", title: "4. Uitvoeren en verrekenen", text: "Wat bij een partner draait, wordt meteen afgerekend.", more: "Werk dat dit uur niet past, wacht op het volgende uur. Bijzondere gegevens blijven altijd bij de eigen organisatie." },
];

function outcome(o: OrgSummary): Record<OutcomeKey, number> {
  return { self: n(o.local_ref_gpu_hours), partner: n(o.remote_ref_gpu_hours), rejected: n(o.rejected_ref_gpu_hours), open: n(o.open_ref_gpu_hours) };
}

export default function AbmOverzicht() {
  const { run, local, sharing, orgs, orgName } = useAbm();
  const L = local.summary.totals;
  const S = sharing.summary.totals;
  const res = sharing.series.resolution;
  const year = sharing.summary.year;

  const backlog = useMemo(
    () => sharing.series.labels.map((t, i) => ({ t, local: Math.round(local.series.open_ref_gpu_hours[i] * 10) / 10, sharing: Math.round(sharing.series.open_ref_gpu_hours[i] * 10) / 10 })),
    [local, sharing],
  );
  const ticks = ticksFor(sharing.series.labels, res);

  // Story: who was helped most, by whom, and why.
  const story = useMemo(() => {
    const worst = [...orgs].sort((a, b) => n(local.summary.organisations[b].rejected_ref_gpu_hours) / n(local.summary.organisations[b].demand_ref_gpu_hours) - n(local.summary.organisations[a].rejected_ref_gpu_hours) / n(local.summary.organisations[a].demand_ref_gpu_hours))[0];
    const lo = local.summary.organisations[worst];
    const rejectedShare = n(lo.rejected_ref_gpu_hours) / (n(lo.demand_ref_gpu_hours) || 1);
    const reason = local.refusals.find((r) => r.owner === worst)?.model_class;
    const helper = [...sharing.summary.flows].filter((f) => f.from === worst && f.to !== worst).sort((a, b) => b.ref_gpu_hours - a.ref_gpu_hours)[0];
    return { worst, rejectedShare, reason, helper: helper?.to };
  }, [orgs, local, sharing]);

  const doneShare = (t: typeof L) => t.completed_requests / (t.created_requests || 1);
  const delta = (a: number, b: number, fmt: (v: number) => string, higherIsBetter: boolean) => {
    if (Math.abs(a - b) < 1e-9) return <span className="muted">gelijk</span>;
    const better = higherIsBetter ? b > a : b < a;
    return <span className={better ? "delta-up" : "delta-down"}>{better ? "▲" : "▼"} {fmt(Math.abs(b - a))}</span>;
  };

  return (
    <>
      <PageIntro question="Wat levert het delen van rekenkracht op?">
        Vier fictieve overheidsorganisaties zijn in dit model zelfstandige <strong>agents</strong>. Ze krijgen elk uur werk, beschermen hun eigen
        capaciteit en verhuren wat over is tegen een prijs die ze zelf bepalen. Hetzelfde jaar is twee keer doorgerekend:{" "}
        <strong>{MODE_LABEL.local.toLowerCase()}</strong> en <strong>{MODE_LABEL.sharing.toLowerCase()}</strong>. Run: {runLabel(run)}.
      </PageIntro>

      <div className="how four">
        {PHASES.map((p) => (
          <div key={p.title} className="how-step" tabIndex={0}>
            <div className="how-icon"><Icon name={p.icon} size={20} /></div>
            <div>
              <strong>{p.title}</strong>
              <p>{p.text}</p>
              <p className="how-more">{p.more}</p>
            </div>
          </div>
        ))}
      </div>

      <div className="kpis">
        <Kpi icon="check" label="Verzoeken afgerond" value={pct(doneShare(S), 1)} info="Aandeel van alle aangemaakte verzoeken dat in de gesimuleerde periode helemaal klaar is."
          foot={<>{MODE_LABEL.local.toLowerCase()}: <strong>{pct(doneShare(L), 1)}</strong> {delta(doneShare(L) * 100, doneShare(S) * 100, (v) => `${nf(1).format(v)} pt`, true)}</>} />
        <Kpi icon="bolt" label="Werk geweigerd" value={nf(0).format(S.rejected_items)} info="Werk dat nergens mocht of kon draaien, bijvoorbeeld omdat de eigen organisatie het benodigde model niet heeft. In stuks werk (bundels van verzoeken)."
          foot={<>{MODE_LABEL.local.toLowerCase()}: <strong>{nf(0).format(L.rejected_items)}</strong> {delta(L.rejected_items, S.rejected_items, (v) => nf(0).format(v), false)}</>} />
        <Kpi icon="clock" label="Te laat klaar" value={nf(0).format(S.completed_late_items)} info="Werk dat klaar kwam na zijn deadline: 1 uur voor kritiek en interactief, langer voor batch (uit de batchplanning)."
          foot={<>{MODE_LABEL.local.toLowerCase()}: <strong>{nf(0).format(L.completed_late_items)}</strong> {delta(L.completed_late_items, S.completed_late_items, (v) => nf(0).format(v), false)}</>} />
        <Kpi icon="settlement" label="Onderling verrekend" value={eur(S.federation_eur, 0)} info="Wat organisaties elkaar betalen voor werk dat bij een partner draaide. Dit zijn geen extra kosten voor de overheid als geheel."
          foot={<>netwerkkosten <strong>{eur(S.resource_cost_eur, 0)}</strong> (lokaal {eur(L.resource_cost_eur, 0)})</>} />
      </div>

      <Card
        title="Wat gebeurde er met het werk van elke organisatie?"
        subtitle="Per organisatie twee balken: bovenaan alleen lokaal, onderaan met delen. Gemeten in rekenwerk. Wijs een stuk aan voor het precieze aandeel."
      >
        <OutcomeLegend />
        <div className="outcome-grid">
          {orgs.map((o) => (
            <div key={o} className="outcome-org">
              <strong>{orgName(o)}</strong>
              <SegBar label={MODE_LABEL.local} parts={outcome(local.summary.organisations[o])} />
              <SegBar label={MODE_LABEL.sharing} parts={outcome(sharing.summary.organisations[o])} />
            </div>
          ))}
        </div>
        {story.rejectedShare > 0.001 ? (
          <Takeaway>
            Alleen lokaal moest <strong>{orgName(story.worst)}</strong> {pct(story.rejectedShare)} van het eigen werk weigeren
            {story.reason ? <>, omdat het geen {MODEL_LABEL[story.reason] ?? story.reason} heeft</> : null}. Met delen
            {story.helper ? <> doet vooral <strong>{orgName(story.helper)}</strong> dat werk</> : " wordt dat werk elders gedaan"}, en wordt er{" "}
            {S.rejected_items === 0 ? "niets meer geweigerd" : `nog ${nf(0).format(S.rejected_items)} stuks geweigerd`}.
          </Takeaway>
        ) : (
          <Takeaway>Ook alleen lokaal hoefde geen enkele organisatie werk te weigeren.</Takeaway>
        )}
      </Card>

      <Card title="Hoeveel werk staat er open?" subtitle={`Openstaand rekenwerk in het hele netwerk aan het eind van elk ${res === "day" ? "uur, hoogste waarde per dag" : "uur"}, in referentie-GPU-uren.`}>
        <div style={{ height: 240 }}>
          <ResponsiveContainer>
            <LineChart data={backlog} margin={{ top: 8, right: 16, bottom: 0, left: -6 }}>
              <CartesianGrid stroke={CHART.grid} vertical={false} />
              <XAxis dataKey="t" ticks={ticks} tickFormatter={(v) => shortTick(String(v), res)} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
              <YAxis tick={CHART.tick} width={52} axisLine={false} tickLine={false} />
              <Tooltip cursor={CHART.cursor} content={<ChartTip labelFmt={(l) => timeLabel(String(l))} name={(k) => MODE_LABEL[k as AbmMode]} value={(v) => `${nf(1).format(v)} GPU-uur`} />} />
              {(["local", "sharing"] as AbmMode[]).map((m) => (
                <Line key={m} type="monotone" dataKey={m} stroke={MODE_COLOR[m]} strokeWidth={2} dot={false} isAnimationActive={false} />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>
        <ModeLegend />
        <p className="note">
          Openstaand werk is wat nog moet draaien, inclusief half uitgevoerd werk. Geweigerd werk telt hier niet mee: dat staat nergens in de rij.
          Daarom kan &lsquo;alleen lokaal&rsquo; hier lager uitkomen terwijl er meer werk blijft liggen.
        </p>
      </Card>

      <Details summary={`Beperkingen van dit model (${sharing.summary.limitations?.length ?? 0})`}>
        <ul className="plain-list">
          {(sharing.summary.limitations ?? []).map((l) => <li key={l}>{l}</li>)}
        </ul>
        <p className="note">
          Mesa {sharing.summary.runtime?.mesa}, Python {sharing.summary.runtime?.python}, seed {sharing.summary.runtime?.seed}, jaar {year},{" "}
          {nf(0).format(sharing.summary.hours)} uur gesimuleerd. Run-map: <code>results/abm/{run.id}</code>.
        </p>
      </Details>
    </>
  );
}
