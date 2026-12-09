# Eerste Mesa-ABM van het Overheid Inferentie Netwerk

**GESIMULEERD.** Vier fictieve organisaties maken werkitems uit de bestaande dataset en voeren ze zelf
uit of vragen via een router hulp aan een partner. Aanbod en prijs reageren op de eigen openstaande
vraag. Er zijn geen echte GPU's, modelaanroepen, persoonsgegevens of HTTP-gatewayverbindingen.

Dit is een zelfstandige eerste versie op basis van Python en Mesa 3.5.2. De bestaande app en
startermotor blijven beschikbaar. Het ABM importeert geen code uit `engine/` of `backend/`.

## Draaien en controleren

Voer vanaf de repo-root uit, met Python 3.12 of nieuwer:

```bash
bash scripts/abm.sh setup                    # eigen omgeving: abm/.venv
bash scripts/abm.sh check                    # gedragscontroles, eindigt met OK of FAIL
bash scripts/abm.sh calendar-check           # alle dagen vergelijken met het eerdere jaarmodel
bash scripts/abm.sh run --hours 48            # korte vergelijking van twee scenario's
bash scripts/abm.sh run                       # lokaal en delen, volledig kalenderjaar
bash scripts/abm.sh run --max-share 0.10      # vergelijk met een uniform deelplafond van 10%
```

Standaard krijgt iedere run een nieuwe map onder `results/abm/`. Deze uitvoer en de Python-omgeving
staan niet in Git. Met `--out results/abm/mijn-proef` kies je zelf een nieuwe uitvoermap.
Een bestaande uitvoermap wordt geweigerd, zodat eerdere resultaten behouden blijven.

Overige opties: `--mode local|sharing|compare`, `--seed 123`, `--config abm/config.yaml`, `--hours 8760`.
Zonder `--hours` wordt de lengte van het kalenderjaar gebruikt, dus ook een schrikkeljaar kan.
`calendar-check` vereist ook de reeds ingerichte `backend/.venv`, omdat die controle het eerdere
jaarmodel als onafhankelijke referentie uitvoert. Het ABM zelf heeft die omgeving niet nodig.

## De drie Python-hoofdbestanden

| Bestand | Verantwoordelijkheid |
|---|---|
| `agents.py` | `Item`, parent class `OverheidsAgent`, subclasses `Gemeente`, `Ministerie`, `Uitvoeringsorganisatie`, `Provincie` |
| `model.py` | `InferenceNetwork(mesa.Model)`, kalender, `Router`, uurstappen, boekhouding en metrics |
| `model_run.py` | CLI, bevroren invoerkopie, scenariovergelijking en export |

De organisatieagents erven van `mesa.Agent`. Items zijn passieve werkobjecten, geen aparte Mesa-agents.
Commentaar en docstrings leggen de eenheden, aannames, beslisregels en fasen uit. Gedragscontroles staan
apart in `tests/test_abm.py`. De Python-bestanden zijn ook vanuit een notebook te importeren.

## Aansluiten op een app

De ABM-versie wordt aangeboden op branch `codex/abm-eerste-versie`. Maak de app op een eigen branch
vanaf die versie, bijvoorbeeld:

```bash
git fetch origin
git switch -c codex/abm-app origin/codex/abm-eerste-versie
bash scripts/abm.sh setup
bash scripts/abm.sh run --mode compare --hours 48 --out results/abm/app-proef-001
```

Laat een app-backend de CLI als aparte job starten vanuit de repo-root met `abm/.venv/bin/python -m
abm.model_run`. Gebruik een unieke uitvoermap per job. Zo kan de bestaande backend zijn eigen omgeving
blijven gebruiken en blokkeert een volledige jaarberekening niet de webrequest. Meld een run pas als
geslaagd als het proces exitcode 0 heeft; `summary.json` wordt vóór enkele CSV-exports geschreven.

