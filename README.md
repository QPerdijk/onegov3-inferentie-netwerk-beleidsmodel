# Overheid Inferentie Netwerk: teamprototype OneGov #3

Een prototype van een gedeeld inferentienetwerk voor de overheid. Een ministerie, een uitvoeringsorganisatie, een provincie en gemeenten delen AI-rekenkracht. Elke aanvraag gaat via expliciete, uitlegbare regels naar vrije capaciteit en een passend model, zonder dat gevoelige data de eigen organisatie verlaat.

> **Alles in deze repository is gesimuleerd.** De organisaties, locaties, GPU's, tarieven en vraag zijn fictief. Er is geen koppeling met echte organisaties en er draait geen echt taalmodel. Routing, prioriteit en verrekening zijn regels in `data/` en `config/`, geen beslissingen van een AI.

## Opbouw van het prototype

Het prototype bestaat uit drie delen, elk met een eigen rol:

1. **Beleidsmodel** (`beleidsmodel/`): het hoofdmodel. Hiermee hebben we de hefbomen onderzocht (headroom, batchvenster, groottebeleid) over vier scenario's, met de EMA Workbench voor robuustheid. Alle conclusies en presentatiecijfers komen hieruit. Eigen dashboard: `beleidsmodel/dashboard/`.
2. **Routeringsdemo** (`engine/` en `gateways/`, gebaseerd op de starter-repo): laat live zien hoe een verzoek via vier echte HTTP-gateways intern of extern wordt gerouteerd, met uitleg per beslissing (Must 1 en 2). In de interface: Live gateways en Jaarmodel.
3. **Jaarverkenning** (`abm/`): een verkennend jaarmodel per uur dat de interfacepagina's Dashboard, Routering, Organisaties en Berekeningen voedt. Het laat zien wat delen over een heel jaar oplevert en kost.

