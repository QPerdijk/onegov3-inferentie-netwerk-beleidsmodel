# Aannames en aanpak van het beleidsmodel

> **GESIMULEERD.** Alle getallen in dit document komen uit een simulatie met fictieve data. Ze laten zien
> hoe de regels werken, niet hoe groot de effecten in werkelijkheid zijn.

Dit document legt uit hoe het beleidsmodel (`beleidsmodel/`) is opgebouwd en welke aannames erin zitten.
Per aanname staat waar hij vandaan komt:

| Bron | Betekenis |
|---|---|
| **Challenge** | Staat in de challengetekst of de starterdata (`docs/challenge`, `data/`) |
| **Teambesluit** | Bewuste keuze van ons team, met reden |
| **Aanname** | Inschatting zonder bron, nodig om te kunnen rekenen; moet bij echt gebruik worden vervangen |
| **Fictief** | Demo-getal uit de starterdata of door ons verzonnen; geen meting |

Zie ook: [AANPAK.md](AANPAK.md) (aanpak en routering op hoofdlijnen), [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md)
(alle regels op een rij), [DATACLASSIFICATIE.md](DATACLASSIFICATIE.md) (dataklassen en juridische termen),
[`beleidsmodel/README.md`](../beleidsmodel/README.md) (code en figuren) en
[`beleidsmodel/OVERZICHT_RESULTATEN.md`](../beleidsmodel/OVERZICHT_RESULTATEN.md) (resultaten).

---

## 1. Aanpak

### 1.1 Vraag die het model beantwoordt

*Welke spelregels voor het delen van GPU-capaciteit tussen overheden zorgen ervoor dat chat en kritieke
taken snel blijven, batches hun deadline halen en er weinig extern hoeft te worden ingekocht, zonder dat
iemand op de piek moet investeren?*

### 1.2 Opzet volgens XLRM

Het model volgt het XLRM-raamwerk uit de beleidsanalyse (Lempert e.a., 2003):

| Letter | Betekenis | In het model |
|---|---|---|
| **X** | Externe factoren: wat je niet in de hand hebt | Vier scenario's (§4) en in de EMA-koppeling een bereik van vraag, piek en uitval |
| **L** | Hefbomen: wat het netwerk kan afspreken | Headroom, batchvenster, groottebeleid (§5) |
| **R** | Relaties: hoe het systeem werkt | De routeringsregels van de picker (§3, [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md)) |
| **M** | Metrics: waarop je beoordeelt | Belasting, wachttijd, deadlines, extern, kosten (§6) |

Elke combinatie van hefbomen (4 × 2 × 3 = **24**) draait in elk scenario (**4**): 96 runs van een week.
Daarnaast draait per scenario de referentie **geen delen** (§7).

### 1.3 Simulatietechniek

- **Agent-based model in Mesa 3.** De agenten zijn de **aanbieders** van GPU-capaciteit: vier overheden
  (die ook vragen) en twee externe partijen. Het netwerk (de picker) is het model zelf.
- **Tijdstap: één kwartier** (900 s). Een week is 672 kwartieren, een maand 2.880.
- **Werk is vloeibaar.** Werk wordt uitgedrukt in *referentie-GPU-seconden*. Binnen een kwartier kan een
  stuk werk over meerdere aanbieders worden verdeeld. Er is geen model van geheugen (VRAM), het laden van
  modellen of losse GPU's.
- **Deterministisch.** Eén vaste vraagreeks (seed 20270301); verschillen tussen runs komen alleen door de
  regels. Onzekerheid zit in de scenario's en de EMA-koppeling, niet in toeval binnen een run.
- **Wachttijd binnen een kwartier** wordt geschat met een wachtrijformule (§3.4), omdat het model niet per
  seconde rekent.

### 1.4 Wat wel en niet gesimuleerd is

| Wel | Niet |
|---|---|
| Vraag per kwartier, per organisatie, per categorie, dataklasse en modelklasse | Echte prompts of een echt taalmodel |
| Capaciteit per aanbieder, uitval, piekvraag | Geheugen (VRAM), laadtijd van modellen, batching op de GPU |
| Routering, voorrang, headroom, batchvenster, escalatie | Netwerkstoringen, beveiliging, authenticatie |
| Kosten per GPU-uur, wie betaalt wie | Investeringen, afschrijving, energieprijs per uur |
| Wachttijd als schatting | Wachttijd per individueel verzoek |

---

## 2. Netwerk en capaciteit

