# Wijzigingen aan de starter-code

De rekenmotor in `engine/` is overgenomen uit de starter-repo (`docs/challenge/tooling`, die we ongewijzigd laten als naslag). De challenge vraagt om bij elke wijziging te zeggen wat we veranderden en waarom. Dat staat hieronder.

## 1. De solidariteitsreserve raakte in de gateways nooit op

**Regel uit `policy.yaml`.** Voor `kritiek` werk stelt elke locatie 10% van haar capaciteit beschikbaar aan andere leden, ook als ze druk is (`receiving_reserve_share: 0.10`).

**Wat er misging.** De gateway hield niet bij hoeveel kritiek werk van anderen er al lag. Daardoor telde voor elk nieuw verzoek "0 van de reserve gebruikt".

**Hoe we het zagen.** We zetten de uitvoeringsorganisatie op 95% en stuurden 3.000 kritieke verzoeken van de provincie. Ze werden alle 3.000 geaccepteerd, en de bezetting liep op tot 295%. De reserve was 1.350 referentie-GPU-seconden; er werd 27.000 geaccepteerd. De dagsimulator deed het wel goed, dus simulatie en gateways gaven ander gedrag.

**Wat we veranderden** (`engine/inferentienet/gateway.py`, klasse `SiteState`).
- De gateway houdt per tier bij hoeveel werk er ligt, en welk deel daarvan van andere leden komt.
- De ontvanger rekent de reserve daarmee uit, net als de simulator.

**Resultaat.** Na 150 verzoeken (1.350 s) weigert de ontvanger met HTTP 429. Zodra het werk verwerkt is, komt de reserve weer vrij.

## 2. Prioriteit ging verloren tussen gateways

**Regel uit `policy.yaml`.** Werk met een hogere prioriteit gaat voor: `kritiek` vóór `interactief` vóór `batch`.

**Wat er misging.**
- De gateway publiceerde alleen de totale bezetting (`/federation/v1/status`). Een partner telde die als werk van de hoogste prioriteit. Een kritiek verzoek "zag" daardoor een volle wachtrij, ook als daar alleen nachtwerk stond.
- De eigen wachtrij van een gateway kende ook geen volgorde: alles werd als één stapel verwerkt.

**Wat we veranderden.**
- De status bevat nu ook `load_by_tier` en `external_by_tier`. De ontvangende gateway zet die om naar prioriteiten (`_snapshot_from_status`).
- De wachtrij van een locatie wordt in tier-volgorde verwerkt: eerst `kritiek`, dan `interactief`, dan `batch`.
- `/admin/load` accepteert naast een getal (`{"uvo-rc1": 0.95}`) ook een verdeling per tier (`{"uvo-rc1": {"batch": 0.8}}`). Dit geldt ook voor de API van het team (`POST /api/gateways/load`).

**Resultaat.** De uitvoeringsorganisatie zit op 80% met alleen nachtwerk. Een kritieke analyse van de provincie wordt daar nu geplaatst binnen de norm van 5 seconden.

## 3. De simulator kan een scenario als gegeven krijgen (voor het jaarmodel)

**Wat er ontbrak.** `run()` in `engine/inferentienet/simulate.py` kon alleen scenario's uit `data/scenarios.yaml` draaien, op id. Het jaarmodel ([JAARMODEL.md](JAARMODEL.md)) draait elke dag van het jaar met eigen factoren.

**Wat we veranderden.** `run()` heeft een extra, optioneel argument `scenario`: een scenario in hetzelfde formaat als in `scenarios.yaml`. Zonder dat argument zoekt de functie het scenario op zoals de starter dat doet.

**Resultaat.** Zonder het argument rekent de simulator precies als de starter: alle bestaande tests slagen, en een gewone dinsdag in het jaarmodel zonder groei en zonder gebeurtenissen geeft exact de uitkomst van het scenario `werkdag` (test in `backend/tests/test_api.py`).

## 4. Batchplanning: deadline per opdracht, voorrang en doorschuiven (optioneel)

**Wat er ontbrak.** Batch had één norm van 8 uur voor alles, en werk dat na de nacht niet klaar was, verdween. Zie [BATCHPLANNING.md](BATCHPLANNING.md) voor de afweging.

