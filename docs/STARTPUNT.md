# Ons startpunt: filosofie en waarom we hiermee begonnen

*Werkdocument van het team, 9 december 2026. Gaat over de startapp op de branch `basis-app`.*

## In één zin

We zijn begonnen met een werkende, controleerbare simulatie van het hele netwerk: gateways, routering, een dag afspelen en verrekening. We hebben de rekenregels van de challenge zelf als motor genomen, zodat we vanaf dag 1 onze keuzes kunnen modelleren, vergelijken en laten zien, in plaats van eerst twee dagen infrastructuur te bouwen.

## Waarom niet vanaf nul

1. **De tijd is kort.** We hebben twee dagen. Een router, een simulator en verrekening zelf schrijven en testen kost die hele tijd, en dan is er nog niets gekozen of uitgelegd.
2. **De motor bestaat en is getest.** De starter-repo van GovTechNL heeft een router, een dagsimulator, verrekening, een marktmechanisme en mock-gateways, met 56 tests. We hebben nagekeken dat onze kopie identiek is aan de basisrepo, en dat onze app alle 12 uitkomsten uit hun scenariotabel (`docs/challenge/docs/scenarios.md`) exact reproduceert.
3. **De motor past bij de jurycriteria.** Routering via expliciete regels, uitleg per besluit, gesimuleerde data die als zodanig is gelabeld, en een verrekening tegen geleverde capaciteit. Dat is wat de minimumeisen M1 tot en met M5 vragen.
4. **Onze waarde zit in de keuzes, niet in het loodgieterswerk.** De jury beoordeelt hoe we prioriteit, verrekening, coördinatie en het juridische voertuig regelen. Daarvoor hebben we een plek nodig waar we die keuzes kunnen uitproberen en tonen.

## De principes van dit startpunt

### 1. Regels, geen AI-beslissingen
Waar een aanvraag heen gaat, wie voorrang krijgt en wie wat betaalt, volgt uit leesbare regels in `data/policy.yaml`, `data/network.yaml` en `config/variants/`. Er beslist geen taalmodel. Dezelfde invoer geeft altijd dezelfde uitkomst. Dat maakt het controleerbaar en verdedigbaar.

### 2. Elk besluit is uit te leggen
De router legt elke stap vast als zin: welke locaties afvielen en waarom, wat de verwachte wachttijd en kosten waren, en welke coördinatieregel de doorslag gaf. In de interface zie je die uitleg bij elke aanvraag. Op de pagina Gateways zie je ook de berichten tussen de organisaties zelf. Dit is het antwoord op de vraag van de jury "waarom ging aanvraag X naar locatie Y?" (S1).

### 3. Keuzes zijn configuratie
Een beleidskeuze, zoals strengere bescherming van de ontvanger of geen commerciële capaciteit, is een klein YAML-bestand in `config/variants/`. Rechtsboven in de interface kies je de variant, en die geldt dan voor alle pagina's. Zo vergelijken we keuzes naast elkaar zonder code te herschrijven, en kunnen ook teamgenoten zonder programmeerervaring meedenken.

### 4. Gedecentraliseerde verantwoordelijkheid is zichtbaar
Elke organisatie heeft een eigen gateway. Intern routeert die voor de eigen gebruikers. Extern controleert hij zijn eigen regels opnieuw en mag hij weigeren, ook als de vrager dacht dat er ruimte was. Data van de klasse "bijzonder" (bijvoorbeeld fiscale gegevens) verlaat de eigen organisatie nooit. Dat sluit aan op de eis uit de brief dat elke eigenaar van data en taak zijn eigen verantwoordelijkheid houdt.

### 5. Eerlijk over wat gesimuleerd is
Alles is fictief: organisaties, GPU's, tarieven, vraag, en de antwoorden van de "modellen". Op elke pagina staat "Gesimuleerd". We doen niet alsof er een live koppeling is (dat is een expliciete valkuil in de jurycriteria).

### 6. De afweging laten zien, niet verstoppen
De basisrepo laat zien dat coördinatie de partners beschermt, maar dat de organisatie met de piek daardoor meer van haar eigen piek draagt. Onze startapp zet naïeve en gecoördineerde routering naast elkaar. Wie een piek draagt is een bestuurlijke keuze, en die moet je kunnen zien voordat je hem maakt.

### 7. Licht en overdraagbaar
Er is geen database en geen cloud. Alles draait lokaal met één commando (`scripts/dev.sh`) en wordt per aanvraag berekend. Code valt onder Apache-2.0 en data onder CC BY 4.0, zodat het als open source in te dienen is.

## Wat van de basisrepo is en wat van ons

| Onderdeel | Herkomst |
|---|---|
| Rekenmotor: router, simulator, verrekening, markt, mock-gateways (`engine/`) | Basisrepo, ongewijzigd behalve bestandspaden, twee reparaties in de gateways en optionele uitbreidingen voor het jaarmodel en de batchplanning, zie [wijzigingen-starter.md](wijzigingen-starter.md) |
| Fictieve data en scenario's (`data/`), LiteLLM-configs (`gateways/`) | Basisrepo, ongewijzigd |
| API om de motor heen (`backend/`) | Eigen werk |
| Interface met zes pagina's (`frontend/`) | Eigen werk |
| Beleidsvarianten (`config/variants/`) | Eigen werk |
| Federatie in de API met berichtenstroom, demo-klok en "status bevriezen" (`backend/app/federation.py`) | Eigen werk, gebouwd op de gateways van de basisrepo zonder hun logica te veranderen |

Dit is dus een **startpunt, geen oplossing**. Alle teams hebben dezelfde basisrepo. Wat ons onderscheidt, moet nog komen.

## Hoe we hierop verder bouwen

1. **Keuzes maken en als variant vastleggen:** aanpak, coördinatie (centraal, federatief of hybride), prioriteit, verrekenmodel.
2. **Eigen logica toevoegen waar varianten tekortschieten.** Voorbeelden: verrekening per token (bonus C2), een marktprijs per kwartier in plaats van een vast tarief, verrekening in natura (capaciteit tegen capaciteit), of een noodmodus waarin de bescherming van de ontvanger tijdelijk wordt versoepeld.
3. **De bestuurlijke laag uitwerken:** juridisch voertuig (convenant, gemeenschappelijke regeling of SLA's), governance en escalatie. Waar het kan, laten we in de interface zien welke regel uit welke afspraak volgt.
4. **Bij elke wijziging zeggen wat we veranderden** ten opzichte van de basisrepo. Die vraagt dat expliciet.

## Wat het startpunt bewust niet is

- **Geen voorspelling.** Het voorspelt geen echte capaciteit of prestaties. De getallen zijn verzonnen en dienen om keuzes te vergelijken.
- **Geen echte AI.** Er draait geen echt model. GreenPT of een ander model aansluiten is een aparte keuze.
- **Geen beveiliging tussen gateways.** Er is geen authenticatie. In een echte federatie hoort daar wederzijdse TLS of een vertrouwensraamwerk bij.
- **Geen echt GPU-gedrag.** Batching, geheugen en opstarttijden ontbreken, en werk dat al in een wachtrij staat wordt niet omgeleid. Dit zijn beperkingen die de basisrepo zelf noemt.
