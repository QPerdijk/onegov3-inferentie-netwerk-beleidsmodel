# Jaarmodel: inferentievraag over een jaar

> **Gesimuleerd.** De organisaties, capaciteit en vraag zijn fictief. De kalenderdata zijn publieke feiten, maar de hoogte en duur van elke piek zijn **aannames die wij verzonnen hebben**. Er is niets gemeten.

De starter-repo simuleert één dag. Dit jaarmodel laat zien hoe de vraag over een heel jaar verloopt, met pieken rond wettelijke termijnen, en wat dat betekent voor wachttijden, verhuizing van werk en geld.

- Aannames: [`config/jaar.yaml`](../config/jaar.yaml)
- Code: [`backend/app/year.py`](../backend/app/year.py)
- In de interface: pagina **Jaar**

## Hoe het werkt

1. **Elke dag is de gewone werkdag van de starter-repo** (`data/demand/werkdag.csv`), met hetzelfde verloop binnen de dag.
2. **Per dag rekenen we een factor uit per organisatie en urgentie** (kritiek, interactief, batch). Die factor is het product van vier dingen:

   | Bron | Wat | Voorbeeld |
   |---|---|---|
   | Groei | De vraag naar AI groeit elke maand | 1,5% per maand, samengesteld (ongeveer 20% over het jaar) |
   | Dagsoort | Maandag, vrijdag, weekend, feestdag | Weekend: interactief ×0,08 |
   | Seizoen | Vakanties, voor iedereen | Zomer: interactief ×0,7 |
   | Pieken | Wettelijke termijnen, per organisatie | Laatste dag aangifte inkomstenbelasting: interactief ×3,0 |

3. **De factoren gaan als gewone `demand_multiplier`-overlays de simulator in.** Dat is hetzelfde mechanisme dat de starter-repo gebruikt voor zijn scenario's, zoals "piek bij de uitvoeringsorganisatie" (×2,5).
4. **De simulator rekent elke dag apart**, met de router, prioriteit en verrekening van de starter-repo. Alle 365 dagen draaien parallel, in ongeveer 15 seconden. Het resultaat wordt bewaard in `results/jaar/` (niet in Git) en daarna direct geladen.
5. **Per dag, per maand en over het jaar** volgen de bekende cijfers: vraag, wachttijd, werk binnen norm, verhuisd werk, verrekening binnen de federatie, uitgaven buiten de overheid, en werk dat niet klaar kwam.

Voorbeeld van een factor: zaterdag 1 mei 2027 (laatste dag van de aangifte) voor interactief werk van de uitvoeringsorganisatie:
groei (×1,06, vier maanden) × weekend (×0,08) × piek aan het eind (×3,0) ≈ ×0,25 van een gewone werkdag.

## De aannames, en waarom

Waarom de uitvoeringsorganisatie de meeste pieken heeft: zij is fictief, maar haar pieken volgen het patroon van een belastingdienst. De challenge-eigenaren noemen de Belastingdienst als voorbeeld, en fiscale gegevens zijn in dit model `bijzonder`: ze mogen de eigen organisatie niet verlaten. Precies daar wordt delen moeilijk.

| Periode | Organisatie | Feit (publiek) | Aanname (verzonnen) |
|---|---|---|---|
| Aangifte inkomstenbelasting, eerste week (1-7 mrt) | uitvoering | Aangifte kan vanaf 1 maart | Interactief ×2, batch ×1,5: veel mensen willen snel geld terug |
| Aangifte inkomstenbelasting, midden (8 mrt-17 apr) | uitvoering | Periode loopt tot 1 mei | Interactief en batch ×1,5 |
| Aangifte inkomstenbelasting, laatste twee weken (18 apr-1 mei) | uitvoering | Termijn tot 1 mei | Interactief loopt op van ×1,8 naar ×3,0 (uitstellers), batch ×1,8 |
| Aanslagen opleggen (2 mei-30 jun) | uitvoering | Wie vóór 1 april aangifte doet, krijgt normaal vóór 1 juli de (voorlopige) aanslag | Batch ×1,4 |
| Voorlopige aanslagen nieuw jaar (4-29 jan) | uitvoering | Begin van het jaar gaan voorlopige aanslagen en beschikkingen de deur uit | Batch ×1,8, interactief ×1,2 |
| Btw-aangifte, per kwartaal (laatste tien dagen voor 31 jan, 30 apr, 31 jul, 31 okt) | uitvoering | Btw-aangifte binnen een maand na het kwartaal | Interactief ×1,4, batch ×1,3 |
| Aanslagen gemeentelijke belastingen en WOZ (22 feb-4 apr) | gemeenten | Eind februari komen de WOZ-beschikking en de aanslag; bezwaar kan zes weken | Interactief ×1,4 |
| Voorbereiding Prinsjesdag (23 aug-21 sep) | ministerie | Prinsjesdag is de derde dinsdag van september | Batch ×1,6, interactief ×1,2 |
| Kerstvakantie (1-3 jan, 24-31 dec) | iedereen | | Interactief ×0,5 |
| Zomervakantie (17 jul-29 aug) | iedereen | Verschilt per regio; dit is een gemiddelde | Interactief ×0,7 |

