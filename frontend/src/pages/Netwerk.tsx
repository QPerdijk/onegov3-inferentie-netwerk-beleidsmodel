import type { Site } from "../api";
import { Card, KIND_LABEL, Pill, Stat, eur, nf, pct, siteColor, useApp } from "../ui";

function SiteBlock({ site, index }: { site: Site; index: number }) {
  const { catalog } = useApp();
  const tiers = new Map(catalog.policy.tiers.map((t) => [t.id, t.label]));
  const classes = new Map(catalog.policy.data_classes.map((d) => [d.id, d.label]));
  const capacity = site.gpus * site.speed_factor;
  return (
    <div className="site" style={{ borderLeftColor: siteColor(site.id, index) }}>
      <div className="row" style={{ justifyContent: "space-between" }}>
        <strong>{site.name.replace(" (fictief)", "")}</strong>
        <code>{site.id}</code>
      </div>
      <dl className="kv">
        <dt>GPU's</dt>
        <dd>
          {site.gpus} × {nf(2).format(site.speed_factor)} = {nf(1).format(capacity)} ref-GPU's
        </dd>
        <dt>Modellen</dt>
        <dd>{site.models.join(", ")}</dd>
        <dt>Tarief</dt>
        <dd>{eur(site.tariff_eur_per_gpu_hour)} per GPU-uur</dd>
        <dt>Voor anderen</dt>
        <dd>
          max {pct(site.max_external_share)} van capaciteit;{" "}
          {site.accepts_from_others.data_classes.map((d) => classes.get(d) ?? d).join(", ")};{" "}
          {site.accepts_from_others.tiers.map((t) => tiers.get(t) ?? t).join(", ")}
        </dd>
        {site.availability.length > 0 && (
          <>
            <dt>Beschikbaar</dt>
            <dd>
              {site.availability.map((w, i) => (
                <div key={i}>
                  {w.start}:00–{w.end}:00 op {pct(w.share)} {w.reason ? `(${w.reason})` : ""}
                </div>
              ))}
            </dd>
          </>
        )}
      </dl>
      <div className="pills">
        {site.properties.map((p) => (
          <Pill key={p} tone="info">
            {p}
          </Pill>
        ))}
      </div>
    </div>
  );
}

export default function Netwerk() {
  const { catalog } = useApp();
  const { organisations, sites } = catalog.network;
  const external = sites.filter((s) => !s.owner);
  const govGpus = sites.filter((s) => s.owner).reduce((n, s) => n + s.gpus * s.speed_factor, 0);
  const extGpus = external.reduce((n, s) => n + s.gpus * s.speed_factor, 0);

  return (
    <>
      <div className="stats">
        <Stat label="Organisaties in de federatie" value={organisations.length} hint="vier rollen uit de brief" />
        <Stat label="Locaties" value={sites.length} hint={`${external.length} buiten de overheid`} />
        <Stat label="Overheidscapaciteit" value={`${nf(1).format(govGpus)}`} hint="referentie-GPU's" />
        <Stat label="Capaciteit daarbuiten" value={`${nf(1).format(extGpus)}`} hint="onderzoek en commercieel" />
      </div>

      <Card title="Federatie" subtitle="Elke organisatie heeft een eigen gateway en beheert haar eigen locaties.">
        <div className="grid two">
          {organisations.map((org) => (
            <div className="org-card" key={org.id}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <div>
                  <strong>{org.name.replace(" (fictief)", "")}</strong>
                  <div className="muted">
                    rol: {org.role} · gateway-poort {org.gateway_port}
                  </div>
                </div>
                <code>{org.id}</code>
              </div>
              {sites
                .filter((s) => s.owner === org.id)
                .map((s) => (
                  <SiteBlock key={s.id} site={s} index={sites.indexOf(s)} />
                ))}
              {!sites.some((s) => s.owner === org.id) && <p className="muted">Geen eigen locatie.</p>}
            </div>
          ))}
        </div>
      </Card>

      <Card title="Capaciteit buiten de overheid" subtitle="Alleen bruikbaar voor dataklassen die dat toestaan.">
        <div className="grid two">
          {external.map((s) => (
            <div className="org-card" key={s.id}>
              <Pill tone={s.kind === "commercieel" ? "warn" : "info"}>{KIND_LABEL[s.kind] ?? s.kind}</Pill>
              <SiteBlock site={s} index={sites.indexOf(s)} />
            </div>
          ))}
        </div>
      </Card>

      <Card title="Dataklassen" subtitle="Waar mag data van deze klasse naartoe?">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Klasse</th>
                <th>Omschrijving</th>
                <th>Toegestaan</th>
                <th>Eisen commercieel</th>
              </tr>
            </thead>
            <tbody>
              {catalog.policy.data_classes.map((d) => (
                <tr key={d.id}>
                  <td>
                    <strong>{d.label}</strong>
                  </td>
                  <td>{d.description}</td>
                  <td>
                    <div className="pills">
                      {d.allowed_relations.map((r) => (
                        <Pill key={r} tone={r === "eigen" ? "good" : r === "commercieel" ? "warn" : "info"}>
                          {r}
                        </Pill>
                      ))}
                    </div>
                  </td>
                  <td>{d.commercial_requires.join(", ") || "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
