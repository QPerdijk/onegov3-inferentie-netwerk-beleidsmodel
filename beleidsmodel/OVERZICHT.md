# Waar staat het model nu? (stand december 2026)

> **GESIMULEERD.** Alle organisaties, capaciteit, vraag en tarieven zijn fictief. Cijfers zijn voor één
> week (ma 1 t/m zo 7 maart 2027). Plaatje op één pagina: `figuren/week_00_OVERZICHT.png`.
> Alle cijfers per scenario en organisatie: `resultaten/overzicht_week.md`.

## 1. Wat het model doet, in vijf zinnen

1. Vier overheden (ministerie, uitvoering, provincie, gemeenten) delen 24 GPU's. Daarnaast zijn er twee
   externe partijen: onderzoek-ai (alleen batch, 's nachts) en eu-cloud (duur, €4,50 per GPU-uur).
2. Elk kwartier komt er werk binnen: **kritiek**, **chat** (moet vrijwel direct) en **batch** (met deadline).
3. De picker verdeelt het werk: eerst de eigen GPU's, dan de overheid met de meeste ruimte, en pas daarna
   extern. Extern mag alleen voor openbare data.
4. Er zijn drie **hefbomen**: headroom (0–30% vrijhouden), batchvenster (batches 's avonds en in het
   weekend) en groottebeleid (kleine prompts eerst).
5. Het model meet de piekbelasting, de snelheid van chat en kritiek werk, gemiste deadlines, externe
   routering en de kosten. Elke meting is er voor het hele netwerk en per organisatie.

## 2. Resultaten per scenario (week)

Nulmeting = geen headroom, geen batchvenster, gewone volgorde. "Beste" = de combinatie met de hoogste
totaalscore die chat, deadlines en extern niet slechter maakt.

| Scenario | Beste combinatie | P95-belasting | Kwartieren >90% vol | Chat <10 s | Chat gemeenten | Gemiste deadlines | Oordeel |
|---|---|---|---|---|---|---|---|
| **S0 nulmeting** (gewone week) | headroom 30%, klein eerst | 100 → **76%** | 36 → **1%** | 96 → **100%** | 81 → **100%** | 0 → 0 | ✅ Doel gehaald: piek omlaag, chat beter |
| **S1 uitval ministerie** (di–do) | headroom 10%, klein eerst | 100 → **90%** | 42 → **6%** | 95 → **99%** | 78 → **98%** | 0 → 0 | ✅ Opgevangen, vooral door de uitvoeringsorganisatie |
| **S2 aangifte** (chat uitvoering ×1,5) | headroom 20% | 100 → **94%** | 44 → **9%** | 94 → **94%** | 76 → **98%** | 0 → 0 | 🟡 Lukt net; de uitvoeringsorganisatie zit vaak vol |
| **S3 druk** (alle vraag ×2) | batchvenster, klein eerst | 100 → 100% | 86 → **42%** | 62 → 66% | 58 → 61% | 8 → **3** | ❌ Capaciteitstekort; beleid verzacht alleen |

Bezetting van de eigen GPU's per organisatie (gemiddeld over de week, nulmeting → beste):

| Scenario | Ministerie | Uitvoering | Provincie | Gemeenten |
|---|---|---|---|---|
| S0 | 42 → 44% | 54 → 52% | 41 → 44% | 35 → 37% |
| S1 | 21 → 22% (uitval) | 59 → 58% | 50 → 52% | 42 → 42% |
| S2 | 49 → 48% | 59 → 60% | 48 → 48% | 42 → 40% |
| S3 | 88 → 86% | 96 → 82% | 88 → 76% | 79 → 58% |

## 3. Belangrijkste bevindingen

1. **De piek komt door batches die overdag draaien.** Headroom of het batchvenster haalt de P95-belasting
   in een gewone week van 100% naar ongeveer 76%. Het aandeel kwartieren waarin een organisatie vol zit
   daalt van 36% naar 1%.
2. **Headroom helpt vooral de organisaties die van anderen afhankelijk zijn.** Gemeenten hebben geen
   `middel`-model en draaien hun chat dus altijd bij een ander. Met headroom stijgt hun chat van 81% naar
   100% binnen 10 seconden.
3. **Bij overbelasting werkt het andersom.** Bij vraag ×2 maakt headroom de chat slechter, omdat
   organisaties dan minder van elkaars werk opvangen. Daar is het batchvenster de beste hefboom. Bij te
   weinig capaciteit lost geen enkel beleid het probleem op.
4. **Het groottebeleid doet weinig.** Chat wordt nu meestal binnen zijn eigen kwartier verwerkt, dus er
   valt weinig te herordenen.
5. **Bij kritiek werk zitten twee knelpunten die extra GPU's niet oplossen:**
   - De kritieke handhavingsmeldingen van de provincie hebben het `groot`-model nodig. Dat draait alleen
     bij de uitvoeringsorganisatie. In de aangifteperiode haalt de provincie daardoor maar 47% binnen
     5 seconden.
   - De kritieke vertalingen van gemeenten hebben alleen al ongeveer 9 seconden rekentijd per prompt. De
     norm van 5 seconden is voor die prompts dus niet te halen, hoeveel capaciteit er ook is.
6. **Extern en kosten spelen nauwelijks een rol.** Behalve bij vraag ×2 gaat er niets naar extern. De
   kosten liggen rond €2.200 per week, en het beleid verandert dat nauwelijks. Bij vraag ×2 zijn de
   kosten met beleid lager, maar dat komt vooral doordat er meer werk na de week doorloopt.

## 4. Stand van de bouw

| Onderdeel | Status |
|---|---|
| Vraagdata (30 dagen, per kwartier, batches opgeknipt, takenmix per organisatie) | ✅ klaar (synthetisch) |
| Aanbieders volgens `abm/aanbieders.csv` (modellen, dataklassen, onderzoek-ai, eu-cloud) | ✅ klaar |
| Regels: volgorde, headroom, batchvenster, escalatie, pre-emption, spreiding, uitval | ✅ klaar |
| Metrics netwerk en per organisatie, kosten per organisatie | ✅ klaar |
| 4 scenario's × 24 hefboomcombinaties, figuren 00–12 | ✅ klaar (week; maand met `--maand`) |
| EMA Workbench (robuustheid over onzekerheden) | ✅ werkt (`ema_koppeling.py`) |
| Knoppen voor een eigen run (`draai.py`) | ✅ werkt |

## 5. Wat nog niet in het model zit, en waar je op moet letten

- **Alles is fictief.** Er is geen echte vraag of capaciteit gemeten. De nulmeting is een eigen inschatting.
- **Werk is vloeibaar.** Een stuk werk kan binnen een kwartier over meerdere aanbieders verdeeld worden.
  VRAM, het laden van modellen en wisseltijden zitten er niet in.
- **De wachttijd binnen een kwartier is een schatting** (een standaard wachtrijformule). Lees "binnen 5 of
  10 seconden" daarom als indicatie, niet als meting.
- **De "beste" combinatie volgt uit een totaalscore met gelijke gewichten.** Dat is een aanname. Weegt
  bijvoorbeeld de chat zwaarder, dan kan een andere combinatie winnen. Figuur 04 laat de hele ranglijst zien.
- **Op een week lopen grote batches (deadline 1 week) deels door na het einde.** Kosten en benutting
  tellen alleen het werk dat binnen de week klaar is.
- **Niet gemodelleerd** (op verzoek): wachttijdgrens, routeringsdrempel, egoïsme en uitleenplafond.

## 6. Mogelijke volgende stappen

1. Gewichten in de totaalscore vastleggen met de opdrachtgever.
2. Beslissen over het `groot`-model voor kritiek werk van de provincie: eigen capaciteit of vaste
   reservering bij de uitvoeringsorganisatie.
3. De norm voor kritieke vertalingen van gemeenten herzien, of die prompts op een kleiner model zetten.
4. Echte vraagcijfers invoeren zodra die er zijn.
