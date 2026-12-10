# Aanpak, routering, aannames en beperkingen

> **Alles is gesimuleerd.** De organisaties, GPU's, modellen, tarieven en vraag zijn fictief. Er is geen
> koppeling met echte organisaties en er draait geen echt taalmodel: de gateways geven gesimuleerde
> antwoorden. Routering, prioriteit en verrekening zijn regels in configuratie en code, geen beslissingen
> van een AI. **Aanzet, nog in bewerking.**

Dit document dekt eisen M1 (gefedereerde routering), M2 (criteria en benodigde gegevens), M5 (leesbare
uitleg), S1 (controleerbaar), S3 (eenvoudig en robuust) en bonus C1 (EIF) en C3 (opschaling). Het
juridische instrument, de toewijzing, de verrekening en de governance staan in [BESTUUR.md](BESTUUR.md).

## Aanpak in het kort

We **combineren aanpak A en B**:

- **A, gefedereerde gateways (de basis).** Elke organisatie draait haar eigen gateway. Die routeert eerst
  naar de eigen GPU's, dan naar een andere overheid en pas daarna naar een externe partij. Een ontvangende
  gateway toetst zelf opnieuw of ze het verzoek mag en wil aannemen. Er is **geen centrale broker**: elke
  gateway publiceert alleen haar eigen bezetting.
- **B, prioriteit en verrekening (de bestuurlijke laag).** Urgentie bepaalt de voorrang, niet geld.
  Gebruik wordt tegen kostprijs verrekend, per maand als netto saldo. Een marktmechanisme per kwartier
  (geïnspireerd op GOPACS) is als optie uitgewerkt voor momenten van echte schaarste.
- **Beleidsmodel (ABM).** Met een agent-based model rekenen we door welke spelregels (headroom,
  batchvenster, groottebeleid) de piek het meest verlagen zonder dat chat trager wordt.

| Onderdeel | Waar | Status |
|---|---|---|
| Regels voor routering en prioriteit | `data/policy.yaml`, `data/network.yaml` | Configuratie, leesbaar |
| Router met uitleg per beslissing | `engine/inferentienet/router.py` | Werkt, gesimuleerd |
| Vier gateways (intern en extern) | `engine/inferentienet/gateway.py`, `gateways/litellm/` | Werkt lokaal, **gesimuleerd** (geen echt model) |
| Verrekening en marktmechanisme | `engine/inferentienet/settlement.py`, `market.py` | Werkt, fictieve tarieven |
| Interface | `frontend/`, `backend/` | Werkt lokaal, gesimuleerde data |
| Beleidsmodel (Mesa-ABM) en dashboard | `beleidsmodel/`, `abm/` | Werkt, fictieve vraag |
| Bestuur en juridisch instrument | [BESTUUR.md](BESTUUR.md) | Ontwerp, **niet juridisch getoetst** |

### Wat is gesimuleerd en wat niet

| Echt | Gesimuleerd |
|---|---|
| De regels en de code die ze toepast | Organisaties, locaties, GPU's en hun snelheid |
| HTTP-verkeer tussen de lokale gateways | Antwoorden van taalmodellen (er draait geen model) |
| De uitleg per routeringsbeslissing | Vraag per kwartier, pieken, uitval |
| | Tarieven, energieverbruik, externe partijen (onderzoek-ai, eu-cloud) |

## Routeringscriteria (M2)

Een verzoek doorloopt vaste stappen. Elke stap is een regel in configuratie:

1. **Modelkeuze per taak.** De taak en de omvang bepalen de modelklasse (`task_models` in `policy.yaml`):
   zoeken → embedding, classificeren → klein, samenvatten tot 8.000 tokens → klein, daarboven → middel,
   chat en vertalen → middel, analyse → groot.
2. **Harde uitsluitingen.** Een locatie valt af als de dataklasse er niet heen mag, als ze het model niet
   heeft, of als ze de dataklasse of urgentie niet accepteert.

   | Dataklasse | Mag naar |
   |---|---|
   | `bijzonder` (bijv. fiscaal geheim) | Alleen de eigen organisatie |
   | `vertrouwelijk` (persoonsgegevens) | Eigen organisatie en andere overheden |
   | `intern` | Ook onderzoek en commercieel; commercieel alleen met EU-jurisdictie, zero data retention en geen training |
   | `openbaar` | Ook onderzoek en commercieel; commercieel alleen met EU-jurisdictie en zero data retention |

