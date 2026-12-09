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

Regels voor samenvoegen: mappings worden diep samengevoegd, lijsten van items met een `id` worden per `id` samengevoegd (een nieuw `id` wordt toegevoegd), andere lijsten worden vervangen. Het resultaat wordt gecontroleerd tegen `data/schemas/`, net als de basisbestanden.

Alles is fictief en gesimuleerd.
