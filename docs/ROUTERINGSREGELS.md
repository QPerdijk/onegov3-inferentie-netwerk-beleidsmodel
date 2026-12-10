# Routeringsregels: hoe een verzoek zijn plek krijgt

> **Gesimuleerd.** Organisaties, capaciteit, modellen en tarieven zijn fictief. De regels zijn wel echt:
> ze staan in code en configuratie, en geen AI-model neemt een beslissing.

Dit overzicht volgt het **beleidsmodel** (`beleidsmodel/model.py`, aanbieders uit `abm/aanbieders.csv`).
De **router van de motor** (`engine/inferentienet/router.py`, regels in `data/policy.yaml`) werkt volgens
dezelfde principes; de verschillen staan onderaan.

## In één oogopslag

```mermaid
flowchart TD
    A[Verzoek komt binnen<br/>org, dataklasse, urgentie, modelklasse, tokens, deadline] --> B{Mag het weg?<br/>dataklasse}
    B -- bijzonder --> E1[Alleen eigen organisatie]
    B -- vertrouwelijk / intern --> E2[Eigen organisatie of andere overheid]
    B -- openbaar --> E3[Overal, ook extern]
    E1 --> C[Wachtrij: kritiek > chat > batch<br/>dan prioriteit, grootte, aankomst]
    E2 --> C
    E3 --> C
    C --> D{Batch?}
    D -- ja --> F[Batchvenster en deadline<br/>bepalen hoeveel nu mag]
    D -- nee --> G
    F --> G[1. Eigen GPU's]
    G -- vol --> H[2. Andere overheid met laagste bezetting]
    H -- vol --> I[3. onderzoek-ai<br/>alleen batch, niet 08-20 u]
    I -- vol --> J[4. eu-cloud]
    J -- vol --> K[Wacht op volgend kwartier]
```

Extern (stap 3 en 4) alleen voor **openbare** data, en batch alleen als de deadline in gevaar is.

## 1. Welke gegevens een verzoek meebrengt

| Veld | Waarden | Waarvoor |
|---|---|---|
| Organisatie | ministerie, uitvoering, provincie, gemeenten | Wat is "eigen" |
| Dataklasse | openbaar, intern, vertrouwelijk, bijzonder | Waar het heen mag (regel 2) |
| Urgentie | kritiek, interactief (chat), batch | Voorrang en limieten (regel 3, 5) |
| Prioriteit | 1–3 | Volgorde binnen een urgentie |
| Modelklasse | embedding, klein, middel, groot | Welke aanbieder het kan uitvoeren |
| Tokens en aantal prompts | per verzoek | Rekenwerk en grootteklasse |
| Deadline | alleen batch | Batchvenster en escalatie (regel 6) |

## 2. Waar data heen mag (harde grens)

Wat onder elke dataklasse valt en welke juridische term erbij hoort: [DATACLASSIFICATIE.md](DATACLASSIFICATIE.md).

| Dataklasse | Eigen organisatie | Andere overheid | onderzoek-ai | eu-cloud |
|---|---|---|---|---|
| `bijzonder` | ✅ | ❌ | ❌ | ❌ |
| `vertrouwelijk` | ✅ | ✅ | ❌ | ❌ |
| `intern` | ✅ | ✅ | ❌ (besluit) | ❌ (besluit) |
| `openbaar` | ✅ | ✅ | ✅ | ✅ |

- **Besluit:** alleen `openbaar` gaat extern, hoewel de aanbieders ook `intern` zouden accepteren
  (`EXTERN_MAG` in het model).
- Bij een andere overheid moet die het **model hebben** en de **dataklasse en urgentie accepteren**.
  Voorbeeld: gemeenten nemen van anderen alleen `openbaar` en `intern` aan, en geen kritiek werk.

## 3. Volgorde in de wachtrij

Elk kwartier wordt alle openstaande vraag gesorteerd op:

1. **Urgentie:** kritiek → chat → batch.
2. **Prioriteit** (1 eerst).
3. **Grootte** (alleen met groottebeleid "klein eerst"): prompts ≤ 2.000 tokens, dan ≤ 8.000, dan groter.
   Batches onder 2 GPU-uur gelden als klein.
   *Veroudering:* wat al een kwartier wacht, verliest zijn grootteachterstand, zodat grote prompts niet
   eindeloos blijven liggen.
4. **Aankomsttijd** (wie eerst komt).

## 4. Volgorde van aanbieders

Per verzoek worden aanbieders in deze volgorde geprobeerd. Past het niet helemaal, dan gaat het deel dat
niet past naar de volgende (werk mag binnen een kwartier over aanbieders worden verdeeld).

