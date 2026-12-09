// ABM agents: what each organisation was told to do (its parameters), and how that played out.
import { useState } from "react";
import { MODEL_LABEL, MODE_LABEL, CLASS_LABEL, TIER_LABEL, n, useAbm } from "../../abm";
import { Card, Field, Info, PageIntro, Pill, Segmented, Takeaway, eur, nf, pct } from "../../ui";

const ROLE_LABEL: Record<string, string> = { ministerie: "Ministerie", uitvoeringsorganisatie: "Uitvoeringsorganisatie", provincie: "Provincie", gemeente: "Gemeente" };

function Param({ label, value, info }: { label: string; value: string; info: string }) {
  return (
    <div className="param">
      <span>{label}<Info>{info}</Info></span>
      <strong>{value}</strong>
    </div>
  );
}

export default function AbmOrganisaties() {
  const { inputs, sharing, orgs, orgName, orgColor } = useAbm();
  const [pressure, setPressure] = useState<"0" | "0.5" | "1">("0");
  const [tier, setTier] = useState("interactief");
  const mult = inputs.tiers.find((t) => t.id === tier)?.price_multiplier ?? 1;

  // Price formula from abm/agents.py (quote) and the buyer's limit from abm/model.py (Router.choose).
  const price = (provider: string, buyer: string) => {
    const p = inputs.agents[provider];
    const b = inputs.agents[buyer];
    const offer = p.tariff_eur_per_gpu_hour * (1 + p.settings.scarcity_markup * Number(pressure));
    return offer * Math.max(p.settings.min_price_fraction, 1 - b.settings.bargaining_discount) * mult;
  };
  const limit = (buyer: string) => inputs.agents[buyer].settings.max_buy_eur_per_gpu_hour * mult;

  return (
    <>
      <PageIntro question="Hoe gedraagt elke organisatie zich?">
        Elke organisatie is een agent met eigen spelregels: hoeveel ze voor zichzelf beschermt, hoeveel ze maximaal deelt, welke korting ze bedingt
        en hoeveel ze bij drukte extra vraagt. Dit zijn <strong>aannames</strong> uit <code>abm/config.yaml</code>, geen metingen van echte organisaties.
        Macht verandert alleen de prijs, nooit wat er met gegevens mag of de volgorde kritiek–interactief–batch.
      </PageIntro>

      <div className="grid two">
        {orgs.map((o) => {
          const a = inputs.agents[o];
          const s = sharing.summary.organisations[o];
          return (
            <Card key={o} title={<span className="row"><span className="dot" style={{ background: orgColor(o) }} />{orgName(o)}</span>} subtitle={`${ROLE_LABEL[a.role] ?? a.role} · ${a.site_name}`}>
              <div className="agent-cap">
                <div><span className="muted">Capaciteit per uur</span><strong>{nf(1).format(a.capacity_ref_per_hour)}</strong><small>{a.gpus} GPU&apos;s × {nf(2).format(a.speed_factor)}</small></div>
                <div><span className="muted">Basistarief</span><strong>{eur(a.tariff_eur_per_gpu_hour)}</strong><small>per echt GPU-uur</small></div>
                <div><span className="muted">Modellen</span><div className="pills" style={{ marginTop: 4 }}>{a.model_classes.map((m) => <Pill key={m}>{MODEL_LABEL[m] ?? m}</Pill>)}</div></div>
              </div>
              <div className="params">
                <Param label="Deelt hoogstens" value={pct(a.max_share)} info="Plafond voor alle andere organisaties samen, per uur. Ook kritiek werk kan dit niet passeren." />
                <Param label="Beschermt eigen werk" value={pct(a.settings.own_protection)} info="Dit deel van de eigen openstaande vraag wordt eerst van de capaciteit afgehaald, voordat er iets wordt aangeboden." />
                <Param label="Korting als koper" value={pct(a.settings.bargaining_discount)} info="Hoeveel korting deze organisatie bedingt als ze capaciteit inkoopt. De aanbieder gaat nooit onder zijn minimumprijs." />
                <Param label="Opslag bij drukte" value={pct(a.settings.scarcity_markup)} info="Hoeveel duurder deze organisatie haar capaciteit maakt als ze zelf helemaal vol zit." />
                <Param label="Kooplimiet" value={eur(a.settings.max_buy_eur_per_gpu_hour)} info="Boven deze prijs per GPU-uur (maal de urgentiefactor) koopt deze organisatie niet in en wacht ze liever." />
                <Param label="Minimumprijs" value={pct(a.settings.min_price_fraction)} info="Als aanbieder geeft deze organisatie nooit meer korting dan tot dit deel van haar vraagprijs." />
              </div>
              <div className="pills">
                <span className="muted" style={{ fontSize: 12 }}>Neemt van anderen aan:</span>
                {a.accepts_from_others.data_classes.map((d) => <Pill key={d} tone="info">{CLASS_LABEL[d] ?? d}</Pill>)}
                {a.accepts_from_others.tiers.map((t) => <Pill key={t}>{TIER_LABEL[t] ?? t}</Pill>)}
              </div>
              <div className="agent-result">
                <div><span>Bezet</span><strong>{pct(s.utilisation)}</strong></div>
                <div><span>Liet elders doen</span><strong>{pct(s.own_demand_remote_work_share)}</strong></div>
                <div><span>Deed voor anderen</span><strong>{pct(s.executed_for_others_share)}</strong></div>
                <div><span>Netto</span><strong className={s.net_credit_eur >= 0 ? "pos" : "neg"}>{eur(s.net_credit_eur, 0)}</strong></div>
              </div>
              <p className="note">Resultaat {MODE_LABEL.sharing.toLowerCase()}. Gemiddelde wachtrij {nf(1).format(n(s.queue_mean_ref_gpu_hours))} GPU-uur, piek {nf(1).format(s.queue_peak_ref_gpu_hours)}.</p>
            </Card>
          );
        })}
      </div>

      <Card
        title="Welke prijs betaalt wie?"
        subtitle="Prijs per echt GPU-uur die een koper (rij) aan een aanbieder (kolom) betaalt, volgens de formule van het model. Rood: boven de kooplimiet, dan wacht de koper liever."
        actions={
          <div className="row">
            <Field label="Urgentie"><Segmented value={tier} onChange={setTier} options={inputs.tiers.map((t) => ({ id: t.id, label: t.label }))} /></Field>
            <Field label="Hoe druk is de aanbieder zelf?">
              <Segmented value={pressure} onChange={setPressure} options={[{ id: "0", label: "Rustig" }, { id: "0.5", label: "Half vol" }, { id: "1", label: "Vol" }]} />
            </Field>
          </div>
        }
      >
        <div className="table-wrap">
          <table className="matrix">
            <thead>
              <tr><th>Koper ↓ · aanbieder →</th>{orgs.map((p) => <th key={p}>{orgName(p)}</th>)}<th>Kooplimiet</th></tr>
            </thead>
            <tbody>
              {orgs.map((b) => (
                <tr key={b}>
                  <td><span className="swatch" style={{ background: orgColor(b) }} />{orgName(b)}</td>
                  {orgs.map((p) => {
                    if (p === b) return <td key={p} className="muted">eigen</td>;
                    const v = price(p, b);
                    return <td key={p} className={v > limit(b) + 1e-9 ? "neg" : ""}>{eur(v)}</td>;
                  })}
                  <td className="muted">{eur(limit(b))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">
          prijs = basistarief × (1 + opslag bij drukte × drukte) × max(minimumprijs, 1 − korting koper) × urgentiefactor ({TIER_LABEL[tier]}: {nf(1).format(mult)}×).
          De router kiest de laagste prijs per referentie-GPU-uur, dus ook snelheid telt mee.
        </p>
        <Takeaway>
          Een koper met veel onderhandelingsmacht betaalt minder, maar komt niet eerder aan de beurt: kritiek werk gaat altijd voor, wie de koper ook is.
        </Takeaway>
      </Card>
    </>
  );
}
