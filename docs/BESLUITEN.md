# Keuzelogboek: wat we besloten, waarom, en waar het bewijs staat

> **Gesimuleerd.** Organisaties, capaciteit, vraag en tarieven zijn fictief. Cijfers komen uit het
> beleidsmodel (`beleidsmodel/`, één gesimuleerde week, ma 1 t/m zo 7 maart 2027) of uit de startermotor
> (`engine/`). Het juridische deel is een ontwerp en is **niet juridisch getoetst**.

Dit document zet per keuze op een rij: wat de challenge vraagt, wat wij kozen, welk alternatief er was,
waarom we dit kozen, en waar het bewijs staat. Ook keuzes die afwijken van de starter-repo of van de brief
staan erin, met wat ze kosten. Waar een keuze een aanname is of nog getoetst moet worden, staat dat erbij.

Overzicht per criterium van de challenge: [TERUGKOPPELING_CHALLENGE.md](TERUGKOPPELING_CHALLENGE.md).

---

## B1. Opbouw van het prototype: drie delen met elk een eigen rol

**Hoe de drie modellen samenhangen.** Het prototype heeft drie delen met elk een eigen rol:

1. **Beleidsmodel** (`beleidsmodel/`), het hoofdmodel: hiermee zijn de hefbomen onderzocht, en alle
   conclusies en presentatiecijfers komen eruit.
2. **Routeringsdemo** (`engine/` en de gateways, gebaseerd op de starter): laat live zien hoe een verzoek
   intern of extern wordt gerouteerd, met uitleg per beslissing (M1, M2, S1).
3. **Jaarverkenning** (`abm/`): een verkennend jaarmodel dat de interfacepagina's voedt en laat zien wat
   delen over een jaar oplevert. De conclusies steunen op het beleidsmodel.

| Model | Vraag die het beantwoordt | Tijdstap en periode | Wordt gebruikt voor |
|---|---|---|---|
| Beleidsmodel `beleidsmodel/` (Mesa + EMA Workbench), hoofdmodel | Welke spelregels (headroom, batchvenster, groottebeleid) verlagen de piek zonder dat chat of kritiek werk trager wordt? | Kwartier, een week (optioneel een maand) | Alle cijfers in TERUGKOPPELING_CHALLENGE.md, OVERZICHT_RESULTATEN.md en het dashboard in `beleidsmodel/dashboard/`. Onderbouwing van de spelregels (M4, kernvraag 5). |
| Routeringsdemo `engine/` + gateways (starter, met reparaties) | Werkt de routering per verzoek tussen echte HTTP-gateways, en is elke beslissing uitlegbaar? | Per verzoek, een dag per kwartier | Interfacepagina's Live gateways en Jaarmodel; verrekening en markt (`settlement.py`, `market.py`). Bewijs voor M1, M2 en S1. |
| Jaarverkenning `abm/` (Mesa) | Wat levert capaciteit delen op, en wat kost het, over een heel kalenderjaar? | Uur, een jaar | Interfacepagina's Dashboard (startpagina), Routering, Organisaties en Berekeningen (via `backend/app/abm_runs.py`). |

Het beleidsmodel neemt aanbieders, capaciteit en tarieven over uit `abm/aanbieders.csv`, zodat beide
modellen hetzelfde netwerk beschrijven.

| | `beleidsmodel/` | `abm/` |
|---|---|---|
| Doel | Hefbomen vergelijken en de beste spelregel per scenario vinden | Laten zien wat delen over een jaar oplevert en kost, met kostendeling |
| Tijdstap | Kwartier | Uur |
| Periode | Week (of maand) | Kalenderjaar 2027 |
| Vergelijking | 24 hefboomcombinaties × 4 scenario's, nulmeting en "geen delen"; EMA met 40 onzekerheidsscenario's | Alleen lokaal tegenover capaciteit delen |
| Uitvoer | Cijfers in de documenten en het dashboard | Interface |

