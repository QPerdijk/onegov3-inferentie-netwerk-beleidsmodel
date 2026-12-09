# Zelfstandige ABM-versie van het Overheid Inferentie Netwerk

**GESIMULEERD.** Dit model voert geen echte AI-verzoeken uit. Organisaties, vraag, prestaties en kosten
zijn fictieve demonstratiegegevens. Kalenderdagen zijn controleerbaar; vraaggroei en piekhoogten zijn
verzonnen aannames. Het model bepaalt niet wat juridisch is toegestaan.

## De volledige map

```text
abm/
  agents.py          # Organisaties en Item: eigenschappen, aanbod en acceptatie
  model.py           # CSV lezen, router, uurstappen, voortgang, kosten en metrics
  model_run.py       # Starten, scenario's vergelijken en uitvoer opslaan
  README.md          # Werking, bronnen, aannames en het contract voor nieuwe AI-data
  aanbieders.csv     # Capaciteit, modellen, voorwaarden en kostcomponenten
  vraag.csv          # Dagelijkse werkbundels en expliciete dagfactoren
```

Deze zes bestanden zijn voldoende om het model te kopiëren en elders te draaien. Er wordt tijdens de
run geen YAML, bestand in `data/`, backend of startermotor ingelezen. Tests en hulpscripts staan buiten
deze map. De geïnstalleerde `.venv/` en gegenereerde `results/` zijn lokale hulpmappen, geen brondata.

## Starten

Nodig: Python 3.12+ en Mesa 3.5.2. Mesa installeert zijn eigen afhankelijkheden, waaronder pandas.
Vanuit deze map:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install mesa==3.5.2
.venv/bin/python model_run.py --hours 48 --mode compare
.venv/bin/python model_run.py --mode compare
```

Vanuit de teamrepo kan ook:

```bash
bash scripts/abm.sh setup
bash scripts/abm.sh check
bash scripts/abm.sh calendar-check
bash scripts/abm.sh run --hours 48
```

De laatste controle vergelijkt de opgeslagen dagfactoren met het eerdere jaarmodel. Alleen die
extra vergelijking vereist de bestaande backend-omgeving. De gewone ABM-run heeft die niet nodig.

Opties: `--data-dir <map-met-de-twee-CSV's>`, `--hours 48`, `--seed 123`, `--max-share 0.25`,
`--out <nieuwe-uitvoermap>`, `--mode local|federation|sharing|compare`. Standaard gaat uitvoer naar een
unieke map onder `abm/results/`. Bestaande uitvoermappen worden geweigerd. `--max-share` past alleen
het overheidsdeelplafond aan in de bevroren uitvoerkopie, nooit de oorspronkelijke data.

## Wat is de herkomst?

De drie Python-bestanden zijn door Codex geschreven op verzoek van Bruce en het team. Het is geen
kopie van de startermotor. De headers en docstrings benoemen de inspiratie en de nieuwe keuzes.