| Aanname | Waarde | Bron |
|---|---|---|
| Deelnemers | Ministerie, uitvoeringsorganisatie, provincie, gemeenten (samen) | Challenge (starternetwerk) |
| GPU's en snelheid | Ministerie 6 × 1,0; uitvoering 12 × 1,25; provincie 4 × 1,0; gemeenten 2 × 1,0 = **27 referentie-GPU's** | Fictief (`abm/aanbieders.csv`, starterdata) |
| Modellen per aanbieder | Ministerie en provincie: klein, middel, embedding. Uitvoering: ook groot. Gemeenten: alleen klein en embedding | Fictief (starterdata) |
| Gemeenten | Accepteren geen vertrouwelijke data en geen kritieke taken van anderen | Fictief (starterdata) |
| Externe partijen | Onderzoek-ai: 16 × 1,5, alleen batch, dicht 08–20 uur. Eu-cloud: 32 × 1,25, alles | Fictief (starterdata) |
| Capaciteit is eindig, ook extern | Extern kan vol raken | Teambesluit: anders verdwijnt elk tekort naar buiten en zie je geen effect van regels |
| Rekenkracht is uitwisselbaar | Een referentie-GPU-seconde is overal hetzelfde werk, als het model er draait | Aanname |
| Overdrachtstijd | 0,5 s naar een andere overheid, 1 s naar extern | Aanname (netwerkvertraging) |

---

## 3. Gedrag van het netwerk (relaties)

De volledige regels staan in [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md). Hier alleen de aannames die erin zitten.

### 3.1 Dataklassen en extern

| Aanname | Bron |
|---|---|
| Vier klassen: openbaar, intern, vertrouwelijk, bijzonder | Challenge (starterdata); mapping op AVG-termen in [DATACLASSIFICATIE.md](DATACLASSIFICATIE.md) |
| `bijzonder` blijft altijd bij de eigen organisatie | Challenge |
| **Alleen `openbaar` mag naar externe partijen** | **Teambesluit.** De starterdata staat ook `intern` toe bij onderzoek-ai en eu-cloud. Wij kiezen strenger: intern werk is van de overheid en gaat niet naar een commerciële of onderzoekspartij zonder aparte afspraak |
| De afnemer zet de dataklasse goed | Aanname; het netwerk controleert de inhoud niet |

### 3.2 Voorrang en volgorde

| Aanname | Waarde | Bron |
|---|---|---|
| Categorieën | Kritiek > interactief (chat) > batch | Challenge |
| Daarbinnen | Prioriteit 1–3, dan aankomst (FIFO) | Challenge (veld `priority`) |
| Kritiek mag een lopende batch afbreken | Ja (pre-emption) | Challenge (governance-uitgangspunt) |
| Chat mag een lopende batch niet afbreken | Chat ziet de volle bezetting in de rij | Aanname: afbreken kost tijd en zou batches eindeloos uitstellen |
| Eigen werk eerst, dan andere overheden, dan extern | Andere overheden gesorteerd op laagste bezetting | Teambesluit (eenvoudig en uitlegbaar) |
| Batch pas extern als de deadline in gevaar is | Escalatie (§5.2) | Teambesluit: extern is duurder en minder veilig |

### 3.3 Kosten

| Aanname | Waarde | Bron |
|---|---|---|
| Tarief overheden en onderzoek-ai | € 0,15 vast + € 1,00 operationeel = **€ 1,15 per GPU-uur** (kostprijs) | Fictief (`abm/aanbieders.csv`) |
| Tarief eu-cloud | **€ 4,50 per GPU-uur** | Fictief (starterprijs) |
| Wie betaalt | De vragende organisatie, tegen het tarief van de uitvoerder | Teambesluit (kostprijsverrekening, zie [BESTUUR.md](BESTUUR.md)) |
| Werk dat na de horizon doorloopt | Telt niet mee in de kosten | Modelkeuze |

### 3.4 Wachttijd

De doorlooptijd van een chat- of kritiek verzoek is:

> **rekentijd van één prompt** + **wachten in de rij** + **overdracht** (als het elders draait)
> + **k × 900 − 450 s** (als het k kwartieren doorschuift)

- *Wachten in de rij* is geschat met de M/M/c-benadering van Sakasegawa (1977), met c = aantal GPU's van de
  uitvoerder en de bezetting van dat kwartier. Kritiek telt batch niet mee (het mag een batch afbreken),
  chat wel.
- *Doorschuiven:* een verzoek dat in zijn kwartier niet past, wacht gemiddeld een half kwartier plus de
  volle kwartieren daarna.