Lees daarna `comparison.json` voor de scenariovergelijking, de `summary.json` per scenario voor
kengetallen, `organisations-hourly.csv` voor grafieken en `flows.csv`/`settlement.csv` voor matrices.
`items.csv.gz` bevat itemdetails met aantallen, tokens en rekenwerk. `routes.csv.gz` verklaart de
bestemming. De app moet `simulated` en de beperkingen zichtbaar houden. Alle berekeningen zijn lokaal;
de branch bevat geen gegenereerde resultaten of Python-omgeving.

## Dataset en jaarverloop

Een organisatieagent maakt **één Item per eigen datasetrij per dag**. De bestaande dataset bevat
kwartierbundels: een Item vertegenwoordigt daarom vaak meerdere verzoeken. `requests` bewaart dat
aantal, `work` de hoeveelheid referentiecompute. Dit is een eerste ontwerpkeuze, geen eis van Mesa.

### Grootte van een verzoek of batch

Grootte telt al mee in de hoeveelheid benodigde compute. De input heeft totale input- en outputtokens
per bundel. De gekozen modelklasse heeft voor ieder type token een fictieve rekenkost:

```text
work_ref_gpu_hours = (tokens_in / 1000 × gpu_s_per_1k_in
                   + tokens_out / 1000 × gpu_s_per_1k_out) / 3600
```

`Item.tokens_in` en `Item.tokens_out` bewaren die totale tokenaantallen, `Item.requests` het aantal
verzoeken, `Item.work` het totale rekenwerk en `Item.remaining` het resterende werk. De itemexport bevat
ook tokens en referentie-GPU-uren per verzoek, zodat een app bundelomvang en individuele verzoekgrootte
apart kan tonen. De waarden per verzoek zijn gemiddelden binnen de bundel.

Een referentie-GPU-uur staat voor het werk van één referentie-GPU gedurende één uur. Het is geen token,
geen itemteller en geen vaste doorlooptijd: snelheid en parallelle capaciteit bepalen hoeveel werk een
locatie per uur kan uitvoeren. Tarieven worden omgerekend naar de echte GPU-uren van die locatie.

Voorbeeld uit de fictieve gewone werkdag, vóór jaarfactoren: de batch voor bezwaarschriften bevat
1.500.000 classificatieverzoeken, 2.250.000.000 inputtokens en 30.000.000 outputtokens. Samen kost dat
14,17 referentie-GPU-uren. Een afzonderlijk classificatieverzoek in die bundel is relatief klein; de
batch is groot door het aantal verzoeken. De urgentie `batch` geeft op zichzelf geen groottefactor.
Alle tokenkostprijzen zijn aannames uit `data/network.yaml`, geen gemeten modelprestaties.

De vier kwartieren worden ondergebracht in hun uur (`slot // 4`). Alle bundels in dat uur gelden als
beschikbaar aan het begin van de uurstap. We modelleren geen volgorde of precieze latentie binnen een
uur en doen geen uitspraken over seconden-SLA's. Capaciteit is gedurende het uur deelbaar over items.

Het startjaar en de vraagfactoren komen uit `config/jaar.yaml`. Groei, weekdag, feestdag, vakanties en
overlappende pieken volgen de kalenderberekening uit het eerdere `backend/app/year.py`, inclusief de
afronding op vier decimalen. Daarna worden aantallen en tokens afgerond zoals in de oude
`apply_overlays()`. Rekenwerk wordt opnieuw bepaald uit tokens en modelklasse; de informatieve kolom
`ref_gpu_seconds` wordt niet als zelfstandige waarheid gebruikt.

De kalenderfeiten en de verzonnen piekhoogten blijven in het invoerbestand afzonderlijk gelabeld als
`feit` en `aanname`. Capaciteiten, vraag, tarieven en alle gedragsverschillen zijn fictief.

## Organisaties, gedrag en onderhandelingsmacht

Capaciteit, modellen, acceptatieregels en basisprijzen komen uit `data/network.yaml`. Deze eerste versie
gebruikt de vier overheidslocaties, één per organisatie. Onderzoek en commerciële aanbieders doen nog
niet mee. Daardoor kan een lokale nulmeting bijvoorbeeld werk weigeren dat alleen bij een partner een
passend model vindt. Vergelijk dus ook het geweigerde werk, niet alleen wachttijd van afgerond werk.

