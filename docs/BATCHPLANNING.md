# Batchplanning: hoe lang mag batchwerk wachten?

> **Gesimuleerd.** De organisaties, capaciteit en vraag zijn fictief. De wettelijke termijnen hieronder zijn publieke feiten; de deadlines die we daaruit afleiden zijn **aannames die wij gekozen hebben**.

De challenge vraagt: "Hoe geef je voorrang bij schaarste, en aan wie, in welke situaties (bijvoorbeeld een tijdskritisch handhavingsproces versus een batchverwerking die kan wachten)?" En: hoe plan je "een taak uit de backlog op het juiste moment" in? Dit document beschrijft hoe wij batchwerk inplannen, en wat dat over een heel jaar doet.

- Regels: [`config/variants/batchplanning.yaml`](../config/variants/batchplanning.yaml) en [`batchplanning-voorrang.yaml`](../config/variants/batchplanning-voorrang.yaml)
- Code: `planning` in `engine/inferentienet/model.py`, gebruikt in `router.py` en `simulate.py`
- In de interface: pagina **Jaar**, kies bovenaan een van de twee varianten

## Hoe het in de starter zit

- Batch heeft één norm: **8 uur** (`max_delay_s: 28800` in `data/policy.yaml`), voor alle batchwerk.
- De router kiest voor batch de **goedkoopste** plek die het werk binnen die 8 uur afrondt.
- De wachtrij gaat strikt op tier: batch komt pas aan de beurt als er geen kritiek of interactief werk meer ligt.
- Werk dat 8 uur na middernacht nog niet klaar is, telt als **niet klaar** en verdwijnt.

De 8 uur staat niet in de opdracht. De opdracht zegt alleen dat batch "kan wachten".

## Wat de varianten veranderen

| Regel | Wat | Waarom |
|---|---|---|
| **Deadline per opdracht** | De opdrachtgever geeft per batchopdracht een deadline mee. Zonder deadline geldt de norm van de tier (8 uur). | De eigenaar van de taak weet wanneer het af moet. Dat past bij de "decentrale verantwoordelijkheid van elke eigenaar van data en taak" uit de opdracht. |
| **Plafond** | Batchwerk wacht nooit langer dan 5 dagen, wat de opdrachtgever ook meegeeft. | Een afspraak in het convenant, zodat niemand werk eindeloos laat liggen. |
| **Doorschuiven** | Batchwerk dat na de nacht niet klaar is, blijft in de wachtrij van de volgende dag (vanaf 08:00) in plaats van te verdwijnen. | Een achterstand verdwijnt in werkelijkheid niet om middernacht. |
| **Voorrang** (alleen `batchplanning-voorrang`) | Batchwerk dat binnen een uur af moet, krijgt de voorrang van interactief werk. | Zo verhongert batch niet als het lang druk is. |

De vraagdata van de starter heeft geen kolom voor een deadline. Daarom staan de deadlines in de variant, per organisatie en taak, alsof de opdrachtgever ze meestuurt. De router accepteert ook een deadline per aanvraag (`Request.max_delay_s`); een gateway zou die bijvoorbeeld als header kunnen meesturen.

### De deadlines

| Opdracht | Organisatie | Deadline | Feit | Aanname |
|---|---|---|---|---|
| Classificeren bezwaarschriften | uitvoering | 2 dagen | Beslistermijn op bezwaar: 6 weken, of 12 met een adviescommissie (Awb, art. 7:10) | Sorteren hoeft niet in één nacht |
| Samenvatten dossiers | uitvoering | 24 uur | Geen termijn voor de samenvatting zelf | Behandelaar gebruikt hem de volgende werkdag |
| Samenvatten openbaar archief | ministerie | 5 dagen | Geen termijn | Geen haast; het plafond geldt |
| Classificeren beleidsdocumenten | ministerie | 24 uur | Geen termijn | Volgende werkdag nodig |
| Vertalen publieksinformatie | gemeenten | 24 uur | Geen termijn | Publicatie de volgende dag |
| Classificeren Woo-documenten | gemeenten | 3 dagen | Beslistermijn Woo-verzoek: 4 weken, plus 2 weken verdaging (Woo, art. 4.4) | Classificeren is een tussenstap |
| Analyse ruimtelijke plannen | provincie | 3 dagen | Zienswijzetermijn meestal 6 weken (Awb, afd. 3.4) | Ruim binnen die termijn |

## Uitkomsten over 2027 (jaarmodel, gecoördineerd, gesimuleerd)

