# Beleidsmodel LLM-picker: gedeelde GPU-capaciteit tussen overheden

> **GESIMULEERD.** Organisaties, capaciteit, vraag en tokens zijn fictief (afgeleid van de starterdata).
> Het model zegt niets over wat juridisch is toegestaan. Alle getallen zijn aannames tenzij anders vermeld.

Doel van het model: **piekbelasting op de eigen GPU-capaciteit verlagen** door werk uit te smeren over de
tijd (avond, nacht, weekend) en over organisaties met minder bezetting, met zo min mogelijk externe routering.

## Starten

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python genereer_vraag.py        # (alleen nodig na aanpassen van de generator)
.venv/bin/python experimenten.py          # alle scenario's x hefbomen, week + maand -> figuren/ en resultaten/
.venv/bin/python ema_koppeling.py         # EMA Workbench: 60 onzekerheidsscenario's x 8 beleidsopties
.venv/bin/python draai.py --scenario S2 --plafond 0.7 --batchvenster aan --horizon week   # de knoppen
```

| Bestand | Inhoud |
|---|---|
| `model.py` | Het Mesa-model: agents (vier overheden + externe markt), regels van de picker, metrics |
| `genereer_vraag.py` | Maakt `data/vraag.csv.gz`: 30 dagen vraag per kwartier |
| `experimenten.py` | Alle combinaties draaien en de figuren maken |
| `ema_koppeling.py` | Koppeling met de [EMA Workbench](https://emaworkbench.readthedocs.io/) |
| `draai.py` | Eén run met zelfgekozen hefboomwaarden naast de nulmeting |

## XLRM

| | In het model |
|---|---|
| **X** externe factoren | Vraag (factor op alle verzoeken), piek bij één organisatie, uitval van capaciteit. In EMA als onzekerheidsruimte: `vraagfactor` 0,8-2,0, `piek_uitvoering` 1,0-2,5, `uitval_dagen` 0-4 |
| **L** hefbomen | **Capaciteitsplafond** (100/80/70/50%) en **batchvenster** (aan/uit) |
| **R** relaties | De regels van de picker in `InferentieNetwerk.step()` (hieronder) |
| **M** metrics | Piek t.o.v. gemiddelde, piekbelasting, doorlooptijd kritiek en interactief, gemiste batch-deadlines, aandeel tokens extern, benutting eigen capaciteit (+ aandeel tokens bij een andere overheid) |

### Hefbomen

- **Capaciteitsplafond (afnameplafond):** niet-kritiek werk mag per organisatie hooguit dit deel van de
  capaciteit gebruiken, eigen of geleend. De rest blijft vrij voor kritiek werk, zodat een organisatie
  zeker is van eigen capaciteit. Kritiek mag 100% gebruiken.
- **Batchvenster:** uit = batches draaien direct (naïef). Aan = batches draaien alleen doordeweeks
  17:00-07:00 en in het weekend, gelijk verdeeld over de resterende vensterkwartieren tot de deadline, en
  hooguit 90% van de capaciteit (de overige 10% blijft vrij voor kritiek en interactief).
- **Wachttijdgrens: verwijderd.** Redenen: (1) de grenzen voor kritiek (0-2) en interactief (1-5 min)
  vallen binnen één tijdstap van 15 minuten en zijn dus niet van elkaar te onderscheiden; (2) de grens
  verschuift alleen de volgorde *binnen* een categorie (P3 naar P2), niet de totale belasting, en raakt
  dus het doel (piek) niet; (3) het risico dat batches blijven liggen wordt al afgedekt door de
  deadline-escalatie. Terugzetten is eenvoudig als jullie hem toch willen tonen.
- **Routeringsdrempel en egoïsme:** op verzoek voorlopig buiten het model.

### Nulmeting (eigen inschatting)

Plafond 100%, batchvenster uit. Delen tussen de vier overheden staat aan (eigen organisatie eerst,
daarna de overheid met de laagste bezetting). Openbare overloop van kritiek en interactief werk gaat naar
de externe markt. Batches draaien zo snel mogelijk.

### Regels (R)

1. Volgorde: categorie (kritiek, interactief, batch), binnen de categorie prioriteit 1-3, dan aankomst,
   dan het kleinste werk (kortste `ref_gpu_seconds`).
2. Capaciteitsplafond, zie hierboven.
3. Batchvenster, zie hierboven.
4. **Deadline-escalatie:** een batch die per vensterkwartier meer dan 50% van de eigen capaciteit nodig
   zou hebben om de deadline te halen (of geen vensterkwartieren meer heeft), mag ook overdag draaien,
   onder kritiek en interactief. De 50% is een aanname (`--escalatie` in `draai.py`).
5. **Pre-emption:** kritiek gaat altijd voor. Valt een lopende batch daardoor stil, dan wordt dat gelogd
   (tijd, batch, organisatie, oorzaak). Aanname: hervatten vanaf checkpoint, dus geen werk opnieuw.
6. **Spreiding:** past werk niet bij de eigen organisatie, dan gaat het naar de overheid met de laagste
   bezetting in dat kwartier.
7. **Overflow:** alleen **openbare** data mag naar de externe markt (één actor, onbeperkte capaciteit).
   Persoonsgegevens (intern, vertrouwelijk, bijzonder) blijven binnen het netwerk van overheden. Batch
   gaat alleen extern als de deadline in gevaar is (geëscaleerd).
8. **Uitval:** de capaciteit van de organisatie valt weg; haar werk volgt de regels hierboven.

### Scenario's (X)

| Scenario | Wat |
|---|---|
| S0 nulmeting | Gewone vraag, geen verstoring |
| S1 uitval ministerie | Ministerie heeft geen capaciteit: di-do (week) of de hele tweede week (maand) |
| S2 druk | Alle vraag x2 (aantal verzoeken en tokens), rekenbehoefte per verzoek gelijk |
| S3 piek uitvoering | Interactieve vraag uitvoeringsorganisatie x2,5 op werkdagen 08-20 (bijv. aangifteperiode) |

## Data (`data/vraag.csv.gz`)

30 dagen (ma 1 t/m di 30 maart 2027), per kwartier. Kolommen zoals in het governance-document plus
`date`: `date, slot, time, workload_id, org, tier, data_class, priority, deadline, task, requests,
tokens_in, tokens_out, ref_gpu_seconds, description`.

- Interactief: het kwartierprofiel uit de starterdata (`data/demand/werkdag.csv`), ±10% per dag,
  weekend 20%. Prioriteit willekeurig (20% P1, 50% P2, 30% P3).
- Kritiek: 6-10 korte opdrachten per organisatie per werkdag, vooral overdag.
- Batch: 2-5 per organisatie per werkdag, ingediend tussen 08:00 en 17:00. 70% klein (deadline 1 dag
  na indiening), 30% groot (deadline 1 week). Batchvolume ongeveer 35-45% van de dagcapaciteit.
- Capaciteit (referentie-GPU's, starterdata): ministerie 6, uitvoering 15, provincie 4, gemeenten 2.

## Metrics (M)

Volume wordt in **tokens** (in + uit) gemeten, belasting in **% GPU-capaciteit**.

| Metric | Definitie |
|---|---|
| Piekbelasting | Hoogste GPU-gebruik van de vier overheden samen in één kwartier, t.o.v. nominale capaciteit |
| Piek t.o.v. gemiddelde | Piekbelasting gedeeld door gemiddeld gebruik over de horizon |
| Doorlooptijd kritiek / interactief | Tokengewogen tijd van aankomst tot klaar |
| Gemiste batch-deadlines | Batches klaar na hun deadline, of nog open terwijl de deadline binnen de horizon viel |
| Aandeel extern | Tokens uitgevoerd door de externe markt / alle verwerkte tokens |
| Benutting eigen capaciteit | Gemiddeld GPU-gebruik van de overheden |

## Beperkingen

- Werk is "vloeibaar": een opdracht kan over alle GPU's van een organisatie verdeeld worden. Wachten
  binnen een kwartier wordt geschat uit de volgorde. "Kritiek binnen 5 seconden" is op deze
  tijdstap niet hard te meten; we rapporteren de doorlooptijd in seconden.
- Geen modelkeuze per organisatie, geen VRAM of laadtijden. De externe markt heeft onbeperkte capaciteit.
- Op een horizon van een week lopen grote batches (deadline 1 week) deels door na het einde. Dat
  verlaagt het gemiddelde gebruik en dus ook "piek t.o.v. gemiddelde". De maand heeft daar minder last van.
- Bij overbelasting (S2) zit het gebruik lang op 100%. "Piek t.o.v. gemiddelde" wordt dan laag terwijl
  de situatie slecht is: lees die metric altijd samen met wachttijd en gemiste deadlines.