| Stap | Aanbieder | Voorwaarde |
|---|---|---|
| 1 | **Eigen organisatie** | Heeft het model en is niet uitgevallen |
| 2 | **Andere overheid**, laagste bezetting eerst | Heeft het model, accepteert dataklasse en urgentie, niet `bijzonder` |
| 3 | **onderzoek-ai** | Alleen batch, gesloten 08:00–20:00, alleen `openbaar` |
| 4 | **eu-cloud** (€4,50 per GPU-uur) | Alleen `openbaar` |
| — | **Wachten** | Nergens ruimte: het verzoek schuift door naar het volgende kwartier |

Batch gaat alleen naar stap 3 of 4 als de opdracht **geëscaleerd** is (deadline in gevaar).

## 5. Hoeveel ruimte een aanbieder geeft (headroom)

| Soort werk | Mag tot |
|---|---|
| Kritiek werk (van iedereen) | 100% van de capaciteit |
| Eigen chat | 100% |
| Chat van een andere organisatie | (1 − headroom) |
| Batch (eigen of van anderen) | (1 − headroom) |
| Batch binnen het batchvenster | min(1 − headroom, 90%) |
| Externe aanbieder | 100% van haar (eindige) capaciteit |

Headroom is een hefboom: 0, 10, 20 of 30%. De vrijgehouden ruimte is dus voor **eigen chat en kritiek
werk**. Gevolg: gemeenten, die geen eigen middel-model hebben, kunnen hun headroom niet zelf benutten.

## 6. Batches: venster, spreiding en escalatie

- **Batchvenster** (hefboom, aan/uit): batches draaien alleen doordeweeks **17:00–07:00** en in het
  **weekend**.
- **Spreiding:** een opdracht verdeelt het resterende werk gelijk over de vensterkwartieren tot de deadline.
- **Escalatie:** haalt een opdracht het in de vensters niet meer (nodig per kwartier > 50% van de eigen
  capaciteit, of geen venster meer over), dan mag ze **ook overdag** draaien en ook **extern**.
- **Kleine batch direct** (derde groottebeleid): opdrachten onder 2 GPU-uur draaien meteen, ook buiten
  het venster, maar binnen de headroom.
- Zonder batchvenster draait een batch zodra er ruimte is.

## 7. Kritiek werk gaat altijd voor

- Kritiek werk komt als eerste in de rij en mag 100% van elke overheid gebruiken.
- Valt een batch stil omdat kritiek werk zijn plek nam, dan wordt dat gelogd (pre-emption).
- In de wachttijdberekening ziet kritiek werk batchwerk niet als bezetting; chat wel (chat breekt een
  lopende batch niet af).

## 8. Uitval

Een uitgevallen organisatie heeft capaciteit 0. Haar eigen werk volgt gewoon dezelfde regels en gaat naar
andere overheden of, als het mag, naar extern. De rest van het netwerk werkt door.

## 9. Kosten die uit de routering volgen

| Uitvoerder | Tarief (fictief) |
|---|---|
| Overheid | €1,15 per GPU-uur (kostprijs: €0,15 vast + €1,00 exploitatie) |
| onderzoek-ai | €1,15 per GPU-uur |
| eu-cloud | €4,50 per GPU-uur |

De organisatie die het werk vraagt, betaalt de uitvoerder. Het ontwerp voor verrekening staat in
[BESTUUR.md](BESTUUR.md).

## Verschillen met de router van de motor

| Onderwerp | Beleidsmodel | Motor (`router.py`, `policy.yaml`) |
|---|---|---|
| Keuze bij een andere overheid | Laagste bezetting | Snelste (kritiek, chat) of goedkoopste (batch) toegestane locatie |
| Van eigen naar elders | Zodra eigen vol is | Alleen bij genoeg winst: ≥ 30 s of 20% van de wachttijd (na een wisseltol); batch bij ≥ 20% goedkoper of als eigen de deadline niet haalt |
| Bescherming ontvanger | Headroom (hefboom 0–30%) | Werk van anderen tot 85% bezetting en een maximaal aandeel per locatie |
| `intern` naar extern | Niet (besluit) | Ja, commercieel alleen met EU-jurisdictie, zero data retention en geen training |
| Modelkeuze | Modelklasse staat in de vraagdata | Volgt uit taak en omvang (`task_models`: bv. samenvatten tot 8.000 tokens → klein) |
| Tijdstap | Kwartier, een week | Per verzoek, een dag |
| Tarieven (fictief) | €1,15 overheid, €4,50 eu-cloud | €2,10–2,80 overheid, €1,50 onderzoek, €4,50 eu-cloud, met factor per urgentie |
