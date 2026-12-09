# Beleidsvarianten

Elke variant is een YAML-bestand met kleine wijzigingen op `data/network.yaml` en `data/policy.yaml`. Zo kunnen we een keuze uitproberen en vergelijken zonder de basisbestanden te veranderen. De interface (pagina Regels) en de API (`?variant=<id>`) laten je een variant kiezen.

```yaml
id: mijn-variant            # gelijk aan de bestandsnaam
name: Korte naam
description: Wat deze variant verandert en waarom.
policy:                     # optioneel: wijzigingen op policy.yaml
  coordination:
    receiving_protection:
      max_utilisation: 0.7
network:                    # optioneel: wijzigingen op network.yaml
  sites:
    - id: gem-shared        # lijsten met id's worden per id samengevoegd
      gpus: 4
```

Een variant mag ook een sectie `planning` hebben, voor batchwerk: een deadline per soort opdracht, een plafond, voorrang als de deadline nadert, en doorschuiven naar de volgende dag. Die sectie staat los van `policy.yaml` en wordt gecontroleerd bij het laden. Zie `batchplanning.yaml` voor een voorbeeld met uitleg, en [docs/BATCHPLANNING.md](../../docs/BATCHPLANNING.md).

```yaml
planning:
  deadlines:                # de eerste regel die past, geldt; anders de norm van de tier
    - {org: gemeenten, tier: batch, task: classificeren, max_delay_h: 72}
  max_delay_cap:            # nooit langer dan dit
    - {tier: batch, max_delay_h: 120}
  promotion:                # optioneel: voorrang als de deadline nadert
    {tier: batch, within_h: 1, to_tier: interactief}
  carry_over_tiers: [batch] # niet klaar na de nacht: door naar de volgende dag
```

Regels voor samenvoegen: mappings worden diep samengevoegd, lijsten van items met een `id` worden per `id` samengevoegd (een nieuw `id` wordt toegevoegd), andere lijsten worden vervangen. Het resultaat wordt gecontroleerd tegen `data/schemas/`, net als de basisbestanden.

Alles is fictief en gesimuleerd.