| Onderdeel | Wie bepaalde dit of waar komt het vandaan? |
|---|---|
| Python/Mesa, drie hoofdbestanden, parent class, vier overheidsrollen | Opdracht van Bruce/team in dit gesprek |
| Onderzoeksinstanties en commerciële aanbieders | Toegevoegd op expliciet verzoek van Bruce |
| Eén uur per stap, één jaar, verzoekgrootte en deelplafonds | Opdracht van Bruce/team; de uurstap is expliciet behouden |
| Geen winstprikkel bij overheid/onderzoek | Bruce vroeg schaarsteopslag en winstgerichte invulling te verwijderen |
| Commerciële factuur apart als externe inkoop | Mijn voorstel toen Bruce vroeg wat realistisch is; fictief contracttarief, geen opslag door het netwerk |
| Organisaties, GPU-aantallen, snelheid, modellen, energie, beschikbaarheid, acceptatie | Starter [`data/network.yaml`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/data/network.yaml) |
| Rekenwerk uit input/outputtokens | Idee/formule uit starter [`tooling/inferentienet/model.py`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/tooling/inferentienet/model.py), `Model.ref_gpu_seconds`; coëfficiënten uit network.yaml |
| Dataklassen, commerciële waarborgen, prioriteitsvolgorde en taak/modelkeuze | Starter [`data/policy.yaml`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/data/policy.yaml), `data_classes`, `tiers`, `task_models`; harde filters ook in [`router.py`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/tooling/inferentienet/router.py) |
| Dagelijkse bundels met aantallen en tokens | Starter [`data/demand/werkdag.csv`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/data/demand/werkdag.csv); toelichting in [`data/demand/README.md`](https://github.com/govtechnl/onegov3-inferentie-netwerk/blob/c81608d/data/demand/README.md) |
| Jaarfactoren: groei, vakanties en pieken | Eerder door mij gebouwd op Bruce's verzoek: teamrepo `config/jaar.yaml` en `backend/app/year.py`, functie `day_plan`. Geen onderdeel van de oorspronkelijke starter |
| Batchdeadlines | Eerdere teamvariant `config/variants/batchplanning.yaml`, gebouwd op Bruce's verzoek; ingevuld als `max_delay_s` in vraag.csv |
| Eigenbescherming 0.75 en demo-kosten 0.15 vast + 1.00 variabel | Door mij bedachte eerdere demo-aannames; niet door het team gemeten of als echte kostprijs vastgesteld. In CSV expliciet als aanname gelabeld |
| Aanbodformule, huidige lokale-eerst-router en boekhouding | Mijn implementatie. Geen optimale oplossing bewezen. Datagrenzen en kostendeling zijn expliciet; beperkingen hieronder |
| `mesa.Agent`, `mesa.Model`, `DataCollector` | Externe [Mesa-library](https://mesa.readthedocs.io/v3.5.2/), geen door ons geschreven frameworkcode |
| Invoerkopieën, SHA-256, streaming CSV/JSON en tests | Door mij geschreven om uitvoering en controle reproduceerbaar te maken |

De starterlinks verwijzen naar de eerder overgenomen snapshot `c81608d`, niet naar onbekende nieuwe
upstreamwijzigingen. In `docs/challenge/` staat de oorspronkelijke naslagkopie. De Nederlandse
`resources/OneGov3_Challenge_Brief_Overheid_Inferentie_Netwerk.pdf` is leidend; criteria staan in
`docs/challenge/docs/judging-criteria.md`. De documenten verplichten onze eigen demo-kostprijzen niet.

## CSV 1: aanbieders.csv

**Eén regel per aanbieder/modelcombinatie.** Een aanbieder met vier modellen heeft dus vier regels.
De gedeelde locatievelden moeten gelijk zijn. De code telt de GPU-capaciteit maar eenmaal per
`provider_id`; verschillende modelregels creëren geen extra GPU's.

| Kolommen | Inhoud en eenheid |
|---|---|
| `provider_id`, `name` | Uniek organisatie-ID en leesbare naam |
| `role` | `gemeente`, `ministerie`, `uitvoeringsorganisatie`, `provincie`, `onderzoek` of `commercieel` |
| `kind` | `overheid`, `onderzoek` of `commercieel`; moet overeenkomen met de rol |
| `gpus`, `speed_factor` | GPU-aantal en snelheid tegenover een referentie-GPU; snelheid moet positief zijn |
| `model_id`, `model_class` | Beschikbaar model en zijn klasse, bijvoorbeeld `nl-klein-8b` / `klein` |
| `gpu_s_per_1k_in`, `gpu_s_per_1k_out` | Referentie-GPU-seconden per 1.000 input-/outputtokens. Dezelfde modelklasse heeft overal dezelfde referentiekosten |
| `max_share` | Maximale fractie van de beschikbare compute voor alle andere organisaties samen, van 0 tot 1 |
| `own_protection` | Fractie van de eigen openstaande vraag die het aanbod verlaagt, van 0 tot 1; huidige 0.75 is mijn aanname |
| `fixed_eur_per_gpu_hour` | Aangenomen vaste kosten per beschikbare echte GPU-uur, overheid/onderzoek |
| `operating_eur_per_gpu_hour` | Aangenomen variabele kosten per gebruikte echte GPU-uur, overheid/onderzoek |
| `external_tariff_eur_per_gpu_hour` | Opgegeven factuurtarief, uitsluitend verplicht voor commercieel; publieke verrekening gebruikt dit veld niet |
| `kwh_per_gpu_hour` | Energie per gebruikte echte GPU-uur, voor rapportage |
| `accepts_data_classes`, `accepts_urgencies` | Toegestane waarden, gescheiden door puntkomma's |
| `properties` | Waarborgen, gescheiden door puntkomma's, bijvoorbeeld `eu_jurisdiction;no_training;zdr` |
| `window_start_h`, `window_end_h`, `window_share` | Eén dagelijks afwijkend beschikbaarheidsvenster en beschikbare fractie. Alle drie leeg betekent de hele dag beschikbaar |
| `source`, `fact`, `assumption` | Herkomst, gecontroleerd feit en verzonnen/schatting. `source` en ten minste één van de laatste twee zijn verplicht |

Voor commercieel zijn de interne vaste/variabele kosten leeg: die kennen we niet en verzinnen we
niet. De voorbeeldprijzen en prestaties van de starter zijn eveneens fictief. Een uurtarief is een
factuureenheid; de berekening rekent de gebruikte GPU-seconden proportioneel naar die eenheid om.

De huidige onderzoeksaanbieder accepteert alleen batch en heeft van 08:00 tot 20:00 geen beschikbaar
inference-aanbod. Dat komt uit de fictieve starterdata, niet uit informatie over een echte instelling.

## CSV 2: vraag.csv

Er zijn **twee duidelijk benoemde recordtypen in hetzelfde bestand**. Daardoor blijven zowel de
basisvraag als het hele jaarverloop expliciete invoer, zonder extra verborgen configuratiebestanden.

### `record_type=workload`: dagelijkse basisbundel

| Kolommen | Inhoud |
|---|---|
| `id` | Uniek bundel-ID in het dagelijkse profiel |
| `organisation` | ID van de overheidsorganisatie die deze bundel aanmaakt |
| `urgency`, `priority` | `kritiek`/1, `interactief`/2 of `batch`/3. Hogere betalingsbereidheid geeft geen voorrang |
| `data_class` | `openbaar`, `intern`, `vertrouwelijk` of `bijzonder` |
| `task`, `model_class` | Soort werk en vereiste modelklasse. De CSV maakt de modelkeuze expliciet |
| `hour` | Aankomstuur 0 tot en met 23 |
| `requests` | Aantal verzoeken in deze bundel, niet het aantal items |
| `tokens_in`, `tokens_out` | Totale tokens van alle verzoeken in de bundel, geen waarden per verzoek |
| `max_delay_s` | Toegestane extra vertraging na het einde van het aankomstuur; seconden, niet uren |
| `description` | Optionele uitleg van de taak/batch |
| `source`, `fact`, `assumption` | Herkomst en onderscheid tussen feit en aanname |

`date` en `factor` zijn bij dit recordtype leeg. Iedere dag wordt dit profiel herhaald met de
bijbehorende dagfactor. Eén CSV-bundel wordt één Item. De voorbeelddata bewaren de oorspronkelijke
kwartierbundels als afzonderlijke regels met hetzelfde uur, zodat aantallen en tokenafronding uit het
eerdere jaarmodel behouden blijven. Nieuwe AI-data mogen echte uurbundels gebruiken; pas dan de
interpretatie van aantallen items aan, niet de totale aantallen verzoeken of tokens.

### `record_type=day_factor`: kalenderfactor

Vul `id`, `date` (`YYYY-MM-DD`), `organisation`, `urgency`, `factor` en de herkomstvelden in. Alle
workload-specifieke velden blijven leeg. Er is **één factor per dag, afnemer en urgentie** nodig, ook
wanneer die factor gewoon 1 is. Ontbrekende dagen worden geweigerd, niet stilzwijgend aangevuld.

De 4.380 voorbeeldfactoren (365 × 4 organisaties × 3 urgenties) zijn vooraf berekend met het eerdere
jaarmodel. De CSV bevat het resultaat; de ABM-code berekent geen extra verborgen pieken of vakanties.
Het jaar wordt uit deze datums afgeleid. Een volgend jaar, ook een schrikkeljaar, vraagt een volledige
nieuwe factorreeks. `description` kan het betreffende evenement noemen.

De CSV heeft één vaste header voor beide recordtypen. Voor irrelevante velden staat een lege cel,
niet de tekst `None`, `null` of een verzonnen nul. Bewaar CSV als UTF-8 met komma's als scheidingsteken.

## Wat moet de later met AI gemaakte data nog invullen of onderbouwen?

| Nog nodig | Waar moet het in de CSV komen? | Huidige status |
|---|---|---|
| Omvang en tijdprofiel van de vraag per organisatie, urgentie, taak en dataclass | `vraag.csv`, workload-regels: aantallen en tokens per uur | Volledig fictieve startervraag |
| Realistische input-/outputlengte per verzoek | De bundeltotalen `tokens_in/out` gedeeld door `requests` moeten plausibel zijn | Voorbeelden uit de starter; geen gemeten verzoeken |
| Seizoensgroei, weekenden en pieken, met reden voor de omvang | `vraag.csv`, day_factor-regels; onderbouwing in `source`/`assumption` | Eerdere verzonnen jaarfactoren |
| GPU-capaciteit en modelspecifieke doorvoer | `aanbieders.csv`, GPU's, snelheid, modelklassen en tokenkosten | Fictieve referentieprestaties; geen echte hardwarebenchmark |
| Afschrijving/vaste kosten en energie/beheer per gebruikte GPU-uur | Vaste/variabele kostkolommen voor overheid en onderzoek | 0.15/1.00 zijn door mij gekozen demo-getallen, geen vastgesteld kostmodel |
| Tarief en contracteenheid van externe inkoop | Commerciële tariefkolom; bron noemt aanbieder/model/eenheid | 4.50 uit de starter is fictief. Een echte token-API vraagt een andere factuurfunctie |
| Bereidheid om capaciteit te delen en bescherming van eigen werk | `max_share`, `own_protection`, beschikbaarheidsvenster | Deelplafonden uit starter; 0.75 eigenbescherming door mij bedacht |
| Welke taken kunnen wachten en hoeveel? | `max_delay_s` per workload | Eerdere batchaannames; geen directe juridische termijn voor compute |

AI kan synthetische data maken, maar levert daarmee geen gemeten praktijkdata. Noem schattingen
`assumption`; zet alleen gecontroleerde openbare feiten met bron in `fact`. Geen echte verzoeken,
persoonsgegevens, interne capaciteitscijfers of credentials opnemen. De code controleert het formaat,
niet de waarheid van een bron. GPU-geheugen, laden van modellen en individuele aankomsttijden ontbreken
nog in het model; extra CSV-kolommen laten die aspecten niet vanzelf meerekenen.

## Tijd, verzoekgrootte en kostendeling

Een stap is **één uur**: 8.760 stappen in 2027. Intern zijn werkbudget en resterend werk GPU-seconden.

```text
capaciteit_per_uur = GPU's × speed_factor × beschikbaarheidsaandeel × 3600
werk = tokens_in / 1000 × gpu_s_per_1k_in + tokens_out / 1000 × gpu_s_per_1k_out
echte_GPU_seconden = referentiewerk / speed_factor
```

Een grote batch telt dus naar aantal en tokenomvang mee, ook wanneer het één Item is. Het label batch
is urgentie, geen willekeurige groottefactor. De simulator schat uitvoeringstijden binnen het uur uit
het verwerkte werk en de snelheid. Alle aankomsten gelden als aan het uurbegin: dit is geen bewijs van
werkelijke responstijden van individuele gebruikers. Normen worden als extra vertraging na het uur
geïnterpreteerd, voortbouwend op de vensterbenadering van de starter.

Overheid en onderzoek rekenen uitsluitend kosten toe aan werkelijk uitgevoerd werk:

```text
vergoeding = echte_GPU_seconden / 3600 × (vaste_kosten_per_GPU_uur + variabele_kosten_per_GPU_uur)
```

De vaste kosten van ongebruikte capaciteit blijven bij de aanbieder. Daardoor kan een publieke of
onderzoeksaanbieder niet meer vergoed krijgen dan de eigen gemodelleerde kosten. Er zijn geen
schaarsteopslagen, machtskortingen, prijsbodems, kooplimieten of urgentieprijsfactoren. Urgentie bepaalt
wel de behandelvolgorde. Het commerciële contracttarief telt als externe factuur, zonder opslag door
ons netwerk; de interne winst van dat bedrijf is onbekend en wordt niet gemodelleerd.

De toestemmingsfilters zijn hard. Vertrouwelijk kan volgens de vereenvoudigde challengeclassificatie
alleen binnen de overheidsfederatie; bijzonder blijft bij de eigenaar. Commercieel moet de vereiste
EU-, bewaartermijn- en trainingswaarborgen hebben. De bestaande lokale-eerst-router kiest daarna de
laagste toegestane kosten. **Verwachte afronding/deadlines sturen die keuze nog onvoldoende: dit blijft
een aparte, bevestigde to-do.** Grote bundels blijven vanaf eerste uitvoering bij één aanbieder.

## Resultaten en aansluiting voor Cenker

Gebruik een eigen appbranch vanaf `origin/codex/abm-eerste-versie`. Een backend kan deze CLI als losse
job starten met een uniek uitvoerpad. Wacht op exitcode 0 voordat de app de run als geslaagd toont.

`compare` voert drie scenario's met dezelfde CSV-vraag uit: `local` (alleen eigen organisatie),
`federation` (delen tussen overheden) en `sharing` (ook onderzoek/commercieel). Dit laat zien welk effect
van extra modeltoegang of externe inkoop komt. Het bewijst geen superioriteit tegenover de starter.

| Bestand per scenario | Inhoud |
|---|---|
| `summary.json` | Schema **3**, instellingen, organisatiecijfers en totalen |
| `hours.csv`, `organisations-hourly.csv` | Uurstanden en capaciteit/werk per organisatie |
| `slots.csv`, `organisations-slots.csv` | Stapstanden. Omdat een stap nu één uur is, dezelfde tijdresolutie |
| `items.csv.gz` | Ieder afgerond/geweigerd/eind-open item eenmaal, inclusief tokens, werk, tijden en kosten |
| `routes.csv.gz` | Toewijzing, providerrelatie, verrekengrondslag en reden |
| `flows.csv`, `settlement.csv`, `groups.csv` | Herkomst/bestemming, geldstromen en uitsplitsingen |

Tijd- en werkvelden hebben nu expliciet `_s` of `_ref_gpu_seconds` in hun naam. Schema 1 van de
gepushte eerste versie gebruikte nog GPU-uren; Cenker moet de schema-3-velden gebruiken, niet alleen
labels veranderen. De CLI-optie is nu `--data-dir`, niet `--config`. Inputkopieën bevatten de twee CSV's
en bronhashes. Uur-/eindstanden zijn geen individuele eventtrace.

`federation_eur` bevat alleen onderlinge overheidstransfers, `research_eur` en `commercial_eur` de
externe inkoop. `public_cost_eur` = eigen resourcekosten van overheden + externe inkoop. Interne
betalingen worden niet dubbel als netwerkkosten geteld. De interne kostprijs van commercieel is `null`.
Wachttijdgemiddelden gelden alleen voor afgeronde verzoeken; open/geweigerd werk staat apart.

Alleen gebeurtenistabellen met regels krijgen een CSV. Afwezig bestand betekent daar een lege tabel.
De JSON bevat altijd de bijbehorende lijsten. `comparison.json` staat boven de scenariomappen.

## Herhaalbare controles en historische omzetting

Tests staan in `tests/test_abm.py` buiten de zelfstandige map. Ze controleren onder meer dat de zes
kernbestanden op zichzelf draaien, modelregels geen extra GPU's creëren, bronnen en kalenderfactoren
niet ontbreken, datagrenzen blijven gelden en publieke kosten zonder marge worden verrekend.

De meegeleverde CSV's zijn eenmalig gemaakt met `scripts/export-abm-inputs.py`. Dat script leest de
oude bestanden om de herkomst reproduceerbaar te maken; het is geen runtime-afhankelijkheid:

```bash
backend/.venv/bin/python scripts/export-abm-inputs.py --out results/abm/nieuwe-invoer-export
```

Het overschrijft geen bestaande CSV's. Vervang later dus bewust beide bestanden in deze map door de
nieuwe AI-dataset en controleer die met `bash scripts/abm.sh check` en een korte CLI-run. Een oude
historische run opnieuw uitvoeren vereist ook de bijbehorende codeversie. Juridisch vehikel,
governance, gatewaydemonstratie en pitch blijven aparte teamtaken.
