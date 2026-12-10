# Dataclassificatie: de dataklassen in het model en de juridische termen

> **Geen juridisch advies.** Dit is de indeling die het team gebruikt in het prototype, met de juridische
> begrippen waar ze op aansluiten. Laat de koppeling toetsen door een jurist of privacy-officer. Het model
> zelf is **gesimuleerd**: er gaan geen echte gegevens door.

De dataklasse is de belangrijkste routeringsregel: ze bepaalt **waar een verzoek heen mag**. De afnemer
geeft haar bij elk verzoek mee (header `X-Data-Class`); zonder dataklasse wordt een verzoek geweigerd. Zie
[ROUTERINGSREGELS.md](ROUTERINGSREGELS.md) voor de rest van de regels.

## Overzicht

| Dataklasse in het model | Wat valt eronder | Juridische term (AVG / UAVG en verder) | Mag naar |
|---|---|---|---|
| `openbaar` | Informatie die iedereen mag zien | **Geen persoonsgegevens**, of persoonsgegevens die bewust openbaar zijn gemaakt | Eigen organisatie, andere overheid, onderzoek-ai, eu-cloud |
| `intern` | Werkinformatie die niet naar buiten mag | **Geen persoonsgegevens**; wel vertrouwelijke bedrijfs- of beleidsinformatie | Eigen organisatie, andere overheid (in het beleidsmodel niet extern: besluit) |
| `vertrouwelijk` | Persoonsgegevens en vertrouwelijke dossiers | **Persoonsgegevens** (art. 4 AVG) **en gevoelige persoonsgegevens**: BSN (alleen gebruiken als een wet dat toestaat, UAVG), strafrechtelijke gegevens (art. 10 AVG), financiële gegevens, inloggegevens, locatiegegevens | Eigen organisatie en andere overheden, nooit extern |
| `bijzonder` | Gegevens die de eigen organisatie nooit verlaten | **Bijzondere persoonsgegevens** (art. 9 AVG) en gegevens onder **fiscale geheimhouding** (art. 67 AWR) | Alleen de eigen organisatie |

In de motor (`data/policy.yaml`) mag `intern`, en ook `openbaar`, naar een commerciële aanbieder als die
EU-jurisdictie, zero data retention en (voor `intern`) geen training biedt. Het beleidsmodel is strenger:
daar gaat alleen `openbaar` extern.

## Hoe de juridische indeling op de vier dataklassen past

Een indeling die juridisch klopt en in de praktijk werkt, heeft vijf labels. Het model heeft er vier: de
twee soorten "gewone" persoonsgegevens vallen samen in `vertrouwelijk`.

| Label (juridisch werkbaar schema) | Wat valt eronder | Dataklasse in het model |
|---|---|---|
| Openbaar | Informatie die iedereen mag zien, zonder persoonsgegevens (of met gegevens die bewust gepubliceerd zijn) | `openbaar` |
| Intern | Informatie die niet naar buiten mag, maar zonder persoonsgegevens | `intern` |
| Persoonsgegevens | Gewone persoonsgegevens (art. 4 AVG) | `vertrouwelijk` |
| Gevoelige persoonsgegevens | BSN, financiële gegevens, strafrechtelijke gegevens, inloggegevens, locatiegegevens | `vertrouwelijk` |
| Bijzondere persoonsgegevens | De categorieën uit art. 9 AVG | `bijzonder` |

## De juridische begrippen

### Persoonsgegevens (art. 4 AVG)

Alle informatie over een herkenbare persoon. Denk aan naam, adres, e-mail, telefoonnummer, IP-adres, foto
of klantnummer. De AVG geldt voor iedereen, dus voor overheden en ook voor bedrijven.

### Bijzondere persoonsgegevens (art. 9 AVG)

Een vaste, gesloten lijst. Verwerken is in principe verboden, behalve als er een uitzondering geldt:

- ras of etnische afkomst
- politieke opvattingen
- religie of levensovertuiging
- lidmaatschap van een vakbond
- genetische gegevens
- biometrische gegevens om iemand te identificeren
- gezondheid
- seksueel gedrag of seksuele gerichtheid

### Strafrechtelijke gegevens (art. 10 AVG)

Gegevens over strafrechtelijke veroordelingen en strafbare feiten. Geen bijzondere persoonsgegevens in de
zin van art. 9, maar wel met een eigen, streng regime. In het model: `vertrouwelijk`.

### BSN (UAVG)

Het burgerservicenummer mag je alleen gebruiken als een wet dat toestaat (Uitvoeringswet AVG). In het
model: `vertrouwelijk`.

### Fiscale geheimhouding (art. 67 AWR)

Geen AVG-categorie, maar een geheimhoudingsplicht voor gegevens die de Belastingdienst krijgt bij de
uitvoering van de belastingwet. Die geldt ook voor gegevens van bedrijven. In het model: `bijzonder`,
zodat deze gegevens de eigen organisatie nooit verlaten.

## Keuzes en open punten

1. **Vier klassen in plaats van vijf.** Gewone en gevoelige persoonsgegevens mogen in het model allebei
   alleen binnen de overheid draaien. Een aparte klasse voor gevoelig voegt daarom nu geen andere
   routeringsregel toe. Moeten gevoelige persoonsgegevens strenger (bijvoorbeeld alleen eigen
   organisatie), dan is een vijfde klasse nodig. **Te bespreken met de juristen.**
2. **Strafrechtelijke gegevens en BSN** staan in `vertrouwelijk`, niet in `bijzonder`. Dat volgt het
   schema hierboven. Een strengere keuze is ze in `bijzonder` te zetten.
3. **De afnemer kiest de dataklasse.** Het netwerk controleert de inhoud niet. De data- en taakeigenaar
   blijft verantwoordelijk voor de juiste klasse (zie [BESTUUR.md](BESTUUR.md)).
4. **Voorstel: bij twijfel de strengste klasse.** Een verzoek met gegevens uit meerdere klassen krijgt de strengste.
5. **Nog niet gekoppeld aan BIO2 en BBN-niveaus.** Dat is een volgende stap.
