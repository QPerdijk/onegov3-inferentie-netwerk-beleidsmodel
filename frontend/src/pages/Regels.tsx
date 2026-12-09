import { useEffect, useState } from "react";
import { api, type Variant } from "../api";
import { Card, Pill, nf, pct, seconds, useApp } from "../ui";

function toYaml(value: unknown, indent = 0): string {
  const pad = "  ".repeat(indent);
  if (Array.isArray(value)) {
    return value
      .map((item) => {
        if (item && typeof item === "object") {
          const body = toYaml(item, indent + 1).trimStart();
          return `${pad}- ${body}`;
        }
        return `${pad}- ${String(item)}`;
      })
      .join("\n");
  }
  if (value && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([k, v]) =>
        v && typeof v === "object" ? `${pad}${k}:\n${toYaml(v, indent + 1)}` : `${pad}${k}: ${Array.isArray(v) ? "[]" : String(v)}`,
      )
      .join("\n");
  }
  return `${pad}${String(value)}`;
}

export default function Regels() {
  const { catalog, variant } = useApp();
  const { policy } = catalog;
  const [variants, setVariants] = useState<Variant[]>([]);
  useEffect(() => {
    api.variants().then((r) => setVariants(r.variants));
  }, []);
  const coord = policy.coordination as {
    mode: string;
    prefer_local: boolean;
    min_gain: { seconds: number; ratio: number };
    receiving_protection: { max_utilisation: number };
    switching_toll: { fixed_s: number; runtime_fraction: number };
    defer_when_no_capacity: boolean;
  };

  return (
    <>
      <Card title="Varianten" subtitle="Elke variant is een klein YAML-bestand in config/variants/. Kies er een rechtsboven om hem overal toe te passen.">
        <div className="grid two">
          {variants.map((v) => (
            <div key={v.id} className="org-card" style={v.id === variant ? { borderColor: "#1f4e79", background: "#f3f8fd" } : {}}>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <strong>{v.name}</strong>
                {v.id === variant ? <Pill tone="info">actief</Pill> : <code>{v.id}</code>}
              </div>
              <p className="muted">{v.description}</p>
              {Object.keys(v.changes).length > 0 && <pre className="yaml">{toYaml(v.changes)}</pre>}
            </div>
          ))}
        </div>
        <p className="note">
          Nieuwe variant: kopieer een bestand in <code>config/variants/</code>, pas de waarden aan en klik op ↻ naast de variantkeuze. Uitleg in <code>config/variants/README.md</code>.
        </p>
      </Card>

      <div className="grid two">
        <Card title="Urgentie en prioriteit" subtitle="Lager prioriteitsnummer gaat eerst bij schaarste">
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Urgentie</th><th className="num">Prioriteit</th><th>Doel</th><th className="num">Norm</th><th className="num">Prijsfactor</th><th className="num">Reserve</th></tr>
              </thead>
              <tbody>
                {policy.tiers.map((t) => (
                  <tr key={t.id}>
                    <td><strong>{t.label}</strong><div className="muted">{t.description}</div></td>
                    <td className="num">{t.priority}</td>
                    <td>{t.objective === "time" ? "snelst" : "goedkoopst binnen norm"}</td>
                    <td className="num">{seconds(t.max_delay_s)}</td>
                    <td className="num">{nf(1).format(t.price_multiplier)}×</td>
                    <td className="num">{pct(t.receiving_reserve_share)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card title="Coördinatie" subtitle="Regels tegen overbelasting van de ontvanger (FAIR-Compute)">
          <dl className="kv" style={{ fontSize: 13, gap: "8px 16px" }}>
            <dt>Modus</dt><dd><Pill tone="info">{coord.mode === "naive" ? "naïef" : "gecoördineerd"}</Pill></dd>
            <dt>Eerst lokaal</dt><dd>{coord.prefer_local ? "ja" : "nee"}</dd>
            <dt>Minimale winst</dt><dd>{coord.min_gain.seconds} s én {pct(coord.min_gain.ratio)} sneller</dd>
            <dt>Bescherming ontvanger</dt><dd>neemt werk aan tot {pct(coord.receiving_protection.max_utilisation)} bezetting</dd>
            <dt>Wisseltol</dt><dd>{coord.switching_toll.fixed_s} s + {pct(coord.switching_toll.runtime_fraction)} van de rekentijd</dd>
            <dt>Uitstellen bij vol</dt><dd>{coord.defer_when_no_capacity ? "ja" : "nee"}</dd>
          </dl>
        </Card>
      </div>

      <Card title="Taak naar model" subtitle="De eerste passende regel wint">
        <div className="table-wrap">
          <table>
            <thead><tr><th>#</th><th>Taak</th><th>Voorwaarde</th><th>Modelklasse</th></tr></thead>
            <tbody>
              {policy.task_models.map((r, i) => (
                <tr key={i}>
                  <td>{i + 1}</td>
                  <td>{r.task}</td>
                  <td>{r.max_tokens_in_per_request ? `max ${nf(0).format(r.max_tokens_in_per_request)} tokens in` : "–"}</td>
                  <td><Pill>{r.model_class}</Pill></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="note">Bron: <code>data/policy.yaml</code> met de wijzigingen van de actieve variant.</p>
      </Card>
    </>
  );
}
