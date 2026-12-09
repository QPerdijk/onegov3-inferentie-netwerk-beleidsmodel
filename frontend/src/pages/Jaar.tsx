import { useEffect, useMemo, useState } from "react";
import { Area, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceArea, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { yearApi, type YearDay, type YearEvent, type YearResult } from "../api";
import { PlanningRules, VariantComparison } from "./JaarVergelijking";
import { CHART, Card, ErrorBox, Loading, Pill, Stat, eur, nf, pct, seconds, siteColor, useApp } from "../ui";

type Mode = "naive" | "coordinated";
const MODE_LABEL: Record<Mode, string> = { naive: "Naïef", coordinated: "Gecoördineerd" };
const MONTHS = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const DAY_TYPE_LABEL: Record<string, string> = { werkdag: "werkdag", maandag: "maandag", vrijdag: "vrijdag", weekend: "weekend", feestdag: "feestdag" };

const fmtDate = (iso: string) => {
  const [, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]}`;
};
const factorText = (tiers: YearEvent["tiers"]) =>
  Object.entries(tiers)
    .map(([t, f]) => `${t} ${typeof f === "number" ? `×${nf(2).format(f)}` : `×${nf(1).format(f.factor_from)} → ×${nf(1).format(f.factor_to)}`}`)
    .join(", ");

export default function Jaar() {
  const { catalog, variant, orgName } = useApp();
  const [mode, setMode] = useState<Mode>("coordinated");
  const [data, setData] = useState<YearResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [base, setBase] = useState<YearResult | null>(null);

  useEffect(() => {
    // Bij een andere variant dan basis: ook het basisbeleid ophalen om te vergelijken.
    setBase(null);
    if (variant === "basis") return;
    yearApi.run("basis", mode).then(setBase).catch(() => setBase(null));
  }, [variant, mode]);

  useEffect(() => {
    setData(null);
    yearApi
      .run(variant, mode)
      .then((r) => {
        setData(r);
        setError(null);
      })
      .catch((e: Error) => setError(e.message));
  }, [variant, mode]);

  const orgs = catalog.network.organisations.map((o) => o.id);
  // Een organisatie krijgt de kleur van haar eigen locatie, zoals op de andere pagina's.
  const orgColor = (org: string, i: number) => siteColor(catalog.network.sites.find((s) => s.owner === org)?.id ?? org, i);
  const govCapacity = catalog.network.sites.filter((s) => s.kind === "overheid").reduce((sum, s) => sum + s.gpus * s.speed_factor * 24, 0);
  const eventNames = useMemo(() => {
    const m = new Map<string, string>();
    data?.assumptions.seasons.concat(data.assumptions.peaks).forEach((e) => m.set(e.id, e.name));
    return m;
  }, [data]);

  const daily = useMemo(
    () =>
      (data?.days ?? []).map((d: YearDay) => ({
        date: d.date,
        ...Object.fromEntries(orgs.map((o) => [o, d.demand_gpu_hours[o] ?? 0])),
        capaciteit: govCapacity,
        binnen_norm: d.within_norm_share === null ? null : Math.round(d.within_norm_share * 1000) / 10,
        uvo_eigen: d.sites["uvo-rc1"]?.own_users_within_norm_share == null ? null : Math.round((d.sites["uvo-rc1"].own_users_within_norm_share as number) * 1000) / 10,
      })),
    [data, orgs, govCapacity],
  );
  const monthTicks = useMemo(() => (data ? data.days.filter((d) => d.date.endsWith("-01")).map((d) => d.date) : []), [data]);
  const peaks = data?.assumptions.peaks ?? [];
  const year = data?.year ?? 2027;
  const worst = useMemo(
    () => [...(data?.days ?? [])].sort((a, b) => (a.within_norm_share ?? 1) - (b.within_norm_share ?? 1)).slice(0, 10),
    [data],
  );
  const t = data?.total;

  return (
    <>
      <Card title="Wat is het jaarmodel?" subtitle="De dagsimulatie van de starter-repo, 365 keer, met een kalender van aannames.">
        <p>
          Elke dag van {year} is de gewone werkdag uit de starter-repo, vermenigvuldigd met factoren per organisatie en urgentie:
          <strong> groei</strong> door het jaar, de <strong>dagsoort</strong> (maandag, vrijdag, weekend, feestdag), <strong>vakanties</strong> en
          <strong> pieken</strong> rond wettelijke termijnen. De pieken bij de uitvoeringsorganisatie volgen het patroon van een belastingdienst:
          de aangifte inkomstenbelasting (1 maart tot 1 mei) en de btw-aangifte na elk kwartaal. De router, de simulator en de verrekening zijn
          die van de starter-repo; alleen de vraag verandert per dag.
        </p>
        <p className="note">
          De kalenderdata zijn publieke feiten; de hoogte van de pieken is verzonnen. Alles staat met uitleg in <code>config/jaar.yaml</code> en
          <code> docs/JAARMODEL.md</code>. Pas het bestand aan en klik op ↻ om opnieuw te rekenen (duurt ongeveer 15 seconden).
        </p>
        <div className="row">
          <span className="muted">Routering:</span>
          <div className="segmented">
            {(["naive", "coordinated"] as Mode[]).map((m) => (
              <button key={m} className={mode === m ? "on" : ""} onClick={() => setMode(m)}>{MODE_LABEL[m]}</button>
            ))}
          </div>
        </div>
      </Card>

      <ErrorBox error={error} />
      {!data && !error && <Loading text="Een jaar wordt gesimuleerd (365 dagen, ongeveer 15 seconden de eerste keer)…" />}

      {data && t && (
        <>
          <div className="stats">
            <Stat label="Vraag over het jaar" value={`${nf(0).format(t.gpu_hours)} uur`} hint="referentie-GPU-uren" />
            <Stat label="Gemiddelde wachttijd" value={seconds(t.mean_delay_s)} />
            <Stat label="Werk binnen norm" value={pct(t.within_norm_share, 1)} />
            <Stat label="Elders uitgevoerd" value={pct(t.migrated_work_share, 1)} />
            <Stat label="Verrekend binnen federatie" value={eur(t.federation_eur, 0)} />
            <Stat label="Betaald buiten overheid" value={eur(t.external_eur, 0)} />
            <Stat label="Dagen met werk dat niet klaar kwam" value={t.days_with_unfinished} tone={t.days_with_unfinished ? "bad" : undefined} hint={`${nf(0).format(t.unfinished_chunks)} stukjes werk`} />
            {data.planning?.carry_over_tiers?.length ? (
              <Stat label="Dagen waarop batch doorschoof" value={t.days_with_carry_out ?? 0} hint={`${nf(0).format(t.carried_out_chunks ?? 0)} stukjes naar de volgende dag`} />
            ) : null}
          </div>

          {base && <VariantComparison base={base} cur={data} />}
          {data.planning && <PlanningRules planning={data.planning} orgName={orgName} />}
          {variant === "basis" && (
            <p className="note">
              Kies bovenaan de variant <strong>batchplanning</strong> of <strong>batchplanning-voorrang</strong> om te zien wat een deadline
              per batchopdracht en doorschuiven naar de volgende dag doen, vergeleken met dit basisbeleid.
            </p>
          )}

          <Card title="Vraag per dag" subtitle="Rekenwerk per dag per organisatie, gestapeld, in referentie-GPU-uren. Witte lijn: capaciteit van de vier overheidslocaties samen. Gekleurde banden: pieken uit config/jaar.yaml.">
            <div style={{ height: 320 }}>
              <ResponsiveContainer>
                <ComposedChart data={daily} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  {peaks.map((p) => (
                    <ReferenceArea key={p.id} x1={`${year}-${p.from}`} x2={`${year}-${p.to}`} fill={orgColor(p.org ?? "", 0)} fillOpacity={0.1} ifOverflow="hidden" />
                  ))}
                  <XAxis dataKey="date" ticks={monthTicks} tickFormatter={(v) => MONTHS[Number(String(v).slice(5, 7)) - 1]} tick={CHART.tick} />
                  <YAxis tick={CHART.tick} width={48} />
                  <Tooltip cursor={CHART.cursor} labelFormatter={(v) => fmtDate(String(v))} formatter={(v, n) => [`${nf(0).format(v as number)} uur`, n === "capaciteit" ? "Capaciteit overheid" : orgName(String(n))]} />
                  <Legend formatter={(v) => (v === "capaciteit" ? "Capaciteit overheid" : orgName(String(v)))} />
                  {orgs.map((o, i) => (
                    <Area key={o} type="stepAfter" dataKey={o} stackId="v" stroke={orgColor(o, i)} fill={orgColor(o, i)} fillOpacity={0.45} isAnimationActive={false} />
                  ))}
                  <Line type="stepAfter" dataKey="capaciteit" stroke="#e8ecf5" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <p className="note">
              De capaciteit is het maximum als al het werk overal heen kon. Dat kan niet: bijzondere data (de helft van de vraag van de
              uitvoeringsorganisatie) moet thuis blijven. Daarom ontstaan wachtrijen ruim onder deze lijn.
            </p>
          </Card>

          <Card title="Hoe goed werkt het netwerk per dag?" subtitle="Aandeel van het werk dat binnen de wachttijdnorm klaar was: alles samen, en de eigen medewerkers van de uitvoeringsorganisatie.">
            <div style={{ height: 260 }}>
              <ResponsiveContainer>
                <LineChart data={daily} margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke={CHART.grid} vertical={false} />
                  <XAxis dataKey="date" ticks={monthTicks} tickFormatter={(v) => MONTHS[Number(String(v).slice(5, 7)) - 1]} tick={CHART.tick} />
                  <YAxis domain={[0, 100]} unit="%" tick={CHART.tick} width={48} />
                  <Tooltip cursor={CHART.cursor} labelFormatter={(v) => fmtDate(String(v))} formatter={(v, n) => [`${v}%`, n === "binnen_norm" ? "Alle werk binnen norm" : "Eigen medewerkers uitvoering binnen norm"]} />
                  <Legend formatter={(v) => (v === "binnen_norm" ? "Alle werk binnen norm" : "Eigen medewerkers uitvoeringsorganisatie")} />
                  <Line type="monotone" dataKey="binnen_norm" stroke={CHART.positive} dot={false} strokeWidth={1.5} isAnimationActive={false} />
                  <Line type="monotone" dataKey="uvo_eigen" stroke={siteColor("uvo-rc1")} dot={false} strokeWidth={1.5} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Card>

          <div className="grid two">
            <Card title="Per maand" subtitle={`${MODE_LABEL[mode]}, variant ${data.variant}`}>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Maand</th><th className="num">Vraag (uur)</th><th className="num">Wachttijd</th><th className="num">Binnen norm</th><th className="num">Elders</th><th className="num">Extern</th><th className="num">Niet klaar</th></tr>
                  </thead>
                  <tbody>
                    {data.months.map((m) => (
                      <tr key={m.month}>
                        <td>{m.label}</td>
                        <td className="num">{nf(0).format(m.gpu_hours)}</td>
                        <td className="num">{seconds(m.mean_delay_s)}</td>
                        <td className={`num ${(m.within_norm_share ?? 1) < 0.9 ? "neg" : ""}`}>{pct(m.within_norm_share, 1)}</td>
                        <td className="num">{pct(m.migrated_work_share)}</td>
                        <td className="num">{eur(m.external_eur, 0)}</td>
                        <td className="num">{m.unfinished_chunks || "–"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card title="De tien zwaarste dagen" subtitle="Laagste aandeel werk binnen de norm">
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Dag</th><th>Wat speelt er</th><th className="num">Vraag</th><th className="num">Binnen norm</th><th className="num">Niet klaar</th></tr>
                  </thead>
                  <tbody>
                    {worst.map((d) => (
                      <tr key={d.date}>
                        <td>{d.weekday} {fmtDate(d.date)}<div className="muted" style={{ fontSize: 12 }}>{d.holiday ?? DAY_TYPE_LABEL[d.day_type]}</div></td>
                        <td>{d.events.map((e) => <Pill key={e} tone="warn">{eventNames.get(e) ?? e}</Pill>)}</td>
                        <td className="num">{nf(0).format(d.gpu_hours)} uur</td>
                        <td className="num neg">{pct(d.within_norm_share)}</td>
                        <td className="num">{d.unfinished_chunks || "–"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>

          <Card title="Aannames" subtitle="Uit config/jaar.yaml. 'Feit' is een publiek kalenderfeit; 'aanname' is door ons verzonnen en niet gemeten.">
            <div className="stats">
              <Stat label="Groei per maand" value={pct(data.assumptions.growth.per_month, 1)} hint={data.assumptions.growth.aanname} />
              {Object.entries(data.assumptions.day_types).map(([k, v]) => (
                <Stat
                  key={k}
                  label={k}
                  value={Object.entries(v).filter(([kk]) => kk !== "aanname").map(([kk, f]) => `${kk} ×${nf(2).format(f as number)}`).join(", ")}
                  hint={String(v.aanname ?? "")}
                />
              ))}
            </div>
            <p className="note">Feestdagen in {year}: {Object.entries(data.holidays).map(([d, n]) => `${n} (${fmtDate(d)})`).join(", ")}.</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr><th>Periode</th><th>Organisatie</th><th>Wanneer</th><th>Factor</th><th>Feit</th><th>Aanname</th></tr>
                </thead>
                <tbody>
                  {data.assumptions.seasons.concat(data.assumptions.peaks).map((e) => (
                    <tr key={e.id}>
                      <td><strong>{e.name}</strong></td>
                      <td>{e.org ? orgName(e.org) : "iedereen"}</td>
                      <td style={{ whiteSpace: "nowrap" }}>{fmtDate(`${year}-${e.from}`)} – {fmtDate(`${year}-${e.to}`)}</td>
                      <td>{factorText(e.tiers)}</td>
                      <td>{e.feit}</td>
                      <td className="muted">{e.aanname}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="note">
              Factoren vermenigvuldigen: een zaterdag in de laatste week van de aangifte is weekend (×0,08) maal de piek maal de groei.
              Elke dag begint met lege wachtrijen; werk dat na 8 uur doorlopen na middernacht niet klaar is, telt als &lsquo;niet klaar&rsquo; en
              schuift niet door naar de volgende dag. Het verloop binnen een dag is dat van de gewone werkdag.
            </p>
          </Card>
        </>
      )}
    </>
  );
}
