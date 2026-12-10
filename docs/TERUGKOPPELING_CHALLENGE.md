# Terugkoppeling op de challenge: vraag voor vraag

> **Gesimuleerd.** Alle organisaties, capaciteit, vraag en tarieven zijn fictief. De cijfers komen uit het
> beleidsmodel (`beleidsmodel/`), één gesimuleerde week (ma 1 t/m zo 7 maart 2027). "Nulmeting" = geen
> headroom, geen batchvenster, gewone volgorde; "beste" = de best scorende hefboomcombinatie per scenario.
> Het juridische deel is een ontwerp, **niet juridisch getoetst**. Alle aannames, met bron, staan in
> [AANNAMES.md](AANNAMES.md).

Dit document loopt de challenge ([`challenge/CHALLENGE.md`](challenge/CHALLENGE.md)) van boven naar
beneden door en geeft per vraag of eis ons antwoord, de onderbouwing uit het model en waar het staat.

**Status:** ✅ beantwoord of voldaan · 🟡 deels · ❌ nog niet

## Scenario's en kerncijfers

| Scenario | Wat er gebeurt | P95-belasting | Kwartieren >90% vol | Chat <10 s | Chat gemeenten <10 s | Gemiste deadlines | Tokens extern |
|---|---|---|---|---|---|---|---|
| S0 gewone week | — | 100 → **76%** | 36 → **1%** | 96 → **100%** | 81 → **99,8%** | 0 → 0 | 0 → 0% |
| S1 uitval ministerie | GPU's ministerie di–do weg | 100 → **90%** | 42 → **6%** | 95 → **99%** | 78 → **98%** | 0 → 0 | 0 → 0% |
| S2 aangifte | chat uitvoering ×1,5 overdag | 100 → **94%** | 44 → **9%** | 94 → 94% | 76 → **98%** | 0 → 0 | 0 → 0% |
| S3 druk | alle vraag ×2 | 100 → 100% | 86 → **42%** | 62 → 66% | 58 → 61% | 8 → **3** | 2 → 2% |

