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

## 2. Begrippen: hefbomen en metrics in twee zinnen

### Hefbomen (wat je instelt)

| Hefboom | Uitleg |
|---|---|
| **Headroom** (0, 10, 20, 30%) | Elke organisatie houdt dit deel van haar GPU's vrij van batchwerk en van werk voor andere organisaties. Eigen chat en eigen kritiek werk mogen die ruimte wel gebruiken, zodat een plotselinge drukte direct opgevangen wordt. |
| **Batchvenster** (aan/uit) | Aan: batches draaien alleen doordeweeks van 17:00 tot 07:00 en in het weekend, gelijk verdeeld tot hun deadline. Dreigt een batch zijn deadline te missen, dan mag hij toch overdag draaien (escalatie). |
| **Groottebeleid** (geen / klein eerst / klein eerst + kleine batch direct) | Binnen dezelfde categorie en prioriteit gaan korte prompts (≤2.000 tokens) voor lange; wat al een kwartier wacht, verliest die achterstand. De derde variant laat bovendien kleine batches (<2 GPU-uur) direct draaien, ook buiten het batchvenster. |

### Metrics (wat je meet)

| Metric | Uitleg |
|---|---|
| **P95-belasting** | Elk kwartier berekenen we hoeveel procent van de 27 referentie-GPU's van de vier overheden samen in gebruik is. De P95 is de waarde waar 95% van de 672 kwartieren in de week onder blijft: alleen de drukste 5% (ongeveer 8,5 uur) zit erboven. |
| **Piekbelasting** | De hoogste belasting in één kwartier. Bijna altijd 100%, omdat het model vrije capaciteit direct vult; daarom kijken we vooral naar de P95. |
| **Kwartieren >90% vol** | Het aandeel kwartieren waarin een organisatie meer dan 90% van haar eigen GPU's gebruikt (over alle organisaties samen). Dat zijn de momenten zonder buffer voor een onverwachte piek. |
| **Chat binnen 10 s** | Het deel van de chattokens dat binnen 10 seconden klaar is (wachten + rekenen + eventueel doorsturen). De norm van 10 s is een aanname voor "vrijwel direct". |
| **Chat gemeenten binnen 10 s** | Dezelfde maat, alleen voor de gemeenten. Die hebben geen eigen `middel`-model en zijn voor chat dus volledig afhankelijk van anderen. |
| **Kritiek binnen 5 s** | Het deel van de tokens van kritiek werk dat binnen 5 seconden klaar is; de norm komt uit het governance-document. Kritiek werk gaat altijd voor en mag een lopende batch onderbreken. |
| **Chat P95-wachttijd** | De doorlooptijd waar 95% van de chattokens onder blijft, in seconden. Zo zie je ook hoe lang de traagste chatverzoeken duren. |
| **Gemiste batch-deadlines** | Het aantal batchopdrachten dat na de deadline klaar is, of nog openstaat terwijl de deadline al in de week viel. We tellen opdrachten, niet de stukken waarin ze zijn opgeknipt. |
| **Tokens extern** | Het deel van alle tokens dat bij onderzoek-ai of eu-cloud is uitgevoerd. Het doel is dit laag te houden; alleen openbare data mag extern. |
| **Kosten** | GPU-uren maal het tarief van de uitvoerder: €1,15 bij een overheid of onderzoek-ai, €4,50 bij eu-cloud (demo-aannames). Alleen werk dat binnen de week klaar is telt mee. |
| **Kosten per mld tokens** | De kosten gedeeld door het aantal uitgevoerde tokens. Daarmee vergelijk je eerlijk als er meer of minder werk na de week doorloopt. |
| **Benutting (24/7) en kantooruren** | Het gemiddelde gebruik van de overheids-GPU's over de hele week en over werkdagen van 08:00 tot 18:00. Een hogere benutting 's nachts en een lagere overdag betekent dat werk goed is uitgesmeerd. |
| **Bezetting per organisatie** (gemiddeld, P95, piek) | Hetzelfde als de belasting, maar voor de eigen GPU's van één organisatie, inclusief werk dat ze voor anderen doet. Zo zie je wie het werk draagt. |
| **Eigen tokens bij andere overheid / extern** | Het deel van het werk van een organisatie dat elders is uitgevoerd. Dit laat zien hoe afhankelijk een organisatie van anderen is. |
| **Netto uitgeleend (GPU-uur)** | De GPU-uren die een organisatie voor anderen draaide, min wat anderen voor haar draaiden. Positief = helpt anderen, negatief = leunt op anderen. |