De aannames voor gedrag en kostprijzen staan in `abm/config.yaml`. De subclasses hebben verschillende
standaardparameters voor korting en schaarsteopslag; die zijn configureerbaar. Dit zijn **geen gemeten
machtsposities van echte overheden**. Hun effect is concreet: ze veranderen de aangeboden prijs en
kunnen bepalen of een koper een aanbod accepteert of wacht.

Per uur publiceert iedere agent een aanbod op basis van zijn eigen openstaande vraag:

```text
capaciteit_ref = aantal_GPU's × speed_factor × beschikbaarheidsaandeel
hard_deelplafond = capaciteit_ref × max_share
aanbod = min(hard_deelplafond, max(0, capaciteit_ref - eigen_open_werk × own_protection))
```

`max_share` geldt voor **alle andere agents samen per uur**. Zonder override geldt `max_external_share`
uit het netwerkbestand. Het aandeel is een plafond, geen verplichting om het ook te leveren. Ook kritiek
werk kan dit maximum niet passeren. Eigen werk en partnerwerk gebruiken samen dezelfde fysieke capaciteit.

De onderhandelde prijs is een eenvoudige expliciete formule:

```text
druk = min(1, eigen_open_werk / capaciteit_ref)
aanbiedingsprijs = basistarief × (1 + scarcity_markup × druk)
prijs = aanbiedingsprijs × max(min_price_fraction, 1 - korting_van_koper) × urgentiefactor
```

De koper weigert prijzen boven zijn geconfigureerde kooplimiet maal dezelfde urgentiefactor. Dit is een
eerste model van onderhandelingsmacht, geen iteratieve veiling of lerende strategie. Publieke prioriteit
blijft belangrijker dan macht of betalingsbereidheid.

## Router en lokale verantwoordelijkheid

De router bemiddelt tussen gesimuleerde lokale gateways. `OverheidsAgent.accepts()` is het lokale
acceptatiebesluit. Deze simulatie gebruikt functies, geen HTTP. Een route is expliciet zichtbaar als
`organisatie/intern -> router -> partner/intern`, of alleen de lokale gateway.

1. Harde filters: dataclass, passende modelklasse en lokale acceptatie van urgentie en dataclass.
2. Behandel eerst kritiek, dan interactief, dan batch. Binnen een prioriteit gaat oudere vraag voor;
   gelijktijdige items hebben een reproduceerbaar lotnummer, zodat een organisatienaam geen voorrang geeft.
3. Gebruik passende vrije eigen capaciteit eerst. Dit geldt ook voor batch.
4. Kies anders de toegestane, betaalbare partner met de laagste prijs per referentie-GPU-uur.
5. Voer alleen uit wat binnen vrije capaciteit én het gepubliceerde aanbod past. Boek dat direct af.

Een item krijgt bij zijn eerste uitvoering één vaste uitvoerder. Gedeeltelijk werk blijft daar en kan
volgende uren doorgaan; het wordt niet gekopieerd of tussentijds verplaatst. Dataclass `bijzonder` blijft
altijd binnen de eigen organisatie. Geen toegestane model/bestemmingscombinatie betekent `geweigerd`.
Tijdelijke schaarste of een te hoge prijs betekent wachten. De reden staat in de uitvoer.

Alle open items lopen door tussen dagen, ook als ze te laat zijn. De batchdeadlines en het maximum van
120 uur komen uit `config/variants/batchplanning.yaml`. Het plafond begrenst de afgesproken deadline,
niet de bewaartijd van een item. Er is geen deadlinevoorrang en geen automatische verwijdering.
Kritiek en interactief hebben in dit uurmodel een expliciete aangenomen deadline van één uur.
Deze nieuwe router is niet de oude starterrouter: onder meer de oude switchingtol en reserve zijn niet
overgenomen. De regels hierboven beschrijven het ABM volledig.

## Kosten, uitvoer en noemers

