// The ABM dashboard. One switch (ieder voor zich / overheden delen / plus onderzoek & markt) drives
// the whole page; hovering or clicking an organisation focuses every block on it.
import { useMemo, useState } from "react";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { KIND_LABEL, MODES, MODE_COLOR, MODE_HINT, MODE_LABEL, n, shortTick, ticksFor, timeLabel, useAbm, type AbmMode, type ModeResult } from "../../abm";
import { CHART, ChartTip, Details, Icon, Info, Kpi, eur, nf, pct } from "../../ui";
import NetworkMap from "./NetworkMap";
import { OUTCOME } from "./parts";

const MODE_NAME = MODE_LABEL;
// Every world is compared with "ieder voor zich"; that one itself with the most open world.
const OTHER: Record<AbmMode, AbmMode> = { local: "sharing", federation: "local", sharing: "local" };
const MODE_ICON = { local: "orgs", federation: "network", sharing: "gateway" } as const;
const USE = [
  { key: "own", label: "Eigen werk", color: "#9887ef" },
  { key: "other", label: "Werk voor anderen", color: "#00a888" },
  { key: "idle", label: "Stond stil", color: "#2b3550" },
] as const;

type Outcome = { self: number; partner: number; external: number; rejected: number; open: number; demand: number };
function outcomeOf(m: ModeResult, only: string | null): Outcome {
  const t: Outcome = { self: 0, partner: 0, external: 0, rejected: 0, open: 0, demand: 0 };
  for (const [o, s] of Object.entries(m.summary.organisations)) {
    if (only && o !== only) continue;
    t.self += n(s.local_ref_gpu_hours);
    t.partner += n(s.federatie_ref_gpu_hours);
    t.external += n(s.onderzoek_ref_gpu_hours) + n(s.commercieel_ref_gpu_hours);
    t.rejected += n(s.rejected_ref_gpu_hours);
    t.open += n(s.open_ref_gpu_hours);
    t.demand += n(s.demand_ref_gpu_hours);
  }
  return t;
}
const lateOf = (m: ModeResult, only: string | null) => m.summary.groups.filter((g) => !only || g.owner === only).reduce((t, g) => t + n(g.completed_late_items), 0);

function Delta({ now, other, lowerIsBetter, fmt }: { now: number; other: number; lowerIsBetter: boolean; fmt: (v: number) => string }) {
  if (Math.abs(now - other) < 1e-9) return <span className="muted">gelijk</span>;
  const better = lowerIsBetter ? now < other : now > other;
  return <span className={better ? "delta-up" : "delta-down"}>{now > other ? "▲" : "▼"} {fmt(Math.abs(now - other))}</span>;
}