Hoe de drie samenhangen en welke regels het voorstel volgt: [docs/BESLUITEN.md, B1 en B11](docs/BESLUITEN.md#b1-opbouw-van-het-prototype-drie-delen-met-elk-een-eigen-rol).

Waarom we zo begonnen zijn en welke principes we volgen: [docs/STARTPUNT.md](docs/STARTPUNT.md).

**Kern van het voorstel.** De capaciteit is er, maar op het verkeerde moment: in een gesimuleerde gewone week is de benutting over 24 uur 48% en in kantooruren 94%. Spelregels voor delen (headroom en een batchvenster) halen de piek eraf zonder dat chat trager wordt. Zie [docs/BESLUITEN.md, B12](docs/BESLUITEN.md#b12-wat-de-metrics-wel-en-niet-laten-zien).

**Keuzes en onderbouwing:** [docs/BESLUITEN.md](docs/BESLUITEN.md) zet per keuze op een rij wat we kozen, welk alternatief er was en waar het bewijs staat, ook waar we afwijken van de starter of de brief. Per criterium van de challenge: [docs/TERUGKOPPELING_CHALLENGE.md](docs/TERUGKOPPELING_CHALLENGE.md).

Challenge: [govtechnl/onegov3-inferentie-netwerk](https://github.com/govtechnl/onegov3-inferentie-netwerk) (naslagkopie in `docs/challenge/`).

## Wat zit erin

| Map | Wat |
|---|---|
| `beleidsmodel/` | Beleidsmodel (Mesa + EMA Workbench): welke spelregels verlagen de piek zonder dat chat trager wordt. Bron van alle cijfers in de documenten; dashboard in `beleidsmodel/dashboard/`. Zie [beleidsmodel/README.md](beleidsmodel/README.md). |
| `abm/` | Zelfstandig Mesa-ABM: drie Python-bestanden, README en twee CSV's. Vier overheidsrollen plus onderzoek en commercieel; uurstappen, GPU-seconden en kostendeling. Zie [abm/README.md](abm/README.md). |
| `engine/` | De rekenmotor: router, dagsimulator, verrekening, marktmechanisme en mock-gateways (overgenomen uit de starter-repo, met twee reparaties in de gateways en optionele uitbreidingen voor het jaarmodel en de batchplanning: zie [docs/wijzigingen-starter.md](docs/wijzigingen-starter.md)) |
| `data/` | Het netwerk (`network.yaml`), de regels (`policy.yaml`), scenario's en de vraag per kwartier |
| `config/variants/` | Beleidsvarianten: kleine wijzigingen op de regels om keuzes te vergelijken |
| `backend/` | FastAPI: een API om de motor heen |
| `frontend/` | De interface (React, Vite, TypeScript) |
| `gateways/` | LiteLLM-configuraties per organisatie (uit de starter-repo) |
| `docs/challenge/` | Ongewijzigde kopie van de challenge-repo |

## Nieuw: eerste Mesa-ABM

```bash
bash scripts/abm.sh setup
bash scripts/abm.sh check
bash scripts/abm.sh run --hours 48   # korte vergelijking: alleen lokaal tegenover capaciteit delen
bash scripts/abm.sh run              # dezelfde vergelijking voor een volledig kalenderjaar
```

Dit prototype gebruikt een eigen Python-omgeving (Python 3.12+) en leest uitsluitend `abm/aanbieders.csv`
en `abm/vraag.csv`. De bestaande demonstratiegegevens en jaarfactoren zijn hierin expliciet overgenomen.
De README beschrijft alle CSV-kolommen, hun herkomst en wat later met AI nog onderbouwd moet worden.
De drie hoofdbestanden hebben uitgebreid commentaar. Een kopie van alleen de zes kernbestanden draait
zonder de rest van de repo. Standaard gaat uitvoer onder `abm/results/`.

De tijdstap blijft één uur; werk wordt intern in GPU-seconden berekend. Overheid en onderzoek delen
kosten zonder marge. Commercieel heeft een afzonderlijk fictief factuurtarief, zonder netwerkopslag.
Schema 3 van de uitvoer gebruikt expliciete secondevelden; de CLI gebruikt nu `--data-dir`.
Dezelfde motor voedt de pagina's Dashboard, Routering, Organisaties en Berekeningen van de interface.
Uitleg, bronnen en appkoppeling: [abm/README.md](abm/README.md).

## Interface

De interface heeft twee groepen pagina's, in een donker dashboard-ontwerp. Elke pagina draagt het label "Gesimuleerd".

**Model** (rekent met het ABM in `abm/`, een heel jaar per uur):

- **Dashboard** (startpagina): alles in één oogopslag.
- **Routering:** waar gaat een verzoek heen, en waarom.
- **Organisaties:** wie heeft wat, en onder welke voorwaarden.
- **Berekeningen:** een nieuwe berekening starten of een eerdere kiezen.

**Werkende demo** (rekent met de startermotor in `engine/`):

- **Live gateways:** vier echte HTTP-gateways, één per organisatie. Stuur een aanvraag als applicatie en zie de berichtenstroom: status opvragen, doorsturen naar een partner, en een partner die zelf weigert.
- **Jaarmodel:** een heel jaar (2027) met groei, weekenden, vakanties en pieken rond wettelijke termijnen, en de batchplanning. Aannames in `config/jaar.yaml`, uitleg in [docs/JAARMODEL.md](docs/JAARMODEL.md).

De cijfers in de documenten komen uit het beleidsmodel (`beleidsmodel/`), met een eigen dashboard in `beleidsmodel/dashboard/`. Welk model welke vraag beantwoordt: [docs/BESLUITEN.md, B1](docs/BESLUITEN.md#b1-opbouw-van-het-prototype-drie-delen-met-elk-een-eigen-rol).

Op de pagina's van de werkende demo kies je rechtsboven een beleidsvariant van de starter.


## Installeren

Nodig: Python 3.10 of nieuwer en Node.js 20 of nieuwer.

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt     # installeert ook engine/
cd ../frontend
npm install
```

## Starten

```bash
scripts/dev.sh
```

Open daarna http://localhost:5173. De API draait op http://localhost:8000 (documentatie op `/docs`).

Je kunt de twee ook apart starten:

```bash
cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

## Testen

```bash
cd backend && .venv/bin/pytest          # API en varianten
cd engine && ../backend/.venv/bin/pytest # rekenmotor (regels, simulator, markt, mock-gateways)
```

## Wijzigingen

Wat we veranderden, op volgorde. Wijzigingen aan de code uit de starter-repo staan met reden en bewijs in [docs/wijzigingen-starter.md](docs/wijzigingen-starter.md).

| Datum | Wie | Wat |
|---|---|---|
| 9 dec | Bruce | **Startapp** ([PR #2](https://github.com/daanvanwijk-code/Hackathon-2026-DEC/pull/2)): motor, data en gateways uit de starter-repo, een API, de interface met zes pagina's en vier voorbeeldvarianten. De app reproduceert de resultatentabel in `docs/challenge/docs/scenarios.md` exact. |
| 9 dec | Bruce | **Pagina Gateways** (in PR #2): vier echte HTTP-gateways per variant, berichtenstroom, demo in zes stappen. En [docs/STARTPUNT.md](docs/STARTPUNT.md). |
| 9 dec | Cenker | **Reparatie mock-gateways** ([PR #1](https://github.com/daanvanwijk-code/Hackathon-2026-DEC/pull/1), `engine/inferentienet/gateway.py`). Gateways houden de drukte nu per urgentie bij. Daardoor raakt de solidariteitsreserve voor kritiek werk op (eerst nam een partner op 95% kritiek werk aan tot 295% bezetting) en blijft prioriteit behouden tussen gateways (eerst leek batchwerk bij een partner op kritiek werk). De status van een gateway bevat nu `load_by_tier` en `external_by_tier`; `POST /api/gateways/load` accepteert ook een bezetting per urgentie. Oude gateways en een enkel getal werken nog zoals voorheen. 8 nieuwe tests. |
| 9 dec | Bruce | **Jaarmodel** (`config/jaar.yaml`, `backend/app/year.py`, pagina Jaar): 365 dagen met groei, weekenden, vakanties en pieken rond wettelijke termijnen (aangifte inkomstenbelasting, btw per kwartaal, WOZ, Prinsjesdag). Bij elke piek staat apart wat een publiek feit is en wat een aanname. `simulate.run()` kreeg daarvoor een optioneel argument. Zie [docs/JAARMODEL.md](docs/JAARMODEL.md). |
| 9 dec | Cenker | **Dashboard-ontwerp** (PR #4): donkere stijl voor alle pagina's, zijbalk in groepen, en de nieuwe startpagina Overzicht. Alleen frontend. |
| 9 dec | Bruce | **Batchplanning** (varianten `batchplanning` en `batchplanning-voorrang`): een deadline per batchopdracht in plaats van één norm van 8 uur, een plafond van 5 dagen, doorschuiven naar de volgende dag, en optioneel voorrang als de deadline nadert. Vergelijking met het basisbeleid op de pagina Jaar. Zie [docs/BATCHPLANNING.md](docs/BATCHPLANNING.md). |

Niet veranderd door deze wijzigingen: de rekenregels van de router, de dagsimulator, de verrekening en de markt. De cijfers op de pagina's Scenario en Verrekening zijn dus gelijk aan die van de starter-repo.

## Keuzes modelleren

1. **Een variant maken.** Kopieer een bestand in `config/variants/`, geef het een nieuwe `id` en pas waarden aan. Klik daarna in de interface op ↻ naast de variantkeuze. Het format staat in `config/variants/README.md`.
2. **De basisregels aanpassen.** Bewerk `data/policy.yaml` of `data/network.yaml`. Na een wijziging in het netwerk of het beleid moet je de vraagdata opnieuw genereren:
   ```bash
   cd engine
   ../backend/.venv/bin/python -m inferentienet.demand
   ../backend/.venv/bin/python -m inferentienet.litellm_config
   ```
3. **Nieuwe logica.** De routeringsregels staan in `engine/inferentienet/router.py`, de verrekening in `settlement.py` en het marktmechanisme in `market.py`. Nieuwe API-endpoints komen in `backend/app/main.py`, nieuwe pagina's in `frontend/src/pages/`.

Houd je aan de challenge-regels:

- Beslissingen zijn regels, nooit een taalmodel.
- Label wat gesimuleerd is.
- Geen echte data of credentials in de repo.

## Nog te doen voor de inzending

- [~] Aanpak en keuzes beschrijven (aanpak A/B, coördinatie, verrekening): aanzet in [docs/AANPAK.md](docs/AANPAK.md)
- [~] Juridisch en bestuurlijk voertuig, en een governance-schets: aanzet in [docs/BESTUUR.md](docs/BESTUUR.md) (niet juridisch getoetst)
- [x] Routeringsregels op een rij: [docs/ROUTERINGSREGELS.md](docs/ROUTERINGSREGELS.md)
- [x] Dataklassen en juridische termen: [docs/DATACLASSIFICATIE.md](docs/DATACLASSIFICATIE.md)
- [x] Aannames en aanpak van het beleidsmodel, met bron per aanname: [docs/AANNAMES.md](docs/AANNAMES.md)
- [x] Keuzelogboek met onderbouwing per keuze: [docs/BESLUITEN.md](docs/BESLUITEN.md)
- [x] Terugkoppeling op de challenge, vraag voor vraag: [docs/TERUGKOPPELING_CHALLENGE.md](docs/TERUGKOPPELING_CHALLENGE.md)
- [ ] Repository openbaar maken
- [ ] Pitchdeck (max. 10 slides) en inzending op Alkemio vóór do 10 december 14:00

## Licentie

Code onder Apache-2.0 (`LICENSE`), data, regels en documentatie onder CC BY 4.0 (`LICENSE-DATA`). Gebaseerd op de OneGov #3 starter-repo, zie `NOTICE`.