**Waarom niet één model.** De startermotor beslist per verzoek en legt elke stap uit. Dat is wat de jury
vraagt bij "waarom ging X naar Y" (S1). Maar die motor rekent een dag, en heeft geen hefbomen om beleid
te vergelijken. Om beleidskeuzes te onderbouwen hebben we een model nodig dat honderden runs over
langere tijd doet (24 hefboomcombinaties × 4 scenario's, en 40 × 24 in EMA). Beide gebruiken hetzelfde
netwerk: dezelfde zes aanbieders en dezelfde dataklassen.

**Bewuste verschillen tussen de modellen:**
- Extern: de startermotor laat `openbaar` en `intern` naar een externe partij gaan, het beleidsmodel alleen
  `openbaar` (zie B3).
- Anti-greedy-regels: de startermotor gebruikt `min_gain`, `receiving_protection` en `switching_toll`, het
  beleidsmodel headroom en het batchvenster (zie B4).
- Chatnorm: de startermotor heeft 60 s voor `interactief` (`data/policy.yaml`), het beleidsmodel meet chat
  binnen 10 s (zie B6).

---

## B2. Aanpak A en B gecombineerd, zonder centrale broker

**Brief.** Aanpak A (gefedereerde gateways) en B (marktmechanisme) mogen gecombineerd worden.

**Keuze.** A als basis: elke organisatie een eigen gateway, eerst eigen GPU's, dan een andere overheid,
dan extern. De ontvanger toetst zelf opnieuw. B als bestuurlijke laag: voorrang op urgentie, verrekening
tegen kostprijs. Een markt per kwartier (`engine/inferentienet/market.py`, uit de starter) is een optie
voor echte schaarste, niet de standaard.

**Alternatief.** Een centrale broker of een markt als hoofdmechanisme.

**Waarom.**
- De brief vraagt dat elke eigenaar verantwoordelijk blijft en dat gevoelige data de eigen kolom niet
  verlaat. Met een eigen gateway per organisatie houdt elke eigenaar zelf de controle over wat binnenkomt.
- Zonder centrale partij is er geen nieuw orgaan nodig, en dat maakt een convenant mogelijk in plaats van
  een gemeenschappelijke regeling (B7).
- Voorrang op urgentie en niet op geld: kritiek publiek werk (bijv. meldingen) mag niet verliezen van een
  organisatie met meer budget.

**Bewijs.** `engine/inferentienet/gateway.py`, `router.py`; pagina Gateways in de interface;
[AANPAK.md](AANPAK.md).

---

## B3. Externe partijen krijgen in het beleidsmodel alleen `openbaar`

**Verschil met de starter.** De starter (`data/network.yaml`, `accepts_from_others`) laat onderzoek-ai en eu-cloud ook
`intern` verwerken. Het beleidsmodel is strenger (`EXTERN_MAG = ("openbaar",)` in `beleidsmodel/model.py`).

**Waarom.**
- `intern` bevat geen persoonsgegevens, maar wel vertrouwelijke beleids- of bedrijfsinformatie
  ([DATACLASSIFICATIE.md](DATACLASSIFICATIE.md)). Of een commerciële partij dat mag verwerken, hangt af van
  contracteisen (EU-jurisdictie, geen bewaring, geen training) die nog niet bestaan. Zolang dat niet
  getoetst is, kiezen we de veilige kant.
- De brief noemt digitale autonomie en het binnenhouden van gevoelige data als kern. Een strengere regel
  past daarbij.

**Effect in het model.** Weinig. Met deze regel gaat in S0 t/m S2 vrijwel niets naar extern
(0 tot 0,02% van de tokens), en ook zonder extern worden de normen in die scenario's gehaald. Alleen bij
dubbele vraag (S3) is extern nodig: 2% van de tokens.

**Beperking.** We hebben **niet** doorgerekend wat er verandert als `intern` wel extern mag. In
[AANNAMES.md §8](AANNAMES.md#8-overzicht-welke-aannames-zijn-het-gevoeligst) staat deze aanname als
"groot voor extern en gemeenten". [BESTUUR.md](BESTUUR.md) beschrijft de contracteisen waaronder `intern`
later naar een EU-cloud zou kunnen; dat is de route als de juridische toets positief is.

---

## B4. Tegen hebzuchtige routering: headroom en batchvenster in plaats van alleen `min_gain`

**Brief.** De brief waarschuwt (via FAIR-Compute) dat ongeregeld delen de belasting bij de ontvanger kan
ophopen, en vraagt broker-regels: minimale winst voordat werk verhuist, bescherming tegen overbelasting,
een overstaptol.

**Keuze.** In de startermotor staan die drie regels aan (`data/policy.yaml`, `coordination`:
`min_gain` 30 s of 20%, `receiving_protection` 85%, `switching_toll` 5 s + 10%), met een strengere variant
in `config/variants/sterke-bescherming.yaml`. In het beleidsmodel bereiken we hetzelfde doel met twee
hefbomen die we konden doorrekenen:
- **Headroom:** batchwerk en werk voor anderen vullen hooguit (1 − headroom) van de capaciteit. Dat is
  bescherming van de ontvanger, uitgedrukt als vrije ruimte.
- **Batchvenster:** batch draait 's avonds, 's nachts en in het weekend.

**Waarom.** Het model laat zien waar het probleem zit: **delen zonder regels maakt een gewone week drukker**
(kwartieren boven 90%: 28% zonder delen, 36% met ongeregeld delen), omdat batches van anderen overdag
binnenkomen. Met headroom 30% en "klein eerst" zakt dat naar 1%, en stijgt chat binnen 10 s bij de gemeenten
van 81% naar 99,8% ([OVERZICHT_RESULTATEN.md](../beleidsmodel/OVERZICHT_RESULTATEN.md)). Dat is precies het
effect dat de brief vraagt.

**Beperking.** Een overstaptol en een minimale winst zitten niet in het beleidsmodel en het ABM. In het
beleidsmodel heeft werk elders wel een vaste vertraging (0,5 s naar een andere overheid, 1 s naar extern),
wat werkt als een kleine tol. Het effect van `min_gain` zelf is alleen in de startermotor te zien (Scenario,
naïef tegenover gecoördineerd).

---

## B5. Welke spelregel is "het beste": per periode kiezen, niet één instelling

**Uit het model.** Geen combinatie wint overal. Headroom helpt in een gewone week; bij dubbele vraag maakt
headroom chat juist slechter en werkt het batchvenster het best (gemiste deadlines 8 → 3).

**Keuze.** De netwerkraad stelt de instelling per periode vast (bijv. strenger batchvenster in de
aangifteperiode), en stelt ook de gewichten van de totaalscore vast. Nu wegen alle metrics gelijk: dat is
een **aanname** ([AANNAMES.md §6](AANNAMES.md#6-metrics-en-hoe-beste-wordt-gekozen)).

**Waarom geen vaste regel.** Een vaste regel zou in één van de scenario's aantoonbaar slechter uitpakken.
Het model maakt die afweging zichtbaar, en dat is de reden om het als beleidsinstrument te gebruiken.

---

## B6. Chat binnen 10 s als norm in het beleidsmodel

**Verschil met de starter.** De starter gebruikt 60 s voor `interactief`. Het beleidsmodel meet chat binnen 10 s.

**Waarom.** De brief zegt dat interactief werk "vrijwel direct" moet zijn. Een minuut wachten op een
chatantwoord is niet werkbaar; 10 s is strenger en dus een zwaardere toets voor de spelregels. Het getal is
een **voorlopig teambesluit**, niet onderzocht. Kritiek binnen 5 s komt uit de challenge en is gelijk in
beide modellen.

---

## B7. Juridische vorm: convenant met raamverwerkersovereenkomst en SLA's

**Brief.** Noem het instrument (convenant, gemeenschappelijke regeling, SLA) en waarom. Doe niet alsof het
kader al bestaat.

**Keuze.** Convenant onder de GDI-governance, met één raamverwerkersovereenkomst (AVG) en een SLA per
aanbieder. Details en open vragen: [BESTUUR.md §1](BESTUUR.md#1-juridisch-en-bestuurlijk-instrument-m3).

**Waarom niet de alternatieven.**
- **Gemeenschappelijke regeling:** Rijksdeelname vraagt een Koninklijk Besluit en een nieuw openbaar
  lichaam, terwijl ons ontwerp geen centrale uitvoerder heeft (B2). Pas logisch bij gezamenlijke inkoop of
  een gezamenlijk rekencentrum.
- **Alleen SLA's tussen paren:** schaalt niet; bij n leden zijn n(n−1)/2 afspraken nodig, en er is dan geen
  plek voor gezamenlijke regels, verrekening en escalatie.

**Beperking.** Niet getoetst door een jurist. Vier open vragen staan in BESTUUR.md, waaronder of een
convenant bindend genoeg is voor verrekening, en of technische scheiding voldoende is voor art. 67 AWR.

---

## B8. Verrekening: in de motor per plaatsing in GPU-uren, per token als ontwerp

**Wat draait.** De startermotor boekt elke plaatsing buiten de eigen organisatie (afnemer, aanbieder,
urgentie, GPU-tijd) en berekent netto posities per organisatie (`engine/inferentienet/settlement.py`,
pagina Verrekening). Tarieven komen uit `data/network.yaml` (fictief), met een factor per urgentie uit
`data/policy.yaml`.

**Wat ontwerp is.** Kostprijs als principe, maandelijks netto saldo en de omrekening naar een prijs per
token (C2) staan in [BESTUUR.md §3](BESTUUR.md#3-verrekening-wat-betaalt-de-gebruiker-wat-krijgt-de-aanbieder-m4-c2),
niet in code.

**Waarom kostprijs en netto saldo.** Tussen overheden past geen winstmarge (publiek-publieke samenwerking,
art. 2.24c Aanbestedingswet; nog te toetsen). Netto verrekenen beperkt het aantal geldstromen tot één per
organisatie per maand.

---

## B9. `bijzonder` verlaat de eigen organisatie nooit

**Brief.** Belastinggegevens (art. 67 AWR) mogen de eigen kolom nooit verlaten.

**Keuze.** Een harde regel in beide modellen: werk met `bijzonder` draait alleen op de eigen GPU's. Geen
weging, geen uitzondering bij drukte. `vertrouwelijk` mag naar een andere overheid, nooit extern.

**Waarom hard.** Een afweging (bijv. "alleen bij uitval") maakt de regel afhankelijk van de bezetting en
dus moeilijk controleerbaar. Een harde regel is te toetsen in de log van elke beslissing.

---

## B10. Wat gesimuleerd is en hoe dat gelabeld is

- Elke pagina van de interface toont het label "Gesimuleerd" in de kopbalk (`SimulatedBadge` in
  `frontend/src/App.tsx`).
- README, alle documenten en het dashboard dragen het label bovenaan.
- De gateways praten echt via HTTP met elkaar, maar er draait geen taalmodel: de GPU's en antwoorden zijn
  gesimuleerd.
- Het dashboard staat in de repo: `beleidsmodel/dashboard/index.html` (data in dezelfde map).

---

## B11. Regels per model naast elkaar, en welke het voorstel is

De drie modellen zijn op verschillende momenten gebouwd en gebruiken deels andere regels. **Ons voorstel
volgt het beleidsmodel**, omdat daar de cijfers en de onderbouwing vandaan komen. De andere twee laten
zien dat de routering werkt (engine) en wat delen over een jaar doet (ABM).

| Regel | `engine/` (starter) | `abm/` | `beleidsmodel/` (voorstel) |
|---|---|---|---|
| Wat mag naar extern | `openbaar` en `intern` | `openbaar` en `intern` | Alleen `openbaar` (B3) |
| `vertrouwelijk` | Alleen andere overheden | Alleen andere overheden | Alleen andere overheden |
| `bijzonder` | Alleen eigen organisatie | Alleen eigen organisatie | Alleen eigen organisatie |
| Bescherming van de ontvanger | `min_gain` 30 s / 20%, max. 85% bezetting, overstaptol 5 s + 10% | Deelplafond 40%, eigenbescherming 75% | Headroom 0–30% voor batch en werk van anderen (B4) |
| Batch | Norm 8 uur (variant: deadline per opdracht) | Deadline per opdracht | Batchvenster 17–07 uur en weekend |
| Chatnorm | 60 s | n.v.t. | 10 s (B6) |
| Tarief overheden | €1,50–2,80 per locatie | Kostprijs €1,15 | Kostprijs €1,15 (B8) |

De regels voor `vertrouwelijk` en `bijzonder` zijn in alle drie gelijk. De verschillen zitten in extern,
bescherming en tarief.

---

## B12. Wat de metrics wel en niet laten zien

- **De capaciteit is er, maar op het verkeerde moment.** In een gewone week is de benutting over 24 uur
  48%, in kantooruren 94% (S0, nulmeting). Dat is de kern van het voorstel: werk verschuiven in de tijd en
  naar wie ruimte heeft, in plaats van op de piek capaciteit bij te kopen.
- **P95-belasting zit in de nulmeting tegen het plafond.** De bezetting kan niet boven 100% en de
  wachtrijformule rekent met hooguit 99%. "100% → 76%" betekent dus: van vol naar met ruimte, niet een
  daling van 24% van de vraag. Het aandeel kwartieren waarin een organisatie boven 90% zit (S0: 35,5% →
  0,6%) meet het effect beter.
- **Kosten onderscheiden de varianten nauwelijks.** Omdat alle overheden dezelfde kostprijs hebben en er in
  S0 t/m S2 bijna niets extern gaat, blijven de kosten per miljard tokens in S0 €9,9 in elke variant. De
  kostmetric telt mee in de totaalscore, maar bepaalt de keuze niet.
- **Eén vraagreeks.** De vraag is één synthetische realisatie (vaste seed `20270301`), zonder herhalingen.
  Kleine verschillen tussen combinaties kunnen ruis zijn. EMA varieert de vraagfactor, de piek en de uitval,
  maar niet het toeval in de vraag. Meerdere seeds draaien is een volgende stap.

Reproduceren: `cd beleidsmodel && python draai.py --scenario S0 --headroom 0.3 --grootte 1` geeft de
S0-cijfers hierboven (ongeveer 6 seconden).

---

## Beperkingen en vervolgstappen

| Beperking | Gevolg | Waar beschreven |
|---|---|---|
| Vraag is synthetisch | Of er echt schaarste is, weten we niet | [AANNAMES.md §4](AANNAMES.md#4-vraag-en-scenarios-externe-factoren) |
| Wachttijd is een wachtrijformule, geen meting | "Binnen 5/10 s" is een indicatie | [AANNAMES.md §3.4](AANNAMES.md#34-wachttijd) |
| Geen VRAM en geen laadtijd van modellen | Model is optimistisch | [AANNAMES.md §8](AANNAMES.md#8-overzicht-welke-aannames-zijn-het-gevoeligst) |
| Organisaties volgen altijd de regels | Egoïsme en een uitleenplafond niet getest | [OVERZICHT_RESULTATEN.md](../beleidsmodel/OVERZICHT_RESULTATEN.md) |
| Vijfde lid niet in de demo getest | S3/C3 alleen ontwerp | [AANPAK.md](AANPAK.md) |
| Eén vraagreeks met vaste seed, geen herhalingen | Kleine verschillen kunnen ruis zijn | B12 |
| Bij dubbele vraag lost geen regel het tekort op | Extra capaciteit nodig | [TERUGKOPPELING_CHALLENGE.md](TERUGKOPPELING_CHALLENGE.md) |
