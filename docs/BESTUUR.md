# Bestuur, juridisch instrument, toewijzing en verrekening

> **Aanzet, niet juridisch getoetst.** Dit is een ontwerp van het team, geen advies van juristen en geen
> bestaand kader. Het juridische en bestuurlijke kader voor dit netwerk **bestaat nog niet** (zie X1).
> Alle organisaties, tarieven en cijfers zijn fictief. Basis: de juridische verkenning in
> [`challenge/docs/legal-context.md`](challenge/docs/legal-context.md).

Dit document dekt eisen M3 (instrument), M4 (toewijzing en verrekening), S2 (governance en escalatie) en
bonus C2 (verrekening per token). De technische aanpak staat in [AANPAK.md](AANPAK.md).

## In het kort

| Vraag | Ons voorstel |
|---|---|
| Welk instrument? | Een **convenant** onder de bestaande GDI-governance, met als bijlagen een **raamverwerkersovereenkomst** (AVG) en per aanbieder een **dienstverleningsovereenkomst (SLA)**. Geen gemeenschappelijke regeling in deze fase. |
| Wie krijgt voorrang? | Eerst wat mag (dataklasse), dan wat dringend is (kritiek > chat > batch), dan de eigen organisatie, dan een andere overheid, en pas daarna extern. Publieke prioriteit gaat voor betalingsbereidheid. |
| Hoe wordt verrekend? | Tegen kostprijs, zonder winst: de afnemer betaalt de aanbieder per gebruikte GPU-tijd of per token, per maand verrekend als netto saldo. Externe kosten worden zonder opslag doorbelast. |
| Wie beslist? | Een netwerkraad (bestuurlijk) en een regiegroep (operationeel). Elke data- en taakeigenaar blijft zelf verantwoordelijk. |

## 1. Juridisch en bestuurlijk instrument (M3)

### Voorstel: convenant met twee bijlagen

| Laag | Instrument | Wat het regelt | Waarom |
|---|---|---|---|
| 1. Samenwerking | **Convenant "Overheid Inferentie Netwerk"** tussen ministerie, uitvoeringsorganisatie, provincie en gemeenten (via VNG), ondergebracht in de GDI-governance | Doel, deelnemers, de regelset (`data/policy.yaml` als bijlage), verrekenprincipe, governance, escalatie, toe- en uittreden | Ons ontwerp is een **federatie van gelijke gateways** zonder centrale partij. Daar past een afspraak tussen gelijken. Een convenant kan snel, het Rijk kan meedoen zonder Koninklijk Besluit, en het sluit aan op bestaande GDI-overleggen. |
| 2. Gegevensverwerking | **Raamverwerkersovereenkomst** onder het convenant | Per verzoek is de aanvragende organisatie verwerkingsverantwoordelijke en de uitvoerende organisatie verwerker. Eén raamafspraak voor de hele federatie, in plaats van een overeenkomst per paar. | Een verzoek met `vertrouwelijk` draait soms bij een ander lid. Dat moet onder de AVG geregeld zijn. Eén raamafspraak schaalt naar nieuwe leden. |
| 3. Levering | **Dienstverleningsovereenkomst (SLA)** per aanbieder; voor externe partijen een gewoon contract | Capaciteit, beschikbaarheid, headroom, tarief (kostprijs), wat de aanbieder accepteert (dataklassen, urgentie). Extern ook EU-jurisdictie, zero data retention en geen training op data. | De regels in `network.yaml` (`accepts_from_others`, `properties`, tarief) worden zo afdwingbaar. Tussen overheden kan dit vallen onder de uitzondering voor publiek-publieke samenwerking (art. 2.24c Aanbestedingswet); externe partijen worden gewoon ingekocht. |

### Waarom (nu) geen gemeenschappelijke regeling

- **Rijksdeelname vraagt een Koninklijk Besluit** en een nieuw openbaar lichaam. Dat is zwaar voor een
  netwerk dat vooral bestaande capaciteit deelt.