3. **Urgentie.** Kritiek (binnen 5 s) gaat voor chat (60 s in de motor, 10 s als norm in het
   beleidsmodel) en chat voor batch (binnen 8 uur of de deadline).
4. **Voorkeur voor eigen.** Eerst de eigen locatie. Voor kritiek werk en chat gaat een verzoek alleen
   naar een andere locatie als die genoeg sneller is: minstens 30 s of 20% van de eigen wachttijd, na een
   wisseltol. Batchwerk gaat naar een andere locatie als die minstens 20% goedkoper is of als de eigen
   locatie de deadline niet haalt.
5. **Bescherming van de ontvanger.** Een aanbieder neemt werk van anderen aan tot 85% bezetting en tot
   haar maximale aandeel voor anderen; haar headroom blijft vrij voor eigen chat en kritiek werk.
6. **Dan extern.** Pas als geen overheid ruimte heeft: onderzoek-ai (alleen batch, 's nachts), dan een
   commerciële EU-aanbieder.
7. **Anders wachten.** Is er nergens plek, dan wacht het verzoek op het volgende kwartier.

### Welke gegevens zijn nodig

| Van de **afnemer** (per verzoek) | Van de **aanbieder** (per locatie) |
|---|---|
| Aanvragende organisatie | Eigenaar en soort (overheid, onderzoek, commercieel) |
| **Dataklasse** (verplicht; zonder wordt het verzoek geweigerd) | Welke dataklassen en urgenties ze van anderen accepteert |
| Urgentie (kritiek, chat, batch) | Beschikbare modellen en modelklassen |
| Taak (zoeken, chat, samenvatten, …) | Capaciteit: aantal GPU's en snelheid |
| Omvang: tokens in en uit | **Actuele bezetting per urgentie** (gepubliceerd elk kwartier) |
| Deadline (voor batch) | Maximaal aandeel voor anderen en headroom |
| | Eigenschappen: EU-jurisdictie, zero data retention, geen training |
| | Beschikbaarheidsvenster (bijv. onderzoek-ai alleen 's nachts) |
| | Tarief per GPU-uur (kostprijs) |

De afnemer stuurt **geen inhoud mee naar de routering**: alleen deze metadata. De prompt gaat pas naar de
gekozen locatie, en nooit naar een locatie die de dataklasse niet toestaat.

## Controleerbaar: waarom ging verzoek X naar locatie Y? (S1)

- Elke beslissing geeft de **uitkomst, de gekozen locatie en alle kandidaten met de reden** waarom ze
  afvielen of niet wonnen. De gateways sturen dit mee in response-headers (`X-Route-Outcome`,
  `X-Route-Site`) en de interface toont het stap voor stap (pagina Routeer).
- Regels zijn **configuratie**: wie `policy.yaml` of een beleidsvariant in `config/variants/` wijzigt, ziet
  de uitkomst veranderen. Wijzigingen gaan via versiebeheer en zijn dus terug te vinden.
- Het beleidsmodel laat per variant zien wat een regel kost of oplevert, voor het hele netwerk en per
  organisatie.

## Eenvoudig en robuust (S3)

### Een nieuw lid sluit aan met één configuratie

Een nieuw lid voegt een organisatie en een locatie toe aan `data/network.yaml` en start een gateway.
Voorbeeld (fictief):

```yaml
organisations:
  - id: waterschap
    name: Waterschap (fictief)
    role: waterschap
    gateway_port: 8105

sites:
  - id: ws-rc1
    name: Rekencentrum waterschap (fictief)
    kind: overheid
    owner: waterschap
    gpus: 2
    speed_factor: 1.0
    models: [nl-klein-8b, embed-nl]
    tariff_eur_per_gpu_hour: 2.50
    kwh_per_gpu_hour: 0.9
    accepts_from_others:
      data_classes: [openbaar, intern]
      tiers: [interactief, batch]
    max_external_share: 0.30
    properties: [eu_jurisdiction, no_training, zdr]
    availability: []
```

Bestuurlijk: toetreding tot het convenant en ondertekening van de raamverwerkersovereenkomst, na besluit
van de netwerkraad (zie [BESTUUR.md](BESTUUR.md)). *Nog te testen: een vijfde lid in de demo.*

### Als een lid uitvalt, werkt de rest door

- Een gateway die niet antwoordt, wordt overgeslagen: de andere gateways lezen haar status niet en
  routeren om haar heen. Er is geen centraal punt dat kan uitvallen.
- In het beleidsmodel (scenario S1) liggen de GPU's van het ministerie dinsdag t/m donderdag stil. Het
  netwerk vangt dat op: met headroom 10% en "klein eerst" haalt 99% van de chat de 10 seconden, zonder
  gemiste deadlines en met vrijwel geen externe inkoop (0,02% van de tokens; gesimuleerd).

## Aannames en beperkingen

**Aannames**

- De dataklasse wordt door de afnemer correct gezet; het netwerk controleert dat niet inhoudelijk.
- Leden publiceren hun bezetting eerlijk en tijdig (elk kwartier).
- Rekenkracht is uitwisselbaar tussen locaties met hetzelfde model.
- Tarieven zijn kostprijs; de getallen zijn fictief.

**Beperkingen**

- Alles is fictief: geen echte vraag, capaciteit of prijzen.
- Er draait geen echt model; geheugen (VRAM), het laden van modellen en netwerkvertraging zijn vereenvoudigd.
- De motor (dagsimulatie) en het beleidsmodel (week, Mesa) gebruiken deels andere fictieve tarieven en
  capaciteiten; ze laten dezelfde mechanismen zien, niet dezelfde getallen.
- Het juridische kader is een ontwerp en **bestaat nog niet**.
- Zie ook de beperkingen in [`beleidsmodel/OVERZICHT_RESULTATEN.md`](../beleidsmodel/OVERZICHT_RESULTATEN.md).

## Aansluiting op het European Interoperability Framework (C1)

| EIF-laag | Hoe het ontwerp aansluit |
|---|---|
| **Juridisch** | Convenant onder GDI, raamverwerkersovereenkomst (AVG), SLA's; `bijzonder` verlaat de organisatie nooit (art. 67 AWR). Zie [BESTUUR.md](BESTUUR.md). |
| **Organisatorisch** | Netwerkraad en regiegroep, vaste rollen voor data- en taakeigenaar en aanbieder, escalatiepad, verrekening tegen kostprijs. |
| **Semantisch** | Gedeelde begrippen in configuratie: dataklassen, urgenties, taken, modelklassen, eenheden (referentie-GPU-seconden, tokens). Nog te doen: dataklassen koppelen aan BIO2/BBN-niveaus. |
| **Technisch** | OpenAI-compatibele API, per organisatie een gateway, een status-endpoint per lid, verplichte metadata in headers (`X-Data-Class`, `X-Tier`, `X-Task`), LiteLLM-configuraties. |

## Opschaling naar meer dan vier organisaties (C3)

- **Technisch** schaalt de federatie lineair: elk nieuw lid is één configuratieblok en één gateway. Bij veel
  leden leest een gateway niet alle statussen, maar die van een **regionale of sectorale hub**
  (bijvoorbeeld een hub voor gemeenten via VNG, een voor waterschappen).
- **Bestuurlijk** groeit het convenant mee via toetreding. Bij gezamenlijke inkoop of een gedeeld
  rekencentrum wordt een **gemeenschappelijke regeling of een eigen kaderregeling** logischer.
- **Capaciteit**: grotere gedeelde faciliteiten (zoals de AI-fabriek in Groningen, vanaf 2027/2028) passen
  als extra aanbieder voor batchwerk, zoals onderzoek-ai nu.
- **Doorrekenen**: het beleidsmodel kan een vijfde organisatie of extra capaciteit toevoegen om vooraf te
  zien wat aansluiting oplevert. *Nog niet gedaan.*