- *Niet bediend:* chat of kritiek die aan het eind van de run nog openstaat en al langer wacht dan de norm,
  telt als **te laat**. Dat gebeurt vooral bij **geen delen** (§7): chat van gemeenten op het middelgrote
  model kan dan nergens terecht.

Dit is een **benadering**. Het model weet niet hoe verzoeken binnen een kwartier vallen; de formule geeft
een redelijke orde van grootte, geen exacte wachttijd.

---

## 4. Vraag en scenario's (externe factoren)

### 4.1 De vraag (synthetisch)

De vraag komt uit `beleidsmodel/genereer_vraag.py` en staat in `beleidsmodel/data/vraag.csv.gz`. Alles is
**fictief** maar gekozen om herkenbaar te zijn.

| Aanname | Waarde |
|---|---|
| Periode | 30 dagen vanaf maandag 1 maart 2027; analyses gebruiken de eerste week |
| Chat | Kwartierprofiel van een werkdag (`data/demand/werkdag.csv`, starterdata), ±10% per dag, weekend 20% van een werkdag |
| Grootte van een prompt | Lognormaal, σ = 0,5 (chat) en mediaan 4.000 tokens, σ = 0,6 (batch) |
| Kritiek per werkdag | Ministerie 8, uitvoering 10, provincie 6, gemeenten 6; vooral 07:00–20:00 (85%); weekend een kwart; 5–150 ref-GPU-s per taak |
| Batches per werkdag | Ministerie 3, uitvoering 5, provincie 2, gemeenten 2; ingediend 08:00–16:45 |
| Batchvolume | Samen ongeveer 35–45% van de dagcapaciteit |
| Deadlines | 30% grote opdrachten met deadline over een week, de rest over een dag |
| Opknippen | Batches in stukken van hooguit 1 ref-GPU-uur (zoals een echte batchplanner) |
| Bijzondere kenmerken | Alleen uitvoering heeft `bijzonder` (belastinggegevens); provincie heeft analyse op `groot` (moet naar uitvoering of extern); gemeenten chatten op `middel`, dat ze zelf niet hebben |

### 4.2 Scenario's

| Scenario | Wat er gebeurt | Waarom dit scenario |
|---|---|---|
| **S0 nulmeting** | Gewone week | Ijkpunt |
| **S1 uitval ministerie** | GPU's van het ministerie liggen dinsdag t/m donderdag stil | Challenge: "als een lid uitvalt, werkt de rest door" |
| **S2 aangifte** | Chat van de uitvoeringsorganisatie ×1,5 op werkdagen 08–20 | Herkenbare seizoenspiek bij één organisatie |
| **S3 druk** | Alle vraag ×2 | Stresstest: waar houdt delen op te helpen? |