- Ons ontwerp heeft **geen centrale uitvoerder** nodig: elke organisatie houdt haar eigen GPU's en gateway.
- Een gemeenschappelijke regeling (of een nieuwe kaderregeling, zoals de challenge noemt) wordt pas logisch
  bij opschaling met **gezamenlijke inkoop of een gezamenlijk beheerd rekencentrum**. Zie
  [AANPAK.md, opschaling](AANPAK.md#opschaling-naar-meer-dan-vier-organisaties-c3).

### Hoe het ontwerp de juridische vragen raakt

| Ontwerpkeuze | Juridische vraag | Onze aanname |
|---|---|---|
| `bijzonder` (bijv. fiscaal geheim) verlaat de eigen organisatie nooit | Is technische scheiding genoeg voor art. 67 AWR? | Ja: de data gaat niet naar een ander, dus het delen van rekenkracht raakt de geheimhoudingsplicht niet. **Toetsen.** |
| `vertrouwelijk` mag binnen de federatie draaien | Wie is verantwoordelijke en wie verwerker? | Aanvrager = verantwoordelijke, uitvoerder = verwerker, via de raamverwerkersovereenkomst. **Toetsen.** |
| Leden betalen elkaar voor capaciteit | Is dat een overheidsopdracht? | Kostprijs zonder winst, binnen publiek-publieke samenwerking (art. 2.24c Aw, art. 25h Wet Markt en Overheid). **Toetsen.** |
| Openbare en interne data mag naar een EU-cloud (zo in de startermotor; het beleidsmodel stuurt voorlopig alleen `openbaar` extern, zie [BESLUITEN.md B3](BESLUITEN.md#b3-externe-partijen-krijgen-in-het-beleidsmodel-alleen-openbaar)) | Welke contracteisen? | EU-jurisdictie, zero data retention, geen training; vastgelegd in het inkoopcontract. |
| Elke routeringsbeslissing wordt gelogd en uitgelegd | Bewaartermijn, transparantie, gebruik bij geschil | Logs zonder inhoud van prompts; bewaartermijn vast te leggen in het convenant. |
| Gedeelde AI-infrastructuur | AI Act en BIO2 | Elke aanbieder blijft verantwoordelijk voor de beveiliging van haar eigen locatie (BIO2); het netwerk voegt geen nieuw AI-systeem toe, alleen routering. **Toetsen.** |

### Open vragen voor de juristen

1. Is een convenant onder GDI bindend genoeg voor verrekening tussen Rijk, provincie en gemeenten?
2. Volstaat één raamverwerkersovereenkomst voor alle paren, of is per paar iets nodig?
3. Valt verrekening tegen kostprijs onder de publiek-publieke uitzondering, ook als de verdeling scheef is
   (één lid levert structureel meer)?
4. Is technische scheiding voldoende voor `bijzonder`, of is een aparte wettelijke basis nodig (vgl. Wgs)?

## 2. Toewijzing: wie krijgt voorrang (M4)

De toewijzing is **expliciet en vastgelegd in configuratie**, niet in een AI-model. Regels in
`data/policy.yaml` en `data/network.yaml`, code in `engine/inferentienet/router.py`; het effect van de
hefbomen is doorgerekend in het beleidsmodel (`beleidsmodel/`).

**Volgorde per verzoek**

1. **Wat mag?** Harde uitsluitingen: de dataklasse bepaalt welke relaties zijn toegestaan
   (`bijzonder` alleen eigen, `vertrouwelijk` alleen overheid, `intern` en `openbaar` ook extern met EU-eisen).
   De aanbieder moet het model hebben en de dataklasse en urgentie accepteren.
2. **Wat is dringend?** Kritiek (prioriteit 1, binnen 5 s) gaat voor chat (2) en chat voor batch (3).
   Kritiek werk mag een lopende batch onderbreken.
3. **Waar?** Eerst de eigen organisatie. Is die te druk, dan de snelste (kritiek, chat) of goedkoopste
   (batch) toegestane locatie bij een andere overheid, dan onderzoek-ai, en als laatste een commerciële
   EU-aanbieder. (Het beleidsmodel kiest bij een andere overheid voor de locatie met de meeste vrije ruimte.)
4. **Bescherming van de ontvanger:** een aanbieder neemt werk van anderen alleen aan tot een vaste
   bezetting (85% in de motor) of tot haar headroom. Haar eigen kritieke werk en chat gaan altijd voor.
5. **Spreiden in de tijd:** met het batchvenster draaien batches 's avonds en in het weekend, tenzij een
   deadline in gevaar komt.
6. **Geen plek?** Dan wacht het verzoek (`defer_when_no_capacity`), of het gaat naar extern als de
   dataklasse dat toestaat.

**Optie: marktmechanisme (aanpak B, `engine/inferentienet/market.py`).** Per kwartier bieden leden vrije
capaciteit aan en vragen anderen capaciteit, met een maximumprijs. Matching gaat **eerst op urgentie,
dan pas op prijs**, zodat publieke prioriteit altijd voor betalingsbereidheid gaat. Dit is een
uitbreiding voor schaarste; in de basis werken we met vaste kostprijstarieven.

**Uitkomst in het beleidsmodel (gesimuleerd):** in een gewone week brengt headroom 30% met "klein eerst"
de P95-belasting van 100% naar 76% en stijgt chat binnen 10 s van 96% naar 100%. Zie
[`beleidsmodel/OVERZICHT_RESULTATEN.md`](../beleidsmodel/OVERZICHT_RESULTATEN.md).

## 3. Verrekening: wat betaalt de gebruiker, wat krijgt de aanbieder (M4, C2)

### Principe

- **Kostprijs, geen winst.** Overheden rekenen elkaar alleen de werkelijke kosten (afschrijving en
  exploitatie per GPU-uur). Dat past bij publiek-publieke samenwerking.
- **Wie gebruikt, betaalt.** Elke plaatsing buiten de eigen organisatie levert een boeking op: afnemer,
  aanbieder, locatie, urgentie, GPU-tijd en tokens (`engine/inferentienet/settlement.py`).
- **Urgentie heeft een prijs.** De motor vermenigvuldigt het tarief met een factor per urgentie:
  kritiek ×1,5, chat ×1,0, batch ×0,6 (`policy.yaml`). Zo is er een prikkel om werk dat kan wachten als
  batch aan te bieden.
- **Maandelijks netto verrekenen.** Per organisatie: geleverd aan anderen min afgenomen van anderen. Alleen
  het saldo wordt betaald. Wie structureel meer levert, krijgt geld; wie leunt op anderen, betaalt.
- **Extern zonder opslag.** Kosten van onderzoek-ai of een commerciële aanbieder worden één op één
  doorbelast aan de organisatie waarvoor het werk was.

### Verrekening per token (C2)

Gebruikers denken in tokens, aanbieders in GPU-uren. We rekenen het GPU-tarief om naar een tokenprijs per
modelklasse:

```
prijs per 1 mln tokens = tarief per GPU-uur × (GPU-seconden per 1.000 tokens × 1.000) / 3.600 × urgentiefactor
```

Voorbeeld met fictieve waarden uit `abm/aanbieders.csv` en het beleidsmodel (tarief €1,15 per GPU-uur,
middel-model 0,06 GPU-s per 1.000 invoertokens en 0,6 GPU-s per 1.000 uitvoertokens):

| Middel-model, urgentie chat | GPU-seconden per 1 mln tokens | Prijs per 1 mln tokens (fictief) |
|---|---|---|
| Invoertokens | 60 | €0,02 |
| Uitvoertokens | 600 | €0,19 |

Voordelen: de afnemer ziet vooraf wat een taak kost, en de aanbieder krijgt haar kostprijs terug, ongeacht
welk model draait. De tarieven per modelklasse worden jaarlijks vastgesteld door de netwerkraad.

### Wat ontbreekt nog

- De tokenverrekening staat als ontwerp hier; de motor verrekent nu in GPU-uren.
- Wie het saldo int en uitbetaalt (een van de leden als penvoerder, of via de bestaande
  rijksbrede verrekening) moet in het convenant worden geregeld.

## 4. Governance en escalatie (S2)

### Rollen

| Rol | Wie | Beslist over |
|---|---|---|
| **Data- en taakeigenaar** | Elke organisatie zelf | Welke dataklasse een verzoek heeft, en of een taak het netwerk in mag. Blijft verantwoordelijk voor zijn data, ook als een ander rekent. |
| **Aanbieder** | Elke organisatie met GPU's | Wat ze accepteert (dataklassen, urgentie, maximaal aandeel voor anderen) en haar eigen headroom. Mag een verzoek altijd weigeren. |
| **Regiegroep** (operationeel) | Een technisch beheerder per lid | Beheer van de gedeelde regelset en configuratie, monitoring, logboek, wijzigingsvoorstellen. Wijzigingen gaan via een versie in de repository (pull request), met een toelichting. |
| **Netwerkraad** (bestuurlijk) | Een bestuurder per lid, onder de GDI-governance | Toetreding van nieuwe leden, tarieven, wijzigingen in prioriteitsregels, jaarlijkse evaluatie, geschillen. |

### Escalatiepad bij een conflict

1. **Uitleg uit het logboek.** Elke routeringsbeslissing heeft een uitleg ("waarom ging verzoek X naar
   locatie Y"). De meeste vragen zijn hiermee beantwoord.
2. **Operationeel overleg** tussen de beheerders van de betrokken leden, binnen één werkdag.
3. **Regiegroep**: als het om een regel gaat, stelt de regiegroep een wijziging voor of een tijdelijke
   uitzondering (bijv. een noodmodus waarin de bescherming van de ontvanger wordt versoepeld).
4. **Netwerkraad**: bij een geschil over verrekening of prioriteit dat de regiegroep niet oplost.
5. **Geschillenregeling uit het convenant**, bijvoorbeeld bemiddeling via de GDI-governance.

**Altijd geldt:** kritiek werk gaat voor, en een lid kan bij een incident zijn capaciteit direct
terugtrekken. De rest van het netwerk werkt dan door (zie scenario S1 in het beleidsmodel).