Dagsoorten (aanname): maandag interactief ×1,05, vrijdag ×0,85, weekend en feestdag interactief ×0,08, kritiek ×0,5, batch ×0,6. Feestdagen in 2027: nieuwjaarsdag, tweede paasdag, koningsdag, hemelvaartsdag, tweede pinksterdag, eerste en tweede kerstdag. Pasen wordt uitgerekend. Goede Vrijdag en Bevrijdingsdag tellen als werkdag, omdat ze niet bij elke organisatie vrij zijn.

De provincie heeft geen eigen piek. Zij volgt alleen groei, dagsoort en vakanties.

## Uitkomsten met de basisregels (2027, gesimuleerd)

| | Gecoördineerd | Naïef |
|---|---|---|
| Vraag over het jaar | 90.975 uur | 90.975 uur |
| Gemiddelde wachttijd | 874 s | 533 s |
| Werk binnen norm | 93,4% | 96,0% |
| Werk elders uitgevoerd | 19,2% | 25,8% |
| Verrekend binnen de federatie | € 13.269 | € 19.623 |
| Betaald buiten de overheid | € 13.831 | € 10.294 |
| Dagen met werk dat niet klaar kwam | 4 | 0 |

Wat opvalt:

- **April is de zware maand.** De laatste twee weken van de aangifte vallen samen met de btw over het eerste kwartaal. De slechtste dagen (26-30 april) halen gecoördineerd maar 38-39% van het werk binnen de norm, en het werk komt niet af binnen de 8 uur na middernacht.
- **Het knelpunt is de data, niet de rekenkracht.** De totale vraag blijft op de meeste dagen ruim onder de capaciteit van de vier overheidslocaties samen. Maar de helft van de vraag van de uitvoeringsorganisatie is `bijzonder` en mag niet weg, dus haar eigen locatie loopt vol terwijl anderen ruimte hebben.
- **Over een heel jaar is naïef hier beter dan gecoördineerd,** anders dan op de drukke dag uit de starter-repo. Gecoördineerd beschermt de partners, maar de uitvoeringsorganisatie draagt de pieken dan zelf: haar interactieve werk wacht gemiddeld 1.174 s (naïef 334 s). En gecoördineerd betaalt meer buiten de overheid. Onze verklaring, niet nagerekend: als partners vol zitten volgens hun beschermingsgrens, wijkt werk dat dat mag uit naar de commerciële partij. Dit is een uitkomst om met het team te bespreken, geen conclusie: de cijfers hangen volledig af van de aannames hierboven.

## Wat het model níet doet

- **Elke dag begint met lege wachtrijen.** Werk dat na 8 uur doorlopen na middernacht niet klaar is, telt als "niet klaar" en schuift niet door naar de volgende dag. In werkelijkheid zou een achterstand in april doorlopen in mei. Het model is daardoor op piekdagen te optimistisch over de dagen erna. De varianten `batchplanning` en `batchplanning-voorrang` laten batchwerk wél doorschuiven; zie [BATCHPLANNING.md](BATCHPLANNING.md).
- **Het verloop binnen een dag is altijd dat van de gewone werkdag.** Een deadlinedag heeft in werkelijkheid waarschijnlijk een late avondpiek.
- **Vraag en gedrag passen zich niet aan.** Niemand stelt werk uit als het druk is, en niemand koopt extra GPU's voor het aangifteseizoen.
- **De capaciteit is het hele jaar gelijk.** Geen storingen, geen netcongestie, geen nieuwe hardware.
- **Geen toeval.** Elke run geeft precies dezelfde uitkomst.

## Zelf aanpassen

1. Pas `config/jaar.yaml` aan: een factor, een periode, of een nieuwe piek (`id`, `name`, `org`, `from`, `to`, `tiers`, `feit`, `aanname`).
2. Klik in de interface op ↻ naast de variantkeuze, of draai vanuit `backend/`:

   ```bash
   .venv/bin/python -m app.year                        # gecoördineerd, basisbeleid
   .venv/bin/python -m app.year --mode naive
   .venv/bin/python -m app.year --variant sterke-bescherming
   ```

   Dit schrijft ook een CSV met één regel per dag naar `results/jaar/`.

Het jaarmodel werkt met elke beleidsvariant in `config/variants/`. Zo kun je zien welk beleid het aangifteseizoen het beste opvangt.

## Wijziging aan de starter-code

Om elke dag met eigen factoren te kunnen draaien, accepteert `run()` in `engine/inferentienet/simulate.py` nu optioneel een scenario als gegeven, in plaats van alleen een scenario-id uit `data/scenarios.yaml`. Zonder dat argument werkt de functie precies als in de starter-repo. Zie [wijzigingen-starter.md](wijzigingen-starter.md).