De factoren (×1,5, ×2, drie dagen) zijn **aannames**. In de EMA-koppeling worden ze gevarieerd: vraagfactor
0,8–1,4, piek 1,0–2,0, uitval 0–4 dagen (40 scenario's × 24 combinaties).

---

## 5. Hefbomen

### 5.1 Headroom (0, 10, 20, 30%)

Elke organisatie houdt dit deel van haar GPU's vrij van batchwerk en van werk voor anderen. Eigen chat en
kritiek mogen het wel gebruiken.

| Waarde | Reden (aanname) |
|---|---|
| 0% | Nulmeting: geen afspraak |
| 10% | Vangt de schommeling binnen een kwartier op |
| 20% | Vangt een chatpiek van ongeveer ×1,25 op |
| 30% | Bovengrens: meer laat te veel capaciteit ongebruikt |

### 5.2 Batchvenster (aan/uit)

| Aanname | Waarde | Bron |
|---|---|---|
| Venster | Doordeweeks 17:00–07:00 en het hele weekend | Aanname (buiten kantooruren) |
| Verdeling | Gelijk over de resterende vensterkwartieren tot de deadline | Modelkeuze |
| Maximum in het venster | 90% van de capaciteit | Aanname: 10% blijft vrij voor nachtelijke kritiek |
| Escalatie | Een batch die per vensterkwartier meer dan **50%** van de eigen capaciteit nodig heeft, mag ook overdag (en als laatste stap extern) | Aanname |

### 5.3 Groottebeleid (3 varianten)

| Variant | Regel |
|---|---|
| geen (FIFO) | Volgorde op aankomst |
| klein eerst | Prompts ≤ 2.000 tokens vóór ≤ 8.000 vóór groter; na een kwartier wachten vervalt het verschil (geen verhongering) |
| klein eerst + kleine batch direct | Ook: batches kleiner dan 2 ref-GPU-uur draaien direct, ook buiten het venster |

De grenzen 2.000 / 8.000 tokens en 2 GPU-uur zijn **aannames**.

---

## 6. Metrics en hoe "beste" wordt gekozen

### 6.1 Normen

| Norm | Waarde | Bron |
|---|---|---|
| Kritiek | Binnen **5 s** | Challenge (governance-document) |
| Chat | Binnen **10 s** | **Teambesluit, voorlopig arbitrair.** Een chat is alleen werkbaar als het antwoord snel komt; langer dan 10 seconden wachten vinden wij te laat. De challenge zegt alleen "vrijwel direct". Het getal moet met gebruikers worden vastgesteld |
| Vol | Een organisatie boven 90% van haar eigen GPU's heeft geen buffer meer | Aanname |

Wachttijden zijn **tokengewogen**: een lang antwoord weegt zwaarder dan een kort.

### 6.2 Totaalscore

De totaalscore is het gemiddelde over acht metrics: P95-belasting, kwartieren > 90%, chat, chat gemeenten,
kritiek, gemiste deadlines, tokens extern en kosten per miljard tokens. Elke metric wordt per scenario
geschaald: +1 = de beste waarde van alle 24 combinaties, 0 = gelijk aan de nulmeting, −1 = de slechtste.

**Alle metrics wegen even zwaar.** Dat is een **aanname**: wij weten niet of een opdrachtgever snelle chat
belangrijker vindt dan lage kosten. In echt gebruik stelt het bestuur (de netwerkraad, zie
[BESTUUR.md](BESTUUR.md)) de gewichten vast. De code maakt dat makkelijk (`SCORE` in `experimenten.py`).

### 6.3 Toelaatbaar

Een combinatie mag alleen "beste" zijn als ze ten opzichte van de nulmeting:

- de chat niet meer dan **0,5 procentpunt** slechter maakt;
- **niet meer** batch-deadlines mist;
- niet meer dan **1 procentpunt** meer tokens extern stuurt.

Deze toleranties zijn **aannames** en houden ruis tegen. Het idee: een regel die de piek verlaagt maar
gebruikers laat wachten of meer naar buiten stuurt, is geen verbetering.

---

## 7. Twee referenties: de nulmeting en geen delen

### 7.1 De nulmeting deelt al

De **nulmeting** is: 0% headroom, geen batchvenster, gewone volgorde (FIFO). Let op: **in de nulmeting
delen de overheden al capaciteit**, alleen zonder spelregels. Werk dat niet bij de eigen organisatie past,
gaat naar de overheid met de meeste vrije ruimte. Batches mogen overdag draaien en mogen de GPU's van
anderen volledig vullen.

Dat is bewust: de hefbomen gaan over *hoe* je deelt, niet *of* je deelt. Daarom vergelijkt de ranglijst
alle combinaties met de nulmeting.

### 7.2 Extra referentie: geen delen (ieder voor zich)

Om te laten zien wat delen zelf oplevert, draait het model ook **zonder samenwerking**
(`Beleid(delen=False)`):

- elke organisatie gebruikt alleen haar eigen GPU's;
- wat de eigen organisatie niet kan, gaat naar extern, maar alleen als de dataklasse dat toestaat
  (`openbaar`) en voor batch alleen als de deadline in gevaar is;
- wat nergens terecht kan, blijft wachten en telt als te laat.

Dit is **geen hefboom** maar een ijkpunt. Het staat in figuren `week_13` en `week_14` en in het dashboard
(sectie "Wat levert delen op?").

### 7.3 Uitkomst (week, gesimuleerd)

| Scenario | Variant | P95-belasting | Kwartieren > 90% | Chat < 10 s | Chat gemeenten | Kritiek < 5 s | Gemiste deadlines | Extern | Kosten |
|---|---|---|---|---|---|---|---|---|---|
| S0 gewone week | geen delen | 97% | 28% | 96,1% | 79,4% | 96,6% | 1 | 0,4% | € 2.137 |
| | nulmeting | 100% | 36% | 95,7% | 81,2% | 98,8% | 0 | 0,0% | € 2.182 |
| | beste (H30, klein eerst) | 76% | 1% | 100,0% | 99,8% | 98,9% | 0 | 0,0% | € 2.193 |
| S1 uitval ministerie | geen delen | 96% | 31% | 84,1% | 79,4% | 88,2% | 5 | 2,1% | € 2.220 |
| | nulmeting | 100% | 42% | 94,7% | 78,2% | 98,0% | 0 | 0,0% | € 2.152 |
| | beste (H10, klein eerst) | 90% | 6% | 99,1% | 98,1% | 98,2% | 0 | 0,0% | € 2.159 |
| S2 aangifte | geen delen | 97% | 31% | 85,3% | 79,4% | 96,6% | 1 | 0,3% | € 2.395 |
| | nulmeting | 100% | 44% | 93,7% | 75,9% | 96,9% | 0 | 0,0% | € 2.472 |
| | beste (H20) | 94% | 9% | 94,4% | 98,3% | 96,9% | 0 | 0,0% | € 2.470 |
| S3 vraag ×2 | geen delen | 100% | 69% | 64,0% | 57,9% | 95,1% | 5 | 2,0% | € 4.330 |
| | nulmeting | 100% | 86% | 62,0% | 57,5% | 93,1% | 8 | 2,0% | € 4.516 |
| | beste (venster, klein eerst) | 100% | 42% | 65,9% | 60,8% | 93,2% | 3 | 2,0% | € 4.005 |

H = headroom. Alle cijfers ook in `beleidsmodel/resultaten/geen_delen_week.csv` en in het dashboard.

**Wat dit laat zien:**

1. **Delen helpt vooral als het misgaat.** Bij uitval (S1) zakt chat zonder delen van 95% naar 84%, kritiek
   van 98% naar 88% en worden 5 deadlines gemist in plaats van 0. Bij de aangiftepiek (S2) zakt chat van 94%
   naar 85%.
2. **Delen zonder regels heeft een prijs.** In een gewone week is de belasting met delen hoger (P95 100% tegen
   97%, vaker > 90% vol), omdat batches van anderen de GPU's opvullen. Chat is in een gewone week ongeveer
   gelijk.
3. **Kleine deelnemers hebben het netwerk nodig.** Zonder delen kan 1 op de 5 chatvragen van gemeenten
   nergens terecht: ze hebben geen middelgroot model en hun interne data mag niet extern.
4. **De spelregels halen het beste uit beide.** De beste combinatie is in alle vier scenario's beter dan
   geen delen op chat, chat gemeenten en deadlines, en vaker onder 90% vol. In een gewone week daalt de
   P95-belasting naar 76% en is chat 100% op tijd.
5. **Bij structureel te weinig capaciteit helpt delen weinig** (S3): dan is er nergens ruimte en is extra
   capaciteit nodig, geen andere verdeling.

---

## 8. Overzicht: welke aannames zijn het gevoeligst?

| Aanname | Invloed op de uitkomst | Hoe te toetsen |
|---|---|---|
| Vraagvolume en verdeling | Groot: bepaalt of er überhaupt schaarste is | Echte logdata van de deelnemers |
| Chatnorm 10 s | Groot voor de chatmetrics; de rangorde van de combinaties blijft naar verwachting gelijk | Gebruikersonderzoek; gevoeligheidsrun met 5 en 20 s |
| Gelijke gewichten in de totaalscore | Bepaalt welke combinatie "beste" heet | Gewichten laten vaststellen door de netwerkraad |
| Alleen openbaar naar extern | Groot voor extern en gemeenten | Juridische toets (zie [DATACLASSIFICATIE.md](DATACLASSIFICATIE.md)) |
| Wachtrijformule | Middel: orde van grootte klopt, precisie niet | Meten op echte inference-servers |
| Escalatiedrempel 50% | Middel voor deadlines | Variëren in EMA |
| Tarieven | Klein voor de rangorde, groot voor de absolute kosten | Echte kostprijzen |
| Werk is vloeibaar, geen VRAM | Model is optimistischer dan de werkelijkheid | Uitbreiding met modelladen en geheugen |

---

## Bronnen

- Lempert, R.J., Popper, S.W. & Bankes, S.C. (2003). *Shaping the Next One Hundred Years: New Methods for
  Quantitative, Long-Term Policy Analysis.* RAND. (XLRM)
- Sakasegawa, H. (1977). An approximation formula L_q ≈ α·ρ^β/(1−ρ). *Annals of the Institute of Statistical
  Mathematics*, 29, 67–75. (wachtrijbenadering)
- Kwakkel, J.H. (2017). The Exploratory Modeling Workbench. *Environmental Modelling & Software*, 96, 239–250.
  (EMA Workbench)
- Mesa: agent-based modeling in Python, versie 3.