**Wat we veranderden.** Een beleidsvariant mag een sectie `planning` hebben (`config/variants/batchplanning*.yaml`). Alleen dan:
- `model.py`: `Planning` en `build_planning()`. `World` heeft een optioneel veld `planning`.
- `router.py`: `Request` heeft een optioneel veld `max_delay_s`, de deadline van die aanvraag. Die vervangt de norm van de tier, alleen voor die aanvraag.
- `simulate.py`: elk stukje werk krijgt zijn deadline. Batch die zijn deadline nadert, kan voorrang krijgen. Werk dat na de nacht niet klaar is, gaat als `carry_out` naar de volgende dag (`run(..., carry_in=...)`). De samenvatting telt vraag op de dag van aankomst en wachttijd op de dag dat het werk klaar is.

**Resultaat.** Zonder `planning` rekent alles precies als de starter. Alle scenario's van de starter geven in beide standen dezelfde samenvatting en dezelfde beslissingen als vóór de wijziging. Alle bestaande tests slagen; drie nieuwe tests staan in `backend/tests/test_api.py`.

## 5. Zelfstandig Mesa-ABM naast de startermotor

Op teamverzoek is een ABM toegevoegd in `abm/`, met drie Python-hoofdbestanden: `agents.py`, `model.py`
en `model_run.py`, een README en twee zelfstandige CSV's. De netwerk- en vraagdata, jaarfactoren en
batchdeadlines zijn als invoer overgenomen in `aanbieders.csv` en `vraag.csv`. De runtime leest geen
bestanden buiten die map. `scripts/export-abm-inputs.py` documenteert de herhaalbare historische omzetting.
De README en de CSV-velden source/fact/assumption benoemen de precieze herkomst en ontbrekende data.

De ABM-router, uurwachtrijen en verrekening zijn nieuw geschreven. Er zijn vier overheidsrollen en twee
typen externe aanbieders: onderzoek en commercieel. De uurstap blijft behouden op expliciet verzoek
van Bruce. Intern zijn werk en tijd GPU-seconden/seconden. Publieke en onderzoeksaanbieders rekenen
vaste en variabele kosten zonder marge toe; commerciële facturen zijn aparte externe kosten.
De aanvankelijk door de agent bedachte schaarsteopslag, machtskorting en kooplimieten zijn op verzoek
van Bruce verwijderd. Nieuwe demo-kostprijzen zijn herkenbaar als aannames gelabeld.

Deelplafonds zijn harde maxima; eigen en extern werk gebruiken dezelfde capaciteit. De oude
switchingtol en solidariteitsreserve zijn niet overgenomen. Werk blijft over dagen bewaard. De code
heeft uitgebreid commentaar, docstrings en gedragscontroles in `tests/test_abm.py`. De to-do voor betere
deadlinebewuste routering blijft open. De nieuwe uitvoer is schema 3 met expliciete secondevelden.

Er is voor dit ABM niets gewijzigd in `engine/`, `data/`, `gateways/` of `docs/challenge/`. De bestaande
frontend en API blijven de eerdere motor gebruiken. Gatewaypaden in het ABM zijn gesimuleerd, zonder
HTTP- of modelaanroepen. Zie [../abm/README.md](../abm/README.md) voor de volledige regels en beperkingen.

## Wat bewust hetzelfde bleef in de bestaande startermotor

- **Achterwaarts compatibel.** Een getal bij `/admin/load` betekent net als vroeger: belasting met de hoogste prioriteit. Een status zonder `load_by_tier`, van een gateway die nog niet is bijgewerkt, wordt gelezen zoals de starter dat deed. Zo kan een federatie leden stap voor stap bijwerken.
- **Verrekening en markt** zijn niet veranderd. Router en simulator kregen alleen de optionele uitbreidingen uit punt 3 en 4; zonder die opties zijn de rekenregels gelijk.
- **De zes demostappen op de pagina Gateways** geven precies dezelfde uitkomsten als met de originele code. Dat hebben we gecontroleerd door ze naast elkaar te draaien.

## Tests

- `engine/tests/test_gateway_tiers.py`: 8 nieuwe tests. Die faalden op de originele code en slagen nu.
- Alle bestaande tests slagen: 56 in `engine/` en 15 in `backend/`.

## Nog niet aangepakt

Uit dezelfde controle van de starter:
- **Batchwerk verhuist, ook als de eigen GPU's vrij zijn.** De router vergelijkt het tarief van de eigen locatie met dat van een partner, maar eigen capaciteit is al betaald. Dit is ook een beleidskeuze.
- **Eén haperende partner vertraagt elk verzoek met tot 3 seconden.** De gateway vraagt vóór elke beslissing de status van alle partners op, één voor één.
- **De gateways verrekenen niets.** Verrekening zit alleen in de simulator, en het werk wordt berekend op een aangenomen aantal output-tokens.
