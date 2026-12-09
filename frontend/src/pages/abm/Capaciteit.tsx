// ABM capacity: how full is each agent, how much does it offer, and how long are the queues?
import { useMemo, useState } from "react";
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MODE_LABEL, n, shortTick, ticksFor, timeLabel, useAbm, type AbmMode } from "../../abm";
import { CHART, Card, ChartTip, Field, HoverLegend, PageIntro, Segmented, Takeaway, nf, pct, useHighlight } from "../../ui";
import { Compare } from "./parts";

const MODE_OPTIONS: { id: AbmMode; label: string }[] = [
  { id: "sharing", label: MODE_LABEL.sharing },
  { id: "local", label: MODE_LABEL.local },
];

export default function AbmCapaciteit() {
  const abm = useAbm();
  const { orgs, orgName, orgColor, inputs } = abm;
  const [mode, setMode] = useState<AbmMode>("sharing");
  const data = abm[mode];
  const res = data.series.resolution;
  const ticks = ticksFor(data.series.labels, res);
  const hl = useHighlight();

  const perOrg = useMemo(
    () =>
      Object.fromEntries(
        orgs.map((o) => {
          const s = data.series.orgs[o];
          return [
            o,
            data.series.labels.map((t, i) => {
              const cap = s.capacity_ref_gpu_hours[i] || 1;
              return {
                t,
                own: Math.round((s.own_ref_gpu_hours[i] / cap) * 1000) / 10,
                other: Math.round((s.other_ref_gpu_hours[i] / cap) * 1000) / 10,
                offer: Math.round((s.offered_ref_gpu_hours[i] / cap) * 1000) / 10,
              };
            }),
          ];
        }),
      ),
    [data, orgs],
  );

  const queues = useMemo(
    () => data.series.labels.map((t, i) => ({ t, ...Object.fromEntries(orgs.map((o) => [o, Math.round(data.series.orgs[o].queue_work_before[i] * 10) / 10])) })),
    [data, orgs],
  );

  const busiest = [...orgs].sort((a, b) => n(abm.sharing.summary.organisations[b].utilisation) - n(abm.sharing.summary.organisations[a].utilisation))[0];
  const helper = [...orgs].sort((a, b) => n(abm.sharing.summary.organisations[b].executed_for_others_share) - n(abm.sharing.summary.organisations[a].executed_for_others_share))[0];

  return (
    <>
      <PageIntro
        question="Hoe vol zit elke organisatie?"
        controls={
          <Field label="Welke berekening?" info="Met delen mogen agents werk van elkaar uitvoeren. Alleen lokaal doet iedere organisatie alles zelf of weigert het.">
            <Segmented value={mode} options={MODE_OPTIONS} onChange={setMode} />
          </Field>
        }
      >
        Per organisatie: welk deel van de eigen GPU&apos;s bezig was met <strong>eigen werk</strong> en welk deel met <strong>werk voor anderen</strong>.
        De stippellijn is wat de agent aan anderen aanbood. {res === "day" ? "Per dag gemiddeld." : "Per uur."}
      </PageIntro>

      <div className="minis two">
        {orgs.map((o) => {
          const a = inputs.agents[o];
          const c = orgColor(o);
          return (
            <Card key={o} title={orgName(o)} subtitle={`${a.site_name} · ${a.gpus} GPU's × ${nf(2).format(a.speed_factor)} = ${nf(1).format(a.capacity_ref_per_hour)} per uur · deelt max ${pct(a.max_share)}`}>
              <div style={{ height: 190 }}>
                <ResponsiveContainer>
                  <AreaChart data={perOrg[o]} margin={{ top: 6, right: 8, bottom: 0, left: -14 }}>
                    <defs>
                      <pattern id={`stripe-${o}`} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                        <rect width="3" height="6" fill={c} />
                      </pattern>
                    </defs>
                    <CartesianGrid stroke={CHART.grid} vertical={false} />
                    <XAxis dataKey="t" ticks={ticks} tickFormatter={(v) => shortTick(String(v), res)} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
                    <YAxis domain={[0, 100]} ticks={[0, 50, 100]} unit="%" tick={CHART.tick} axisLine={false} tickLine={false} />
                    <Tooltip
                      cursor={CHART.cursor}
                      content={
                        <ChartTip
                          sort={false}
                          labelFmt={(l) => timeLabel(String(l))}
                          name={(k) => ({ own: "Eigen werk", other: "Werk voor anderen", offer: "Aangeboden aan anderen" })[k] ?? k}
                          value={(v) => `${nf(1).format(v)}% van de capaciteit`}
                        />
                      }
                    />
                    <Area type="monotone" dataKey="own" stackId="a" stroke={c} strokeWidth={1.5} fill={c} fillOpacity={0.55} isAnimationActive={false} />
                    <Area type="monotone" dataKey="other" stackId="a" stroke={c} strokeWidth={1} fill={`url(#stripe-${o})`} fillOpacity={0.9} isAnimationActive={false} />
                    {mode === "sharing" && <Area type="monotone" dataKey="offer" stroke="#e8ecf5" strokeDasharray="4 4" strokeWidth={1.2} fill="none" isAnimationActive={false} />}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
              <div className="mini-foot">
                <span>Bezet <strong>{pct(data.summary.organisations[o].utilisation)}</strong></span>
                <span>Voor anderen <strong>{pct(data.summary.organisations[o].executed_for_others_share)}</strong></span>
                <span>Piek wachtrij <strong>{nf(1).format(data.summary.organisations[o].queue_peak_ref_gpu_hours)}</strong> GPU-uur</span>
              </div>
            </Card>
          );
        })}
      </div>
      <div className="legend" style={{ justifyContent: "center" }}>
        <span><i style={{ background: "#9aa3b8" }} />Eigen werk (vlak)</span>
        <span><i style={{ background: "repeating-linear-gradient(45deg, #9aa3b8 0 3px, transparent 3px 5px)" }} />Werk voor anderen (gestreept)</span>
        {mode === "sharing" && <span><i style={{ background: "transparent", border: "1.5px dashed #e8ecf5" }} />Aangeboden aan anderen</span>}
      </div>

      <Takeaway>
        Met delen is <strong>{orgName(busiest)}</strong> het drukst ({pct(abm.sharing.summary.organisations[busiest].utilisation)} bezet), en doet{" "}
        <strong>{orgName(helper)}</strong> naar verhouding het meeste werk voor anderen ({pct(abm.sharing.summary.organisations[helper].executed_for_others_share)} van wat
        het uitvoert). Geen enkele agent geeft meer weg dan zijn deelplafond: dat controleert het model elk uur.
      </Takeaway>

      <div className="grid two">
        <Card title="Bezetting per organisatie" subtitle="Uitgevoerd werk gedeeld door de beschikbare capaciteit over de hele periode">
          <div className="list">
            {orgs.map((o) => (
              <div key={o}>
                <div className="row" style={{ marginBottom: 6 }}><span className="dot" style={{ background: orgColor(o) }} /><strong>{orgName(o)}</strong></div>
                <Compare local={n(abm.local.summary.organisations[o].utilisation)} sharing={n(abm.sharing.summary.organisations[o].utilisation)} fmt={(v) => pct(v, 1)} max={1} />
              </div>
            ))}
          </div>
        </Card>

        <Card title="Hoe lang zijn de wachtrijen?" subtitle={`Openstaand eigen werk per organisatie, ${res === "day" ? "hoogste waarde per dag" : "per uur"}, in referentie-GPU-uren. ${MODE_LABEL[mode]}.`}>
          <div style={{ height: 250 }}>
            <ResponsiveContainer>
              <LineChart data={queues} margin={{ top: 8, right: 12, bottom: 0, left: -10 }}>
                <CartesianGrid stroke={CHART.grid} vertical={false} />
                <XAxis dataKey="t" ticks={ticks} tickFormatter={(v) => shortTick(String(v), res)} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
                <YAxis tick={CHART.tick} width={48} axisLine={false} tickLine={false} />
                <Tooltip cursor={CHART.cursor} content={<ChartTip labelFmt={(l) => timeLabel(String(l))} name={orgName} value={(v) => `${nf(1).format(v)} GPU-uur`} />} />
                {orgs.map((o) => (
                  <Line key={o} type="monotone" dataKey={o} stroke={orgColor(o)} strokeOpacity={hl.opacity(o)} strokeWidth={hl.active === o ? 2.5 : 1.6} dot={false} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <HoverLegend hl={hl} items={orgs.map((o) => ({ key: o, label: orgName(o), color: orgColor(o) }))} />
        </Card>
      </div>
    </>
  );
}