Waarden: nulmeting → beste combinatie. De chatnorm van 10 s is een voorlopige teamkeuze (werkbaarheid van
een chat); de totaalscore weegt alle metrics gelijk (aanname). Zie [AANNAMES.md](AANNAMES.md#6-metrics-en-hoe-beste-wordt-gekozen).

**Let op: de nulmeting deelt al**, alleen zonder spelregels. Om te zien wat delen zelf oplevert, draait het
model ook **zonder samenwerking** (ieder voor zich):

| Scenario | Chat <10 s: geen delen / nulmeting / beste | Chat gemeenten | Kritiek <5 s | Gemiste deadlines | Kwartieren >90% vol |
|---|---|---|---|---|---|
| S0 gewone week | 96 / 96 / **100%** | 79 / 81 / **99,8%** | 97 / 99 / 99% | 1 / 0 / 0 | 28 / 36 / **1%** |
| S1 uitval ministerie | **84** / 95 / 99% | 79 / 78 / **98%** | **88** / 98 / 98% | **5** / 0 / 0 | 31 / 42 / **6%** |
| S2 aangifte | **85** / 94 / 94% | 79 / 76 / **98%** | 97 / 97 / 97% | 1 / 0 / 0 | 31 / 44 / **9%** |
| S3 druk | 64 / 62 / 66% | 58 / 58 / 61% | 95 / 93 / 93% | 5 / 8 / 3 | 69 / 86 / 42% |

Delen zonder regels maakt een gewone week drukker (batches van anderen vullen de GPU's), maar vangt
uitval en pieken op. Met spelregels is het netwerk in elk scenario beter dan ieder voor zich. Meer in
[AANNAMES.md, §7](AANNAMES.md#7-twee-referenties-de-nulmeting-en-geen-delen) en in het dashboard
(sectie "Wat levert delen op?").

Meer in
[`beleidsmodel/OVERZICHT_RESULTATEN.md`](../beleidsmodel/OVERZICHT_RESULTATEN.md) en het
dashboard (`beleidsmodel/dashboard/index.html`).

---

## Deel 1. De zes kernvragen uit de probleemstelling

### 1. Hoe stuur je een AI-verzoek naar de plek die op dat moment vrije capaciteit heeft? ✅

**Antwoord.** Elke organisatie heeft een eigen gateway die elk kwartier haar bezetting per urgentie
publiceert. Een verzoek gaat eerst naar de eigen GPU's. Zijn die vol, dan naar een andere overheid met
ruimte (in het beleidsmodel: de laagste bezetting), en pas daarna naar extern. De ontvangende gateway
toetst zelf opnieuw of ze het verzoek mag en wil aannemen. Er is geen centrale broker.

**Uit het model.** Bij uitval van het ministerie (S1, di–do) vangen de andere overheden het werk op: met
de beste combinatie is 99% van de chat binnen 10 s klaar, zonder gemiste deadlines en met vrijwel geen
externe inkoop (0,02% van de tokens). **Zonder delen** zakt de chat in dat scenario naar 84%, kritiek naar
88% binnen 5 s, en worden 5 batchdeadlines gemist.

**Waar.** `engine/inferentienet/gateway.py`, `router.py`; [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md).

### 2. Hoe kies je per taak de juiste plek en het juiste model, op inhoud, omvang, gevoeligheid en urgentie? ✅

**Antwoord.**
- **Model:** de taak en de omvang bepalen de modelklasse (bijv. samenvatten tot 8.000 tokens → klein,
  daarboven → middel, analyse → groot; `task_models` in `data/policy.yaml`).
- **Gevoeligheid:** de dataklasse bepaalt waar het mag draaien
  ([DATACLASSIFICATIE.md](DATACLASSIFICATIE.md)).
- **Urgentie:** kritiek gaat voor chat, chat voor batch.
- **Plek:** alleen een aanbieder die het model heeft en de dataklasse en urgentie accepteert.

**Uit het model.** Het groottebeleid ("klein eerst") verandert weinig, omdat chat meestal binnen zijn
eigen kwartier klaar is. Het model legt wel twee structurele knelpunten bloot die met routering niet op te
lossen zijn:
- Kritieke meldingen van de provincie hebben het groot-model nodig, dat alleen bij de
  uitvoeringsorganisatie draait. In de aangifteperiode (S2) haalt de provincie daardoor maar 47% binnen 5 s.
- Kritieke vertalingen van gemeenten kosten al ongeveer 9 s rekentijd per prompt; de norm van 5 s is
  daarvoor niet te halen.

### 3. Hoe krijg je inzicht in de GPU-bezetting per locatie, zodat werk uit de achterstand op het juiste moment kan worden ingepland? ✅

**Antwoord.** Net als netbeheerders met congestie: elke gateway publiceert per kwartier haar bezetting
(`/federation/v1/status`), en batchwerk wordt naar de daluren geschoven. Met het **batchvenster** draaien
batches doordeweeks van 17:00 tot 07:00 en in het weekend, verdeeld tot hun deadline. Dreigt een deadline
te worden gemist, dan escaleert de batch en mag hij toch overdag.

**Uit het model.** In een gewone week daalt de P95-belasting van 100% naar 76%, en het aandeel
kwartieren waarin een organisatie meer dan 90% vol zit van 36% naar 1%. Bij dubbele vraag (S3) is het
batchvenster de beste hefboom: het aantal gemiste deadlines gaat van 8 naar 3. Het dashboard laat de
bezetting per organisatie per uur zien.

### 4. Hoe geef je voorrang bij schaarste, en aan wie? ✅

**Antwoord.** Vaste, expliciete volgorde: **kritiek** (bijv. handhaving tijdens een actie, binnen 5 s)
→ **chat** (een medewerker wacht) → **batch** (kan wachten). Kritiek werk mag een lopende batch
onderbreken. **Headroom** houdt een deel van elke organisatie vrij voor haar eigen chat en kritiek werk.
In het marktmechanisme (aanpak B) gaat urgentie altijd voor betalingsbereidheid.

**Uit het model.** Met headroom stijgt de chat van gemeenten, die voor chat volledig van anderen afhangen,
van 81% naar 99,8% binnen 10 s. Zonder delen kan 1 op de 5 chatvragen van gemeenten nergens terecht (79%):
ze hebben zelf geen middelgroot model en hun interne data mag niet extern. Maar bij overbelasting (S3) maakt headroom de chat juist slechter, omdat
organisaties dan minder voor elkaar opvangen. Er is dus geen instelling die altijd de beste is:
headroom 30% wint in een gewone week, het batchvenster zonder headroom bij dubbele vraag.

**Waar.** [BESTUUR.md, toewijzing](BESTUUR.md#2-toewijzing-wie-krijgt-voorrang-m4).

### 5. Hoe verreken je gebruik eerlijk, navolgbaar en controleerbaar, en voorkom je dat dure capaciteit op de piek wordt ingericht? ✅ / 🟡

**Antwoord.**
- **Verrekening tegen kostprijs**, zonder winst. Elke plaatsing elders levert een boeking op (afnemer,
  aanbieder, urgentie, GPU-tijd, tokens). Per maand wordt alleen het netto saldo betaald.
- **Urgentie heeft een prijs** (kritiek ×1,5, chat ×1,0, batch ×0,6), zodat werk dat kan wachten als
  batch wordt aangeboden.
- **Per token** (bonus C2): het GPU-tarief wordt per modelklasse omgerekend naar een prijs per miljoen
  tokens. Ontwerp in [BESTUUR.md](BESTUUR.md#3-verrekening-wat-betaalt-de-gebruiker-wat-krijgt-de-aanbieder-m4-c2).
- **Niet op de piek inrichten:** door te delen en batches te verschuiven hoeft niet elke organisatie voor
  haar eigen piek te kopen.

**Uit het model.** In een gewone week blijft met de beste combinatie in 95% van de kwartieren minstens
24% van de gezamenlijke capaciteit vrij (P95 76%). De kosten blijven rond €2.200 per week en veranderen
nauwelijks door het beleid; externe inkoop is in S0 t/m S2 vrijwel nul. 🟡 Bij dubbele vraag lost geen
beleid het tekort op; hoeveel extra capaciteit dan nodig is, rekent het model nog niet door. Stroom
(energie) zit in de motor als rapportage, niet in de verrekening.

### 6. Hoe zorg je dat gevoelige data, zoals belastinggegevens, nooit de eigen kolom verlaat? ✅

**Antwoord.**
- `bijzonder` (bijzondere persoonsgegevens, fiscale geheimhouding art. 67 AWR) draait **alleen bij de
  eigen organisatie**.
- `vertrouwelijk` (persoonsgegevens) blijft **binnen de overheid**, nooit extern.
- Alleen `openbaar` gaat in het beleidsmodel naar externe partijen.
- Zonder dataklasse wordt een verzoek geweigerd. De ontvangende gateway controleert de dataklasse opnieuw.
- De routering ziet alleen metadata, geen inhoud van de prompt.

**Uit het model.** In geen enkel scenario gaat `bijzonder` of `vertrouwelijk` naar een andere plek dan
toegestaan: het is een harde regel in de code (`Aanbieder.mag()`), geen afweging. **Aanname:** technische
scheiding is genoeg voor art. 67 AWR; dat moet juridisch getoetst worden.

---

## Deel 2. De challengevraag

| Onderdeel | Antwoord | Status |
|---|---|---|
| **Rekenkracht delen op piekmomenten** | Werk dat niet past gaat naar de overheid met ruimte. S1 (uitval) en S2 (aangiftepiek) worden opgevangen zonder gemiste deadlines; zonder delen zakt de chat daar naar 84–85%. | ✅ |
| **Goede mix binnen en buiten de overheid** | Eerst overheid, dan onderzoek-ai (goedkoop, 's nachts, alleen batch), dan eu-cloud. Extern is in S0–S2 vrijwel nul en bij dubbele vraag 2% van de tokens. | ✅ |
| **Per taak een passend model** | Modelklasse uit taak en omvang; een aanbieder komt alleen in aanmerking als ze dat model heeft. | ✅ |
| **Gevoelige data blijft in de eigen organisatie** | Dataklassen als harde regel, zie kernvraag 6. | ✅ |
| **Elke eigenaar blijft verantwoordelijk** | De data- en taakeigenaar zet de dataklasse en blijft verantwoordelijk; een aanbieder mag elk verzoek weigeren; elke organisatie houdt haar eigen GPU's en gateway. | ✅ |
| **Aanpak** | Combinatie: A (gefedereerde gateways) als basis, B (prioriteit en verrekening, optioneel een markt per kwartier) als bestuurlijke laag. | ✅ |

---

## Deel 3. Opleveringen

| Oplevering | Stand | Waar |
|---|---|---|
| Werkend prototype of demo, met label op wat gesimuleerd is | ✅ Motor, vier gateways, interface, beleidsmodel en dashboard; gelabeld als gesimuleerd in README, documenten, dashboard en in de kopbalk van elke pagina van de interface | `engine/`, `frontend/`, `beleidsmodel/`, dashboard (`beleidsmodel/dashboard/index.html`) |
| Regels voor routering, prioriteit en verrekening als leesbare configuratie of code | ✅ | `data/policy.yaml`, `data/network.yaml`, `config/variants/`, `beleidsmodel/model.py`, [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md) |
| Korte toelichting op aanpak, aannames, beperkingen en het juridische instrument | ✅ aanpak en aannames, 🟡 juridisch nog te toetsen | [AANPAK.md](AANPAK.md), [AANNAMES.md](AANNAMES.md), [BESTUUR.md](BESTUUR.md) |
| Broncode open source op GitHub | 🟡 Licenties in orde, **repository nog privé** | `LICENSE`, `LICENSE-DATA` |
| Pitch (3 min) en pitchdeck (max. 10 slides) | Wordt elders gemaakt | — |

---

## Deel 4. Beoordelingscriteria

### Must (alle vijf verplicht)

| # | Eis | Ons antwoord | Status |
|---|---|---|---|
| M1 | Gefedereerde routering, intern én extern, tussen minstens twee rollen; gesimuleerd expliciet | Vier gateways (één per rol) routeren intern en naar elkaar; daarnaast extern naar onderzoek-ai en eu-cloud. Gelabeld als gesimuleerd. | ✅ |
| M2 | Op welke criteria wordt gerouteerd, en welke gegevens zijn nodig van afnemer en aanbieder | Zeven routeringsstappen en een tabel met gegevens van afnemer (dataklasse, urgentie, taak, tokens, deadline) en aanbieder (modellen, acceptatie, bezetting, headroom, eigenschappen, tarief). | ✅ [AANPAK.md](AANPAK.md#routeringscriteria-m2), [ROUTERINGSREGELS.md](ROUTERINGSREGELS.md) |
| M3 | Concreet juridisch of bestuurlijk instrument, en waarom | Convenant onder GDI-governance, met een raamverwerkersovereenkomst (AVG) en SLA's per aanbieder. Geen gemeenschappelijke regeling: vraagt een Koninklijk Besluit voor Rijksdeelname en past niet bij een federatie zonder centrale partij. | ✅ ontwerp, 🟡 niet getoetst. [BESTUUR.md](BESTUUR.md#1-juridisch-en-bestuurlijk-instrument-m3) |
| M4 | Expliciet mechanisme voor toewijzing en verrekening, voor gebruiker en aanbieder | Toewijzing: dataklasse → urgentie → eigen → andere overheid → extern, met headroom en batchvenster. Verrekening: boeking per plaatsing en netto posities draaien in de motor (`settlement.py`, GPU-uren, fictieve tarieven); kostprijs, maandelijks saldo en de variant per token zijn ontwerp. | ✅ [BESTUUR.md](BESTUUR.md), [BESLUITEN.md B8](BESLUITEN.md#b8-verrekening-in-de-motor-per-plaatsing-in-gpu-uren-per-token-als-ontwerp) |
| M5 | Open source (OSI-licentie code, CC BY 4.0 / CC0 documentatie), leesbare uitleg | Apache-2.0 voor code, CC BY 4.0 voor data en documentatie; uitleg in AANPAK.md en AANNAMES.md. **Repository moet nog openbaar.** | 🟡 |

### Should (onderscheidend)

| # | Eis | Ons antwoord | Status |
|---|---|---|---|
| S1 | Configureerbaar en controleerbaar: waarom ging X naar Y? | Elke beslissing geeft uitkomst, gekozen plek en alle kandidaten met reden; regels en varianten zijn configuratie; het beleidsmodel toont het effect per variant. | ✅ |
| S2 | Governanceschets: wie beslist, escalatiepad | Netwerkraad (bestuurlijk), regiegroep (operationeel), data- en taakeigenaar, aanbieder; escalatie in vijf stappen. | ✅ [BESTUUR.md](BESTUUR.md#4-governance-en-escalatie-s2) |
| S3 | Eenvoudig en robuust: nieuw lid met één configuratie; uitval | Nieuw lid = één blok in `network.yaml` + een gateway (voorbeeld in AANPAK.md). Uitval: S1 wordt opgevangen; een gateway die niet antwoordt wordt overgeslagen. Een vijfde lid is nog niet in de demo getest. | 🟡 |

### Should not (valkuilen)

| # | Valkuil | Hoe we die vermijden | Status |
|---|---|---|---|
| X1 | Doen alsof het juridisch kader al bestaat | BESTUUR.md zegt bovenaan dat het kader nog niet bestaat; open vragen voor juristen staan erbij. | ✅ |
| X2 | Alleen techniek of alleen beleid | Werkende motor, gateways en beleidsmodel, plus instrument, governance en verrekening. | ✅ |
| X3 | Toewijzingsmechanisme impliciet laten | Volgorde en limieten staan expliciet in configuratie en in ROUTERINGSREGELS.md. | ✅ |
| X4 | Gesimuleerde koppeling als live presenteren | Documenten, dashboard en elke pagina van de interface (kopbalk, `SimulatedBadge`) dragen het label "Gesimuleerd"; de gateways geven gesimuleerde antwoorden. **Let op in de pitch.** | ✅ |

### Could (bonus)

| # | Bonus | Ons antwoord | Status |
|---|---|---|---|
| C1 | Aansluiting op het European Interoperability Framework | Tabel met de vier lagen (juridisch, organisatorisch, semantisch, technisch). | ✅ [AANPAK.md](AANPAK.md#aansluiting-op-het-european-interoperability-framework-c1) |
| C2 | Verrekenmodel op basis van tokens | Formule en voorbeeld per modelklasse; de motor verrekent nog in GPU-uren. | 🟡 ontwerp |
| C3 | Opschaling naar meer dan vier organisaties | Federatie schaalt per lid; regionale of sectorale hubs; convenant via toetreding, later eventueel een gemeenschappelijke regeling. Nog niet doorgerekend. | 🟡 |

---

## Deel 5. Wat de uitkomsten ons leren

1. **Delen loont vooral als het misgaat.** Vergeleken met ieder voor zich vangt delen uitval (S1) en een
   piek bij één organisatie (S2) op: chat 95 in plaats van 84%, geen gemiste deadlines in plaats van 5.
   Kleine deelnemers zoals gemeenten kunnen zonder netwerk een deel van hun werk helemaal niet doen.
2. **Delen zonder regels heeft een prijs.** In een gewone week maakt ongeregeld delen de GPU's voller
   (P95 100% tegen 97%) omdat batches van anderen overdag binnenkomen. De spelregels lossen dat op: de piek
   komt door batches overdag, en headroom of het batchvenster haalt die eraf zonder dat chat trager wordt.
3. **Geen instelling is altijd de beste.** Headroom helpt in een gewone week, het batchvenster bij
   drukte. De netwerkraad moet de instelling dus per periode kunnen kiezen.
4. **Beleid lost een echt tekort niet op.** Bij dubbele vraag blijft de piek 100%; dan is extra
   capaciteit of externe inkoop nodig.
5. **De uitvoeringsorganisatie draagt het netwerk.** Zij heeft 15 van de 27 referentie-GPU's en het enige
   groot-model; afspraken met haar zijn het belangrijkst.
6. **Sommige knelpunten zijn inhoudelijk.** Het groot-model voor kritiek werk van de provincie en de norm
   voor kritieke vertalingen van gemeenten vragen een besluit, geen routeringsregel.

## Deel 6. Wat er nog moet gebeuren

| Actie | Voor | Wie |
|---|---|---|
| Repository openbaar maken | M5 | Eigenaar van de repository |
| Juridische toets van het instrument en de dataklassen | M3, X1 | Team met de juristen op de hackathon |
| Vijfde lid in de demo laten aansluiten | S3, C3 | Team |
| Verrekening per token in de motor | C2 | Team |
| Extra capaciteit als hefboom in het beleidsmodel (bij vraag ×2) | Kernvraag 5 | Team |
| Chatnorm (nu 10 s, voorlopig) toetsen met gebruikers | Metrics | Team met gebruikers |
| Gewichten van de totaalscore laten vaststellen (nu gelijk) | Keuze van de beste combinatie | Netwerkraad (in het ontwerp) |
| Pitch en pitchdeck | Oplevering | Elders in het team |

Alle beperkingen van het model staan in
[`beleidsmodel/OVERZICHT_RESULTATEN.md`](../beleidsmodel/OVERZICHT_RESULTATEN.md#beperkingen) en
[AANPAK.md](AANPAK.md#aannames-en-beperkingen); alle aannames met bron in [AANNAMES.md](AANNAMES.md).
