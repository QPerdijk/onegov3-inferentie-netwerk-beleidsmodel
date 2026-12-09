// Jaarmodel: vergelijking van een beleidsvariant met het basisbeleid, en de planningsregels voor batchwerk
// (deadline per opdracht, plafond, voorrang, doorschuiven) uit config/variants/*.yaml.
import type { ReactNode } from "react";
import type { YearAggregate, YearPlanning, YearResult } from "../api";
import { Card, eur, nf, pct, seconds } from "../ui";

type TierTotals = { gpu: number; within: number | null; mean: number | null; unfinished: number };

function tierTotals(total: YearAggregate, tier: string): TierTotals {
  let gpu = 0, within = 0, mean = 0, unfinished = 0, wGpu = 0, mGpu = 0;
  for (const [key, v] of Object.entries(total.org_tier)) {
    if (key.split("/")[1] !== tier) continue;
    gpu += v.gpu_hours;
    unfinished += v.unfinished_chunks ?? 0;
    if (v.within_norm_share != null) { within += v.within_norm_share * v.gpu_hours; wGpu += v.gpu_hours; }
    if (v.mean_delay_s != null) { mean += v.mean_delay_s * v.gpu_hours; mGpu += v.gpu_hours; }
  }
  return { gpu, within: wGpu ? within / wGpu : null, mean: mGpu ? mean / mGpu : null, unfinished };
}

export const duration = (item: { max_delay_h?: number; max_delay_s?: number; within_h?: number; within_s?: number }) => {
  const h = item.max_delay_h ?? item.within_h ?? (item.max_delay_s ?? item.within_s ?? 0) / 3600;
  return h >= 48 && h % 24 === 0 ? `${h / 24} dagen` : `${nf(h % 1 ? 1 : 0).format(h)} uur`;
};

type Row = { label: ReactNode; base: number | null; cur: number | null; fmt: (v: number | null) => string; better: "lower" | "higher" | null; note?: string };

