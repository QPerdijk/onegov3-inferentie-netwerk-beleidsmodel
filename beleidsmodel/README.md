# Beleidsmodel LLM-picker: gedeelde GPU-capaciteit tussen overheden

> **GESIMULEERD.** Organisaties, capaciteit, vraag, tokens en tarieven zijn fictief (afgeleid van de
> starterdata en `abm/aanbieders.csv`). Het model zegt niets over wat juridisch is toegestaan.

Doel: **piekbelasting op de eigen GPU-capaciteit verlagen** door werk uit te smeren over de tijd (avond,
nacht, weekend) en over organisaties met minder bezetting, met zo min mogelijk externe routering, zonder
dat chat (interactief) of kritiek werk trager wordt.

## Starten

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python genereer_vraag.py        # (alleen nodig na aanpassen van de generator)
.venv/bin/python experimenten.py          # 4 scenario's x 24 hefboomcombinaties, een week (--maand: ook een maand)
.venv/bin/python ema_koppeling.py         # EMA Workbench: 40 onzekerheidsscenario's x 24 beleidsopties
.venv/bin/python draai.py --scenario S2 --headroom 0.2 --batchvenster aan --grootte 2   # de knoppen
```

| Bestand | Inhoud |
|---|---|
| `model.py` | Mesa-model: zes aanbieders (vier overheden, onderzoek-ai, eu-cloud), regels van de picker, metrics, kosten |
| `genereer_vraag.py` | Maakt `data/vraag.csv.gz`: 30 dagen vraag per kwartier |
| `experimenten.py` | Alle combinaties draaien en de figuren maken |
| `ema_koppeling.py` | Koppeling met de [EMA Workbench](https://emaworkbench.readthedocs.io/) |
| `draai.py` | Eén run met zelfgekozen hefboomwaarden naast de nulmeting |
| `dashboard_data.py` | Maakt `dashboard/kpi.json`, `org.json` en `tijd.json` voor het online dashboard; `dashboard/index.html` en `app.js` zijn de pagina |
| `vergelijk_starter.py` | Vergelijking met de startermotor (`engine/`) |

## XLRM

| | In het model |
|---|---|
| **X** externe factoren | Vraagfactor, piek bij de uitvoeringsorganisatie, uitval ministerie, extra GPU's, extra modellen. In EMA: `vraagfactor` 0,8-1,4, `piek_uitvoering` 1,0-2,0 (daarboven haalt geen beleid de normen, zie S3), `uitval_dagen` 0-4 |
| **L** hefbomen | **Headroom** (0/10/20/30%), **batchvenster** (aan/uit), **groottebeleid** (geen / klein eerst / klein eerst + kleine batch direct) |
| **R** relaties | De regels van de picker in `InferentieNetwerk.step()` |
| **M** metrics | Zie onder |

## Aanbieders (zoals `abm/aanbieders.csv`)

| Aanbieder | GPU's x snelheid | Modellen | Data | Categorie | Tarief per GPU-uur |
|---|---|---|---|---|---|
| ministerie | 6 x 1,0 | klein, middel, embedding | openbaar, intern, vertrouwelijk | alle | 0,15 + 1,00 |
| uitvoering | 12 x 1,25 | klein, middel, **groot**, embedding | openbaar, intern, vertrouwelijk | alle | 0,15 + 1,00 |
| provincie | 4 x 1,0 | klein, middel, embedding | openbaar, intern, vertrouwelijk | alle | 0,15 + 1,00 |
| gemeenten | 2 x 1,0 | klein, embedding (**geen middel**) | openbaar, intern | interactief, batch | 0,15 + 1,00 |
| onderzoek-ai | 16 x 1,5 | klein, middel, groot | openbaar (spec: ook intern) | alleen batch, niet 08-20 uur | 0,15 + 1,00 |
| eu-cloud | 32 x 1,25 | alle | openbaar (spec: ook intern) | alle | 4,50 |

Werk van de eigen organisatie mag altijd op de eigen GPU's als het model er is (ook `bijzonder`).
`bijzonder` verlaat de eigen organisatie nooit. Externe partijen krijgen alleen `openbaar` (besluit: strenger
dan de spec). Tarieven zijn demo-aannames uit de CSV.

## Hefbomen

- **Headroom (0, 10, 20, 30%)**: batchwerk en werk dat een organisatie voor ánderen uitvoert vullen
  hooguit (1 - headroom) van de capaciteit. Eigen chat en kritiek mogen 100% gebruiken. 0% = nulmeting;
  10% vangt de normale schommeling binnen een kwartier op; 20% dekt een chatpiek van ongeveer x1,25; 30%
  is de bovengrens waarboven de nachtcapaciteit voor batches te klein wordt.
- **Batchvenster**: batches alleen doordeweeks 17:00-07:00 en in het weekend, gelijk verdeeld over de
  resterende vensterkwartieren tot de deadline, hooguit 90% van de capaciteit.
- **Groottebeleid**: binnen categorie en prioriteit gaan kleine prompts (≤2.000 tokens) voor middel
  (≤8.000) en groot. Wat al een kwartier wacht verliest die achterstand (geen verhongering). Variant 2:
  kleine batchopdrachten (<2 ref-GPU-uur) draaien direct, ook buiten het venster, binnen de headroom.
- **Wachttijdgrens, routeringsdrempel, egoïsme, uitleenplafond**: niet in het model (zie eerdere notitie).

## Regels (R)

1. Volgorde: categorie (kritiek, interactief, batch), prioriteit 1-3, (groottebeleid) grootteklasse, aankomst.
2. Chat wordt direct verwerkt en wordt alleen door kritiek ingehaald.
3. Headroom, batchvenster en groottebeleid zoals hierboven.
4. **Deadline-escalatie** per batchopdracht: als de opdracht per vensterkwartier >50% van de eigen
   capaciteit nodig zou hebben, mag hij ook overdag (en extern als hij openbaar is).
5. **Pre-emption:** kritiek gaat voor; een batch die stilvalt wordt gelogd.
6. **Spreiding:** eigen organisatie, dan de overheid met de laagste bezetting die model, dataklasse en
   categorie aanbiedt, dan onderzoek-ai, dan eu-cloud.
7. **Uitval:** capaciteit valt weg; het werk volgt de regels hierboven.
8. **Kosten:** de vrager betaalt per GPU-uur van de uitvoerder.

## Scenario's (X)

| Scenario | Wat |
|---|---|
| S0 nulmeting | Gewone vraag |
| S1 uitval ministerie | Ministerie zonder capaciteit: di-do (week) of de hele tweede week (maand) |
| S2 aangifte | Chat uitvoeringsorganisatie x1,5 op werkdagen 08-20 (aangifteperiode) |
| S3 druk | Alle vraag x2 |

## Figuren (`figuren/`, horizon een week)

Begin bij **`OVERZICHT_RESULTATEN.md`** (alle resultaten met uitleg, grafieken uit het dashboard), daarna **`OVERZICHT.md`** en **`week_00_OVERZICHT.png`**.

| Nr | Figuur | Vraag die hij beantwoordt |
|---|---|---|
| 00 | OVERZICHT | Per scenario: kerncijfers nulmeting → beste, belasting over de week, per organisatie |
| 01 | Tijdreeks nulmeting vs beste | Hoe verschuift het werk over de dag? |
| 02 | Bezetting per organisatie | Hoe vol zitten de eigen GPU's van elke organisatie? |
| 03 | Belasting per organisatie per scenario | Gemiddelde, P95, piek en kwartieren >90% per organisatie |
| 04 | Ranglijst hefbomen | Welke combinatie presteert het best in welk scenario? |
| 05 | Metrics per organisatie | Elke metric, één lijn per organisatie, over alle 24 combinaties |
| 06 | Scorekaart | Alle netwerkmetrics t.o.v. de nulmeting |
| 07-11 | Duurkromme, afweging, wachttijd, kalender, per dag | Piek, trade-offs, verdelingen |
| 12 | Kosten per organisatie | Wie betaalt wat, bij wie |
| 13-14 | Geen delen | Referentie zonder samenwerking (ieder voor zich) naast nulmeting en beste: gestapeld gebruik en kerncijfers |
| 15 | Drie varianten per scenario | Onder elkaar: geen delen, delen zonder regels (nulmeting), delen met regels (beste), met kerncijfers |

**Beste combinatie** = hoogste totaalscore: gemiddelde geschaalde verbetering t.o.v. de nulmeting over
P95-belasting, kwartieren >90%, chat, chat gemeenten, kritiek, deadlines, extern en kosten (gelijk gewicht,
aanname), onder de voorwaarde dat chat, deadlines en extern niet slechter worden dan de nulmeting.

**Nulmeting en geen delen.** De nulmeting deelt al capaciteit, maar zonder regels. De referentie
`Beleid(delen=False)` laat zien wat er gebeurt zonder samenwerking: werk blijft bij de eigen organisatie
of gaat (alleen openbare data) naar extern. Chat of kritiek die aan het eind van de run nog openstaat en
langer wacht dan de norm, telt als te laat. Alle aannames met bron: [`docs/AANNAMES.md`](../docs/AANNAMES.md).

## Data (`data/vraag.csv.gz`)

30 dagen (ma 1 t/m di 30 maart 2027), per kwartier. Kolommen: `date, slot, time, workload_id, org, tier,
data_class, priority, deadline, task, model_class, batch_id, job_ref_gpu_seconds, requests, tokens_in,
tokens_out, ref_gpu_seconds, description`.

- Interactief: kwartierprofiel uit `data/demand/werkdag.csv`, ±10% per dag, weekend 20%, prompt-grootte
  lognormaal gespreid (σ = 0,5).
- Kritiek en batch: per organisatie een eigen mix zoals `abm/vraag.csv`. Uitvoering: alleen intern,
  vertrouwelijk en bijzonder, geen zoekvraag. Provincie: analyse op `groot` (moet naar uitvoering of extern).
  Gemeenten: chat op `middel`, dat ze zelf niet hebben.
- Batch: opdrachten (`batch_id`) opgeknipt in stukken van hooguit 1 ref-GPU-uur; deadline klein 1 dag,
  groot 1 week. Tokens per verzoek lognormaal per opdracht (mediaan 4.000, σ = 0,6).

## Metrics (M)

Volume in **tokens**, belasting in **% van de nominale GPU-capaciteit van de vier overheden**.

| Metric | Definitie |
|---|---|
| P95- en piekbelasting | 95e percentiel en maximum van de kwartierbelasting |
| Org-kwartieren >90% vol | Aandeel kwartieren waarin een organisatie geen 10% headroom meer had |
| Chat binnen 10 s, kritiek binnen 5 s | Tokengewogen aandeel binnen de norm (ook per organisatie) |
| Gemiste batch-deadlines | Opdrachten (niet stukken) die te laat of nog open zijn |
| Max. achterstand chat + kritiek | Grootste onverwerkte chat/kritiek na een kwartier, in ref-GPU-uur (onhaalbaarheid) |
| Aandeel extern / eu-cloud | Tokens bij onderzoek-ai en eu-cloud |
| Kosten (totaal, extern, per organisatie, per mld tokens) | GPU-uren x tarief van de uitvoerder |
| Benutting | Gemiddeld GPU-gebruik van de overheden (24/7 en kantooruren) |

Doorlooptijd van een verzoek: rekentijd van één prompt + wachten in de rij (M/M/c-benadering van
Sakasegawa bij de bezetting van dat kwartier) + overdracht (0,5 s andere overheid, 1 s extern) +
k x 900 - 450 s als het k kwartieren doorschuift.

## Beperkingen

- Werk is vloeibaar: een stuk kan binnen een kwartier over meerdere aanbieders verdeeld worden. Geen VRAM
  of laadtijden.
- Kosten tellen alleen uitgevoerd werk; uitgesteld werk na de horizon telt niet mee. Vergelijk daarom ook
  "kosten per mld tokens".
- Op een week lopen grote batches (deadline 1 week) deels door na het einde.