| Over het hele jaar | Basis | batchplanning | batchplanning-voorrang |
|---|---|---|---|
| Interactief werk binnen de norm | 91,4% | 91,4% | 91,4% |
| Interactief werk dat niet klaar kwam (stukjes) | 853 | 848 | **1.723** |
| Batchwerk binnen zijn deadline | 98,7% | 99,7% | 99,8% |
| Batchwerk afgeschreven (stukjes) | 2.663 | **0** | **0** |
| Batchwerk doorgeschoven naar de volgende dag (stukjes) | 0 | 4.847 | 3.727 |
| Gemiddelde wachttijd batch | 20 min | 31 min | 30 min |
| Gemiddelde wachttijd interactief | 12 min | 12 min | 12 min |
| Betaald buiten de overheid | € 13.831 | € 13.837 | € 13.835 |

"Binnen de deadline" meet bij Basis tegen 8 uur, en bij de varianten tegen de deadline van die opdracht. Een stukje werk is hoogstens 5 minuten rekentijd; hetzelfde stukje kan meer dagen achter elkaar doorschuiven.

Wat dit laat zien:

- **Doorschuiven met een eigen deadline lost het batchprobleem op, zonder dat interactief werk het merkt.** In de laatste week van april werd in het basisbeleid 2.663 stukjes batchwerk van de uitvoeringsorganisatie afgeschreven. Met de variant komt alles af, binnen een paar dagen.
- **Voorrang bij een naderende deadline kost in een piek de medewerkers.** Met voorrang verdubbelt het interactieve werk dat niet klaar komt (853 naar 1.723), terwijl batch er nauwelijks op vooruitgaat (99,7% naar 99,8%). In de aprilpiek is de locatie van de uitvoeringsorganisatie vol. Batchwerk dat voorgaat, verdringt dan direct een medewerker die op een antwoord wacht.
- **Externe kosten veranderen niet.** Het batchwerk dat vastliep, is `bijzonder` en mag de eigen organisatie toch niet uit. De rest van het batchwerk haalde de 8 uur al.

**Onze aanbeveling: deadline per opdracht, plafond en doorschuiven wel; voorrang voor batch niet, of alleen buiten piekperioden.** Wie voorgaat als een wettelijke batchtermijn botst met een medewerker aan de balie, is een bestuurlijke keuze. Die hoort in de governance, niet stilzwijgend in een regel.

## Hoe het in de code werkt

- **Zonder planning-sectie verandert er niets.** Alle scenario's van de starter geven in beide standen exact dezelfde samenvatting en dezelfde beslissingen (een steekproef van de beslissingen vergeleken, voor en na de wijziging).
- **Deadline.** `Planning.deadline_s()` kiest de eerste passende regel, anders de norm van de tier, en past het plafond toe. De router gebruikt die deadline in plaats van de norm van de tier, alleen voor die aanvraag. Bij uitstel rekent de simulator de resterende tijd tot de deadline.
- **Voorrang.** De wachtrij sorteert op "effectieve prioriteit": batch binnen `within_h` van zijn deadline krijgt de prioriteit van `to_tier`.
- **Doorschuiven.** `simulate.run()` geeft werk dat na de nacht nog in de wachtrij staat terug als `carry_out`. De volgende dag krijgt het mee als `carry_in` en zet het om 08:00 terug in de wachtrij van dezelfde locatie. Al geboekte verrekening wordt niet opnieuw geboekt.
- **Tellen.** Vraag en routering tellen op de dag van aankomst. Wachttijd en "binnen de deadline" tellen op de dag dat het werk klaar is.
- **Jaarmodel.** Eerst rekenen alle dagen parallel. Daarna wordt elke dag die werk van de vorige dag erft, in volgorde opnieuw gerekend. Dat zijn er maar een paar, dus het hele jaar kost nog steeds ongeveer 18 seconden.

## Beperkingen

- De deadlines zijn per soort opdracht, niet per echte opdracht.
- De voorrang is één regel voor het hele jaar; voorrang alleen buiten piekperioden is niet uitgewerkt.
- Een langere deadline geeft nog geen lager tarief. Dat zou wachten belonen en past in de verrekening (M4).
- Interactief en kritiek werk schuiven niet door: na 8 uur doorlopen telt het als niet klaar.
- De eerste 8 uur van een dag worden zowel door de vorige dag (om de wachtrij leeg te werken) als door de dag zelf gebruikt. Dat zat al in de dagsimulator van de starter.