export function VariantComparison({ base, cur }: { base: YearResult; cur: YearResult }) {
  const bi = tierTotals(base.total, "interactief"), ci = tierTotals(cur.total, "interactief");
  const bb = tierTotals(base.total, "batch"), cb = tierTotals(cur.total, "batch");
  const n0 = (v: number | null) => (v == null ? "–" : nf(0).format(v));
  const rows: Row[] = [
    { label: "Interactief werk binnen de norm (60 s)", base: bi.within, cur: ci.within, fmt: (v) => pct(v, 1), better: "higher" },
    { label: "Interactief werk dat niet klaar kwam", base: bi.unfinished, cur: ci.unfinished, fmt: n0, better: "lower", note: "stukjes van hoogstens 5 minuten rekentijd" },
    { label: "Batchwerk binnen zijn deadline", base: bb.within, cur: cb.within, fmt: (v) => pct(v, 1), better: "higher", note: "basis: 8 uur voor alles; variant: de deadline van die opdracht" },
    { label: "Batchwerk afgeschreven (niet klaar)", base: bb.unfinished, cur: cb.unfinished, fmt: n0, better: "lower" },
    { label: "Batchwerk doorgeschoven naar de volgende dag", base: base.total.carried_out_chunks ?? 0, cur: cur.total.carried_out_chunks ?? 0, fmt: n0, better: null, note: "zelfde stukje kan meer dagen doorschuiven" },
    { label: "Gemiddelde wachttijd batch", base: bb.mean, cur: cb.mean, fmt: seconds, better: null, note: "werk dat doorschuift, wacht langer maar komt wel af" },
    { label: "Gemiddelde wachttijd interactief", base: bi.mean, cur: ci.mean, fmt: seconds, better: "lower" },
    { label: "Betaald buiten de overheid", base: base.total.external_eur, cur: cur.total.external_eur, fmt: (v) => eur(v, 0), better: "lower" },
    { label: "Verrekend binnen de federatie", base: base.total.federation_eur, cur: cur.total.federation_eur, fmt: (v) => eur(v, 0), better: null },
  ];
  const tone = (r: Row) => {
    if (r.better == null || r.base == null || r.cur == null) return "";
    const d = r.cur - r.base;
    if (Math.abs(d) < 1e-9 || Math.abs(d) / Math.max(Math.abs(r.base), 1e-9) < 0.002) return "";
    return (d < 0) === (r.better === "lower") ? "pos" : "neg";
  };
  return (
    <Card title={`Wat verandert er met '${cur.variant}' ten opzichte van het basisbeleid?`} subtitle="Hele jaar, zelfde vraag en zelfde routering; alleen de regels van de variant verschillen. Groen is beter, rood slechter.">
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Over het hele jaar</th><th className="num">Basis</th><th className="num">{cur.variant}</th><th>Toelichting</th></tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <td>{r.label}</td>
                <td className="num" style={{ whiteSpace: "nowrap" }}>{r.fmt(r.base)}</td>
                <td className={`num ${tone(r)}`} style={{ whiteSpace: "nowrap" }}><strong>{r.fmt(r.cur)}</strong></td>
                <td className="muted" style={{ fontSize: 12 }}>{r.note ?? ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {(cur.total.left_at_year_end_chunks ?? 0) > 0 && (
        <p className="note">Op 31 december staan nog {cur.total.left_at_year_end_chunks} stukjes batchwerk in de wachtrij; die vallen buiten dit jaar.</p>
      )}
    </Card>
  );
}

export function PlanningRules({ planning, orgName }: { planning: YearPlanning; orgName: (id: string) => string }) {
  return (
    <Card title="Planningsregels voor batchwerk in deze variant" subtitle="Uit config/variants. 'Feit' is een publieke termijn; 'aanname' is door ons gekozen en niet gemeten.">
      {planning.deadlines && planning.deadlines.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Opdracht</th><th>Organisatie</th><th>Deadline</th><th>Feit</th><th>Aanname</th></tr>
            </thead>
            <tbody>
              {planning.deadlines.map((d, i) => (
                <tr key={i}>
                  <td><strong>{d.werk ?? `${d.task ?? "alle taken"} (${d.tier})`}</strong></td>
                  <td>{d.org ? orgName(d.org) : "iedereen"}</td>
                  <td style={{ whiteSpace: "nowrap" }}>{duration(d)}</td>
                  <td>{d.feit ?? ""}</td>
                  <td className="muted">{d.aanname ?? ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ul className="plain-list">
        {planning.max_delay_cap?.map((c, i) => (
          <li key={i}><strong>Plafond:</strong> {c.tier}-werk wacht nooit langer dan {duration(c)}, wat de opdrachtgever ook meegeeft. <span className="muted">{c.aanname}</span></li>
        ))}
        {planning.promotion && (
          <li><strong>Voorrang:</strong> {planning.promotion.tier}-werk dat binnen {duration(planning.promotion)} af moet, krijgt de voorrang van {planning.promotion.to_tier}-werk. <span className="muted">{planning.promotion.aanname}</span></li>
        )}
        {!planning.promotion && <li><strong>Geen voorrang:</strong> batchwerk blijft achter kritiek en interactief werk, ook als zijn deadline nadert.</li>}
        {planning.carry_over_tiers && planning.carry_over_tiers.length > 0 && (
          <li><strong>Doorschuiven:</strong> {planning.carry_over_tiers.join(", ")}-werk dat na de nacht niet klaar is, blijft in de wachtrij van de volgende dag (vanaf 08:00) in plaats van te worden afgeschreven.</li>
        )}
      </ul>
      <p className="note">Zonder deadline-regel geldt de norm van de tier (batch: 8 uur). Kritiek en interactief werk houden hun norm en schuiven niet door.</p>
    </Card>
  );
}