## 3. Resultaten per scenario (week)

Nulmeting = geen headroom, geen batchvenster, gewone volgorde. "Beste" = de combinatie met de hoogste
totaalscore die chat, deadlines en extern niet slechter maakt.

| Scenario | Beste combinatie | P95-belasting | Kwartieren >90% vol | Chat <10 s | Chat gemeenten | Gemiste deadlines | Oordeel |
|---|---|---|---|---|---|---|---|
| **S0 nulmeting** (gewone week) | headroom 30%, klein eerst | 100 → **76%** | 36 → **1%** | 96 → **100%** | 81 → **99,8%** | 0 → 0 | ✅ Doel gehaald: piek omlaag, chat beter |
| **S1 uitval ministerie** (di–do, 3 van de 7 dagen) | headroom 10%, klein eerst | 100 → **90%** | 42 → **6%** | 95 → **99%** | 78 → **98%** | 0 → 0 | ✅ Opgevangen, vooral door de uitvoeringsorganisatie |
| **S2 aangifte** (chat uitvoering ×1,5) | headroom 20% | 100 → **94%** | 44 → **9%** | 94 → **94%** | 76 → **98%** | 0 → 0 | 🟡 Lukt net; de uitvoeringsorganisatie zit vaak vol |
| **S3 druk** (alle vraag ×2) | batchvenster, klein eerst | 100 → 100% | 86 → **42%** | 62 → 66% | 58 → 61% | 8 → **3** | ❌ Capaciteitstekort; beleid verzacht alleen |

Bezetting van de eigen GPU's per organisatie (gemiddeld over de week, nulmeting → beste):

| Scenario | Ministerie | Uitvoering | Provincie | Gemeenten |
|---|---|---|---|---|
| S0 | 42 → 44% | 54 → 52% | 41 → 44% | 35 → 37% |
| S1 | 21 → 22% (di–do 0%, ma en vr–zo normaal) | 59 → 58% | 50 → 52% | 42 → 42% |
| S2 | 49 → 48% | 59 → 60% | 48 → 48% | 42 → 40% |
| S3 | 88 → 86% | 96 → 82% | 88 → 76% | 79 → 58% |

## 4. Belangrijkste bevindingen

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

## 5. Stand van de bouw

| Onderdeel | Status |
|---|---|
| Vraagdata (30 dagen, per kwartier, batches opgeknipt, takenmix per organisatie) | ✅ klaar (synthetisch) |
| Aanbieders volgens `abm/aanbieders.csv` (modellen, dataklassen, onderzoek-ai, eu-cloud) | ✅ klaar |
| Regels: volgorde, headroom, batchvenster, escalatie, pre-emption, spreiding, uitval | ✅ klaar |
| Metrics netwerk en per organisatie, kosten per organisatie | ✅ klaar |
| 4 scenario's × 24 hefboomcombinaties, figuren 00–12 | ✅ klaar (week; maand met `--maand`) |
| EMA Workbench (robuustheid over onzekerheden) | ✅ werkt (`ema_koppeling.py`) |
| Knoppen voor een eigen run (`draai.py`) | ✅ werkt |

## 6. Wat nog niet in het model zit, en waar je op moet letten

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

## 7. Mogelijke volgende stappen

1. Gewichten in de totaalscore vastleggen met de opdrachtgever.
2. Beslissen over het `groot`-model voor kritiek werk van de provincie: eigen capaciteit of vaste
   reservering bij de uitvoeringsorganisatie.
3. De norm voor kritieke vertalingen van gemeenten herzien, of die prompts op een kleiner model zetten.
4. Echte vraagcijfers invoeren zodra die er zijn.