export default function AbmDashboard() {
  const abm = useAbm();
  const { orgs, providers, orgName, orgColor, inputs } = abm;
  const kindOf = (o: string) => inputs.agents[o]?.kind ?? "overheid";
  const [mode, setMode] = useState<AbmMode>("sharing");
  const [hover, setHover] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);
  const focus = hover ?? pinned;
  const data = abm[mode];
  const other = abm[OTHER[mode]];
  const res = data.series.resolution;
  const capacity = (o: string) => inputs.agents[o].capacity_ref_per_hour;
  const otherName = MODE_NAME[OTHER[mode]].toLowerCase();

  // Headline numbers for the whole network, in the chosen world, compared with the other one.
  const doneShare = (m: ModeResult) => { const t = outcomeOf(m, null); return (t.self + t.partner + t.external) / (t.demand || 1); };
  const kpis = [
    { icon: "check" as const, label: "Werk gedaan", info: "Deel van al het binnengekomen werk dat is uitgevoerd, zelf of door een partner.", now: doneShare(data) * 100, oth: doneShare(other) * 100, fmt: (v: number) => `${nf(1).format(v)}%`, dfmt: (v: number) => `${nf(1).format(v)} pt`, lower: false, neutral: false },
    { icon: "bolt" as const, label: "Geweigerd", info: "Stuks werk die nergens konden draaien, bijvoorbeeld omdat het model ontbrak.", now: data.summary.totals.rejected_items, oth: other.summary.totals.rejected_items, fmt: (v: number) => nf(0).format(v), dfmt: (v: number) => nf(0).format(v), lower: true, neutral: false },
    { icon: "clock" as const, label: "Te laat klaar", info: "Stuks werk die na hun deadline klaar kwamen (1 uur voor kritiek en interactief werk).", now: data.summary.totals.completed_late_items, oth: other.summary.totals.completed_late_items, fmt: (v: number) => nf(0).format(v), dfmt: (v: number) => nf(0).format(v), lower: true, neutral: false },
    { icon: "settlement" as const, label: "Kosten overheid", info: "Wat de GPU's van de overheden kostten, plus wat er aan onderzoek en de commerciële aanbieder is betaald. Wat overheden elkaar betalen telt niet dubbel. Meer werk gedaan = meer kosten.", now: data.summary.totals.public_cost_eur, oth: other.summary.totals.public_cost_eur, fmt: (v: number) => eur(v, 0), dfmt: (v: number) => eur(v, 0), lower: true, neutral: true },
  ];

  // Focus panel: where the work of the focused organisation (or of everyone) went.
  const outside = focus !== null && kindOf(focus) !== "overheid";
  const out = outcomeOf(data, outside ? null : focus);
  const outOther = outcomeOf(other, outside ? null : focus);
  // An outside provider has no work of its own: show for whom it worked instead.
  const helped = outside ? data.summary.flows.filter((f) => f.to === focus && f.from !== focus && f.ref_gpu_hours > 0) : [];
  const helpedTotal = helped.reduce((t, f) => t + f.ref_gpu_hours, 0);
  const donut = outside
    ? helped.map((f) => ({ key: f.from, name: orgName(f.from), color: orgColor(f.from), value: f.ref_gpu_hours }))
    : OUTCOME.map((o) => ({ key: o.key, name: o.label, color: o.color, value: out[o.key as keyof Outcome] })).filter((d) => d.value > 1e-6);
  const donutTotal = outside ? helpedTotal : out.demand;
  const fs = focus ? data.summary.organisations[focus] : null;
  const fo = focus ? other.summary.organisations[focus] : null;

  // GPU use over time: own work, work for others and idle capacity, as a share of the capacity.
  const step = res === "day" ? 7 : data.summary.hours <= 168 ? 4 : 24;
  const stepLabel = res === "day" ? "per week" : step === 24 ? "per dag" : "per 4 uur";
  const usage = useMemo(() => {
    const labels = data.series.labels;
    const sel = focus ? [focus] : orgs;
    const rows: Record<string, string | number>[] = [];
    for (let i = 0; i < labels.length; i += step) {
      let own = 0;
      let oth = 0;
      let cap = 0;
      for (const o of sel) {
        const s = data.series.orgs[o];
        for (let j = i; j < Math.min(labels.length, i + step); j++) {
          own += s.own_ref_gpu_hours[j];
          oth += s.other_ref_gpu_hours[j];
          cap += s.capacity_ref_gpu_hours[j];
        }
      }
      const c = cap || 1;
      const ownP = Math.round((own / c) * 1000) / 10;
      const othP = Math.round((oth / c) * 1000) / 10;
      rows.push({ t: labels[i], own: ownP, other: othP, idle: Math.max(0, Math.round((100 - ownP - othP) * 10) / 10) });
    }
    return rows;
  }, [data, focus, orgs, step]);
  const usageTicks = useMemo(() => {
    const present = usage.map((r) => String(r.t));
    if (res === "day") {
      // Weekly points: label the first point of each month.
      const seen = new Set<string>();
      return present.filter((t) => { const m = t.slice(0, 7); if (seen.has(m)) return false; seen.add(m); return true; });
    }
    const set = new Set(present);
    return ticksFor(data.series.labels, res).filter((t) => set.has(t));
  }, [data, res, usage]);

  const lateRows = orgs.map((o) => ({ org: o, name: orgName(o), local: lateOf(abm.local, o), federation: lateOf(abm.federation, o), sharing: lateOf(abm.sharing, o) }));
  // Money: in "ieder voor zich" nobody pays anybody, so show the most open world instead.
  const moneyMode: AbmMode = mode === "local" ? "sharing" : mode;
  const money = abm[moneyMode];
  const net = providers
    .filter((o) => money.summary.organisations[o] && (kindOf(o) === "overheid" || Math.abs(money.summary.organisations[o].net_credit_eur) > 0.5))
    .map((o) => ({ org: o, name: orgName(o), net: Math.round(money.summary.organisations[o].net_credit_eur) }));
  const fade = (o: string) => (focus && focus !== o ? 0.25 : 1);
  const monthTick = (v: string) => {
    if (res !== "day") return shortTick(v, res);
    const months = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
    return months[Number(v.slice(5, 7)) - 1];
  };

  return (
    <div className="dash">
      <div className="mode-hero">
        <div className="mode-switch" role="tablist" aria-label="Welke wereld">
          {MODES.map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} className={mode === m ? "on" : ""} onClick={() => setMode(m)} style={mode === m ? { background: MODE_COLOR[m], color: m === "local" ? "#fff" : "#14112e" } : undefined}>
              <Icon name={MODE_ICON[m]} size={16} />
              {MODE_NAME[m]}
            </button>
          ))}
        </div>
        <p className="muted">
          {MODE_HINT[mode]}
          {" "}Zelfde jaar, zelfde werk. Ga over een organisatie voor details.
        </p>
      </div>

      <div className="kpis">
        {kpis.map((k) => (
          <Kpi key={k.label} icon={k.icon} label={k.label} info={k.info} value={k.fmt(k.now)}
            foot={<>{otherName}: <strong>{k.fmt(k.oth)}</strong> {!k.neutral && <Delta now={k.now} other={k.oth} lowerIsBetter={k.lower} fmt={k.dfmt} />}</>} />
        ))}
      </div>

      <div className="hero-grid">
        <section className="card netcard">
          <header className="card-head">
            <div>
              <h2>Het netwerk<Info>Bol = aanbieder van GPU&apos;s, groter = meer rekenkracht. Onderin, met gestippelde rand: aanbieders buiten de overheid; die zijn even groot getekend, hun echte rekenkracht staat in de tooltip. De gekleurde ring = hoe vol de GPU&apos;s zaten. Pijl = werk dat een ander uitvoerde; dikker = meer werk, kleur = wie hielp.</Info></h2>
              <p className="muted">{mode === "local" ? "Zonder delen: geen pijlen, en sommige organisaties moeten werk weigeren." : "Pijlen tonen wie werk voor wie deed. Ga over een pijl of bol."}</p>
            </div>
            {pinned && <button className="ghost" onClick={() => setPinned(null)}>Toon iedereen</button>}
          </header>
          <NetworkMap mode={mode} data={data} orgs={providers} kindOf={kindOf} orgName={orgName} orgColor={orgColor} capacity={capacity}
            active={focus} onHover={setHover} onPick={(o) => setPinned((p) => (o === null || p === o ? null : o))} />
        </section>

        <section className="card focus-card" style={focus ? { borderColor: orgColor(focus) } : undefined}>
          <header className="focus-head">
            {focus && <span className="dot" style={{ background: orgColor(focus) }} />}
            <h2>{focus ? orgName(focus) : "Alle overheden"}</h2>
            <span className="muted">{outside ? KIND_LABEL[kindOf(focus!)].toLowerCase() : MODE_NAME[mode].toLowerCase()}</span>
          </header>
          <p className="muted focus-q">{outside ? "Voor wie werkte deze aanbieder?" : `Wat gebeurde er met ${focus ? "haar" : "al het"} eigen werk?`}</p>
          <div className="donut">
            <ResponsiveContainer>
              <PieChart>
                <Pie data={donut} dataKey="value" nameKey="name" innerRadius="68%" outerRadius="94%" paddingAngle={donut.length > 1 ? 2 : 0} stroke="none" isAnimationActive={false} startAngle={90} endAngle={-270}>
                  {donut.map((d) => <Cell key={d.key} fill={d.color} />)}
                </Pie>
                <Tooltip
                  content={({ active, payload }) => {
                    if (!active || !payload?.length) return null;
                    const p = payload[0];
                    return (
                      <div className="chart-tip">
                        <div className="chart-tip-row"><i style={{ background: String(p.payload.color) }} /><span>{p.name}</span><strong>{pct(Number(p.value) / (donutTotal || 1), 1)}</strong></div>
                        <div className="chart-tip-note">{nf(0).format(Number(p.value))} rekenuur</div>
                      </div>
                    );
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-center">
              {outside ? (
                <>
                  <strong>{nf(0).format(helpedTotal)}</strong>
                  <span>rekenuur</span>
                </>
              ) : (
                <>
                  <strong>{pct((out.self + out.partner + out.external) / (out.demand || 1), 1)}</strong>
                  <span>gedaan</span>
                </>
              )}
            </div>
          </div>
          <div className="legend compact">
            {outside
              ? (donut.length ? donut : [{ key: "none", name: "Nog niemand", color: "#4a5570" }]).map((d) => <span key={d.key}><i style={{ background: d.color }} />{d.name}</span>)
              : OUTCOME.filter((o) => mode === "sharing" || o.key !== "external").map((o) => <span key={o.key}><i style={{ background: o.color }} />{o.label}</span>)}
          </div>
          {outside && fs && fo ? (
            <dl className="focus-stats">
              <div><dt>GPU&apos;s bezet</dt><dd>{pct(fs.utilisation, 1)}</dd><small>het grootste deel bleef vrij</small></div>
              <div><dt>{kindOf(focus!) === "commercieel" ? "Gefactureerd" : "Kostenvergoeding"}</dt><dd>{eur(fs.received_eur, 0)}</dd><small>{kindOf(focus!) === "commercieel" ? `${eur(inputs.agents[focus!].rate_eur_per_gpu_hour, 2)} per GPU-uur` : "alleen de eigen kosten"}</small></div>
              <div><dt>Rekenkracht</dt><dd>{nf(0).format(inputs.agents[focus!].capacity_ref_per_hour)}</dd><small>per uur ({nf(0).format(inputs.agents[focus!].gpus)} GPU&apos;s)</small></div>
              <div><dt>Mag ontvangen</dt><dd style={{ fontSize: 15 }}>{inputs.agents[focus!].accepts_from_others.data_classes.join(", ")}</dd><small>soorten gegevens</small></div>
              <div><dt>Wanneer</dt><dd style={{ fontSize: 15 }}>{inputs.agents[focus!].accepts_from_others.tiers.length === 3 ? "alles" : inputs.agents[focus!].accepts_from_others.tiers.join(", ")}</dd><small>{inputs.agents[focus!].window ? `${inputs.agents[focus!].window!.start}:00–${inputs.agents[focus!].window!.end}:00 niet beschikbaar` : "de hele dag"}</small></div>
              <div><dt>Energie</dt><dd>{nf(0).format(fs.energy_kwh)}</dd><small>kWh voor de overheid</small></div>
            </dl>
          ) : (
          <dl className="focus-stats">
            <div><dt>Geweigerd</dt><dd>{pct(out.rejected / (out.demand || 1), 1)}</dd><small>{otherName}: {pct(outOther.rejected / (outOther.demand || 1), 1)}</small></div>
            <div><dt>Elders gedaan</dt><dd>{pct((out.partner + out.external) / (out.demand || 1), 1)}</dd><small>{out.external > 0 ? `waarvan ${pct(out.external / (out.demand || 1), 1)} onderzoek/markt` : "bij een andere overheid"}</small></div>
            <div><dt>Te laat</dt><dd>{nf(0).format(lateOf(data, focus))}</dd><small>{otherName}: {nf(0).format(lateOf(other, focus))}</small></div>
            {fs && fo ? (
              <>
                <div><dt>GPU&apos;s bezet</dt><dd>{pct(fs.utilisation)}</dd><small>{otherName}: {pct(fo.utilisation)}</small></div>
                <div><dt>Deed voor anderen</dt><dd>{pct(fs.executed_for_others_share)}</dd><small>van wat haar GPU&apos;s deden</small></div>
                <div><dt>Kosten na verrekening</dt><dd>{eur(n(fs.total_cost_after_settlement_eur), 0)}</dd><small>{otherName}: {eur(n(fo.total_cost_after_settlement_eur), 0)}</small></div>
              </>
            ) : (
              <>
                <div><dt>Tussen overheden</dt><dd>{eur(data.summary.totals.federation_eur, 0)}</dd><small>betaald, tegen kostprijs</small></div>
                <div><dt>Naar buiten</dt><dd>{eur(data.summary.totals.external_eur, 0)}</dd><small>onderzoek en markt</small></div>
                <div><dt>Aanbieders</dt><dd>{providers.length}</dd><small>klik er een aan</small></div>
              </>
            )}
          </dl>
          )}
        </section>
      </div>

      <section className="card">
        <header className="card-head">
          <div>
            <h2>Hoe vol zaten de GPU&apos;s?<Info>Van alle GPU-capaciteit{focus ? ` van ${orgName(focus)}` : ""}: welk deel draaide eigen werk, welk deel werk voor anderen, en welk deel stond stil. Gemiddeld {stepLabel}.</Info></h2>
            <p className="muted">{focus ? orgName(focus) : "Alle overheden samen"} · {MODE_NAME[mode].toLowerCase()} · {stepLabel}</p>
          </div>
          <div className="legend">{USE.map((u) => <span key={u.key}><i style={{ background: u.color }} />{u.label}</span>)}</div>
        </header>
        <div style={{ height: 250 }}>
          <ResponsiveContainer>
            <AreaChart data={usage} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
              <defs>
                {USE.map((u) => (
                  <linearGradient key={u.key} id={`use-${u.key}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={u.color} stopOpacity={u.key === "idle" ? 0.5 : 0.95} />
                    <stop offset="100%" stopColor={u.color} stopOpacity={u.key === "idle" ? 0.25 : 0.6} />
                  </linearGradient>
                ))}
              </defs>
              <CartesianGrid stroke={CHART.grid} vertical={false} />
              <XAxis dataKey="t" ticks={usageTicks} tickFormatter={(v) => monthTick(String(v))} tick={CHART.tick} axisLine={{ stroke: CHART.axis }} tickLine={false} />
              <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} unit="%" tick={CHART.tick} axisLine={false} tickLine={false} />
              <Tooltip
                cursor={{ stroke: "rgba(255,255,255,0.35)", strokeWidth: 1 }}
                content={<ChartTip sort={false} labelFmt={(l) => `${res === "day" ? "Week vanaf " : ""}${timeLabel(String(l), step === 4)}`} name={(k) => USE.find((u) => u.key === k)?.label ?? k} value={(v) => `${nf(0).format(v)}%`} />}
              />
              {USE.map((u) => (
                <Area key={u.key} type="monotone" dataKey={u.key} stackId="u" stroke={u.key === "idle" ? "none" : u.color} strokeWidth={1.5} fill={`url(#use-${u.key})`} isAnimationActive={false} activeDot={u.key === "idle" ? false : { r: 4, stroke: "#0b1020", strokeWidth: 2 }} />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="grid two">
        <section className="card">
          <header className="card-head">
            <div>
              <h2>Wie kwam te laat?<Info>Stuks werk die na hun deadline klaar kwamen. Een helper is soms zelf vaker te laat, omdat haar GPU&apos;s bezig zijn met werk voor anderen.</Info></h2>
              <p className="muted">De drie werelden naast elkaar</p>
            </div>
            <div className="legend">{MODES.map((m) => <span key={m}><i style={{ background: MODE_COLOR[m] }} />{MODE_NAME[m]}</span>)}</div>
          </header>
          <div style={{ height: 250 }}>
            <ResponsiveContainer>
              <BarChart data={lateRows} layout="vertical" margin={{ top: 0, right: 20, bottom: 0, left: 0 }} barCategoryGap="18%" barGap={2}>
                <CartesianGrid stroke={CHART.grid} horizontal={false} />
                <XAxis type="number" tick={CHART.tick} axisLine={false} tickLine={false} tickFormatter={(v) => nf(0).format(v)} />
                <YAxis type="category" dataKey="name" width={160} tick={{ ...CHART.tick, fill: "#e8ecf5", fontSize: 12.5 }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={CHART.barCursor}
                  content={
                    <ChartTip sort={false} name={(k) => MODE_NAME[k as AbmMode]} value={(v) => `${nf(0).format(v)} stuks`}
                      note={(row) => {
                        if (!row) return null;
                        const d = Number(row.sharing) - Number(row.local);
                        return d === 0 ? "Geen verschil" : <>Met alles delen: {nf(0).format(Math.abs(d))} {d < 0 ? "minder" : "meer"} te laat dan ieder voor zich</>;
                      }} />
                  }
                />
                {MODES.map((m) => (
                  <Bar key={m} dataKey={m} radius={[0, 4, 4, 0]} isAnimationActive={false}>
                    {lateRows.map((r) => <Cell key={r.org} fill={MODE_COLOR[m]} fillOpacity={fade(r.org)} />)}
                  </Bar>
                ))}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="card">
          <header className="card-head">
            <div>
              <h2>Wie ontvangt, wie betaalt?<Info>Wat een aanbieder ontving min wat ze betaalde. Overheden en onderzoek rekenen alleen hun kosten door, zonder winst; de commerciële aanbieder stuurt een factuur. Opgeteld is het altijd nul.</Info></h2>
              <p className="muted">Saldo na de hele periode · {MODE_NAME[moneyMode].toLowerCase()}</p>
            </div>
            <div className="legend"><span><i style={{ background: CHART.positive }} />Ontvangt</span><span><i style={{ background: CHART.negative }} />Betaalt</span></div>
          </header>
          <div style={{ height: 250 }}>
            <ResponsiveContainer>
              <BarChart data={net} layout="vertical" margin={{ top: 0, right: 20, bottom: 0, left: 0 }} barCategoryGap="30%">
                <CartesianGrid stroke={CHART.grid} horizontal={false} />
                <XAxis type="number" tick={CHART.tick} axisLine={false} tickLine={false} tickFormatter={(v) => `€${nf(0).format(Math.abs(v) >= 1000 ? v / 1000 : v)}${Math.abs(v) >= 1000 ? "k" : ""}`} />
                <YAxis type="category" dataKey="name" width={160} tick={{ ...CHART.tick, fill: "#e8ecf5", fontSize: 12.5 }} axisLine={false} tickLine={false} />
                <ReferenceLine x={0} stroke="rgba(255,255,255,0.35)" />
                <Tooltip
                  cursor={CHART.barCursor}
                  content={
                    <ChartTip name={() => "Saldo"} value={(v) => `${v >= 0 ? "ontvangt" : "betaalt"} ${eur(Math.abs(v), 0)}`}
                      note={(row) => {
                        const o = row ? money.summary.organisations[String(row.org)] : undefined;
                        return o ? <>Ontvangen {eur(o.received_eur, 0)} · betaald {eur(o.paid_eur, 0)}</> : null;
                      }} />
                  }
                />
                <Bar dataKey="net" radius={4} isAnimationActive={false}>
                  {net.map((r) => <Cell key={r.org} fill={r.net >= 0 ? CHART.positive : CHART.negative} fillOpacity={fade(r.org)} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      <Details summary="Wat zit er niet in het model?">
        <ul className="plain-list">{(data.summary.limitations ?? []).map((l) => <li key={l}>{l}</li>)}</ul>
      </Details>
    </div>
  );
}