Referentie-GPU-uren zijn de gedeelde werkeenheid. Echte GPU-uren = referentie-GPU-uren / speed_factor.
Tarief en operationele kosten gelden per echte GPU-uur. Een fictieve vaste kostprijs geldt per beschikbare
GPU-uur, ook bij onbenutte capaciteit. Die vaste en variabele kostprijzen zijn extra ABM-aannames.

Verrekening gebeurt per werkelijk verwerkt stukje partnerwerk: dezelfde euroboeking is een uitgave bij
de koper en een ontvangst bij de aanbieder. Onderlinge betalingen zijn geen extra netwerkkosten.
`resource_cost_eur` bevat vaste en variabele kosten, zonder interne betalingen dubbel te tellen.

| Uitvoer per scenario | Inhoud |
|---|---|
| `summary.json` | Totalen, organisaties, groepscijfers, werkstromen, geldstromen en beperkingen |
| `hours.csv` | Open items en resterend werk aan het einde van ieder uur |
| `organisations-hourly.csv` | Per agent capaciteit, aanbod, uitgevoerd eigen/partnerwerk, beginwachtrij en cumulatieve verrekening |
| `items.csv.gz` | Ieder item precies eenmaal, bij afronding/weigering of als open eindstand |
| `routes.csv.gz` | Eerste toewijzing van ieder gestart item, inclusief gatewaypad en reden |
| `settlement.csv` | Bruto schuld van iedere afnemer aan iedere aanbieder, in geld en compute |
| `flows.csv` | Uitgevoerd werk en afgeronde verzoeken per herkomst/bestemming |
| `groups.csv` | Vraag en uitkomsten per organisatie, urgentie en dataclassificatie |

Lege gebeurtenislogs of verrekenmatrices krijgen geen CSV-bestand. De JSON bevat altijd de bijbehorende
lijsten. `inputs/` bewaart de volledige gebruikte invoer; `sources.json` bevat de bronpaden en SHA-256's.
Herhaal met `--config results/abm/<run>/inputs/config.yaml`, dezelfde seed en dezelfde horizon.

De gemiddelde/piekwachtrij is de openstaande eigen vraag **na aankomst, vóór uitvoering** per uur,
inclusief gedeeltelijk uitgevoerd werk. Wachttijd = eerste startuur minus aankomstuur. Doorlooptijd =
einduur van afronding minus aankomstuur. Gemiddelden wegen met het aantal verzoeken en gelden uitsluitend
voor afgeronde bundels. Niet-afgeronde en geweigerde items en hun resterende werk staan apart.

`own_demand_*_share` gebruikt alle eigen aangevraagde compute of verzoeken als noemer. De lokale en
externe aandelen tellen bij open of geweigerd werk dus niet op tot 100%. `executed_for_*_share` gebruikt
alle werkelijk uitgevoerde compute als noemer; de verzoekaandelen gebruiken afgeronde verzoeken.
`request_equivalents` in werkstromen verdeelt het aantal verzoeken naar rato van verwerkt werk en is
bij gedeeltelijke bundels een rekenequivalent, geen telling van individueel afgeronde verzoeken.

## Controles en vervolg

`bash scripts/abm.sh check` test onder meer het gedeelde plafond over meerdere afnemers, bescherming
van bijzondere data, prioriteit, doorlopende gedeeltelijke uitvoering, prijsonderhandeling en geldbehoud.
Ook tijdens iedere uurstap controleert het model behoud van werk, capaciteit en sluitende verrekening.

Voor de inlevering blijven de gatewaydemonstratie, juridische keuze en governance-schets nodig. Deze
eerste CLI-simulatie maakt de allocatieregels en gesimuleerde gatewaypaden zichtbaar, maar is nog geen
integratie met de bestaande frontend of echte gateways. De keuze voor een juridisch vehikel is niet
door het ABM vastgesteld. Zie de challengecriteria M1 tot en met M5 en S2.

Mesa API-referentie: [eerste model](https://mesa.readthedocs.io/v3.5.2/tutorials/0_first_model.html).
