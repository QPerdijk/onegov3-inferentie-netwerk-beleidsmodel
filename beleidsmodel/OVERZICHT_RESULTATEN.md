# Beleidsmodel gedeelde GPU-capaciteit: overzicht van de resultaten

*9 december 2026. Export van het Claude-document
[Beleidsmodel gedeelde GPU-capaciteit: overzicht van de resultaten](https://claude.ai/artifact/SutYXsdevzFMEH4Rgjt64x).
GESIMULEERD: alle organisaties, capaciteit, vraag en tarieven zijn fictief.*

In een gewone week brengt een combinatie van headroom en "klein eerst" de P95-belasting van 100% naar 76%, en wordt chat voor iedereen sneller. Bij een verdubbelde vraag lost geen enkel beleid het tekort op: de hefbomen verzachten alleen. Alle cijfers zijn gesimuleerd met fictieve data voor één week (ma 1 t/m zo 7 maart 2027).

## Wat het model doet

- **Actoren:** vier overheden (ministerie, uitvoering, provincie, gemeenten) delen 24 GPU's, samen 27 referentie-GPU's. Daarnaast zijn er twee externe partijen: onderzoek-ai (alleen batch, buiten 08:00–20:00) en eu-cloud (duur: €4,50 per GPU-uur tegen €1,15 bij een overheid).
- **Werk:** elk kwartier komt er werk binnen van drie soorten: **kritiek**, **chat** (moet vrijwel direct) en **batch** (met een deadline).
- **Verdeling:** de picker gebruikt eerst de eigen GPU's, dan de overheid met de meeste vrije ruimte, en pas daarna een externe partij. Alleen openbare data mag extern; persoonsgegevens en bijzondere gegevens blijven binnen de overheid.
- **Vergelijking:** per scenario draaien 24 hefboomcombinaties (4 × 2 × 3). De nulmeting (geen headroom, geen batchvenster, gewone volgorde) wordt vergeleken met de beste combinatie.

| Scenario | Wat er verandert |
| --- | --- |
| S0 nulmeting | Een gewone week. |
| S1 uitval ministerie | De GPU's van het ministerie liggen dinsdag t/m donderdag stil (3 van de 7 dagen). |
| S2 aangifte | Chat bij de uitvoeringsorganisatie ×1,5 op werkdagen 08:00–20:00. |
| S3 druk | Alle vraag ×2. |

De grafieken hieronder zijn dezelfde als in het [dashboard](https://claude.ai/artifact/TW8dyKJYS1dxizYT34diFw), waar je ook per scenario kunt kiezen. De data komt uit `dashboard_data.py` (`dashboard/tijd.json` en `dashboard/kpi.json`).

## Hefbomen en metrics

De drie hefbomen zijn wat een beleidsmaker instelt; de metrics zijn waarmee het model meet of dat werkt.

| Hefboom | Uitleg |
| --- | --- |
| **Headroom** (0, 10, 20, 30%) | Elke organisatie houdt dit deel van haar GPU's vrij van batchwerk en van werk voor andere organisaties. Eigen chat en eigen kritiek werk mogen die ruimte wel gebruiken, zodat drukte direct wordt opgevangen. |
| **Batchvenster** (aan/uit) | Aan: batches draaien alleen doordeweeks van 17:00 tot 07:00 en in het weekend, verdeeld tot hun deadline. Dreigt een batch zijn deadline te missen, dan mag hij toch overdag draaien. |
| **Groottebeleid** (geen / klein eerst / klein eerst + kleine batch direct) | Binnen dezelfde categorie en prioriteit gaan korte prompts (≤2.000 tokens) voor lange. De derde variant laat bovendien kleine batches (<2 GPU-uur) direct draaien, ook buiten het venster. |

| Metric | Uitleg |
| --- | --- |
| **P95-belasting** | Per kwartier het percentage van de 27 referentie-GPU's van de vier overheden dat in gebruik is. De P95 is de waarde waar 95% van de 672 kwartieren onder blijft; alleen de drukste 8,5 uur zit erboven. |
| **Kwartieren >90% vol** | Het aandeel kwartieren waarin een organisatie meer dan 90% van haar eigen GPU's gebruikt. Dat zijn de momenten zonder buffer voor een onverwachte piek. |
| **Chat binnen 10 s** | Het deel van de chattokens dat binnen 10 seconden klaar is, inclusief wachten en doorsturen. De norm van 10 s is een aanname voor "vrijwel direct". |
| **Chat gemeenten binnen 10 s** | Dezelfde maat, alleen voor de gemeenten. Zij hebben geen eigen middel-model en zijn voor chat volledig afhankelijk van anderen. |
| **Kritiek binnen 5 s** | Het deel van de kritieke tokens dat binnen 5 seconden klaar is; de norm komt uit het governance-document. Kritiek werk gaat altijd voor en mag een lopende batch onderbreken. |
| **Gemiste batch-deadlines** | Het aantal batchopdrachten dat te laat klaar is, of nog openstaat terwijl de deadline in de week viel. Opdrachten tellen, niet de stukken waarin ze zijn opgeknipt. |
| **Tokens extern** | Het deel van alle tokens dat bij onderzoek-ai of eu-cloud is uitgevoerd. Het doel is dit laag te houden; alleen openbare data mag extern. |
| **Kosten** | GPU-uren maal het tarief van de uitvoerder: €1,15 bij een overheid of onderzoek-ai, €4,50 bij eu-cloud (demo-aannames). Alleen werk dat binnen de week klaar is telt mee. |
| **Bezetting per organisatie** | Hetzelfde als de belasting, maar voor de eigen GPU's van één organisatie, inclusief werk dat ze voor anderen doet. Zo zie je wie het werk draagt. |
| **Netto uitgeleend** | GPU-uren die een organisatie voor anderen draaide, min wat anderen voor haar draaiden. Positief = helpt anderen, negatief = leunt op anderen. |

**Beste combinatie:** de combinatie met de hoogste totaalscore (gemiddelde verbetering ten opzichte van de nulmeting over acht metrics, gelijke gewichten), mits chat, deadlines en extern niet slechter worden.

## Resultaten per scenario

In drie van de vier scenario's haalt de beste combinatie het doel: lagere piek, betere chat, niets extra extern. Alleen bij vraag ×2 blijft de piek 100%.

| Scenario | Beste combinatie | P95-belasting [%] | Kwartieren >90% [%] | Chat <10 s [%] | Chat gemeenten <10 s [%] | Kritiek <5 s [%] | Gemiste deadlines | Tokens extern [%] | Kosten [€] |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S0 nulmeting | headroom 30%, klein eerst | 100 → 76 | 36 → 1 | 96 → 100 | 81 → 100 | 99 → 99 | 0 → 0 | 0 → 0 | 2.182 → 2.193 |
| S1 uitval ministerie | headroom 10%, klein eerst | 100 → 90 | 42 → 6 | 95 → 99 | 78 → 98 | 98 → 98 | 0 → 0 | 0 → 0 | 2.152 → 2.159 |
| S2 aangifte | headroom 20% | 100 → 94 | 44 → 9 | 94 → 94 | 76 → 98 | 97 → 97 | 0 → 0 | 0 → 0 | 2.472 → 2.470 |
| S3 druk | batchvenster, klein eerst | 100 → 100 | 86 → 42 | 62 → 66 | 58 → 61 | 93 → 93 | 8 → 3 | 2 → 2 | 4.516 → 4.005 |

Waarden: nulmeting → beste combinatie.

### Opgeteld GPU-gebruik

De nulmeting loopt elke werkdag tegen het plafond van 27 GPU's aan; de beste combinatie blijft eronder en smeert werk uit over de avond. Bij S1 valt het ministerie (blauw) dinsdag t/m donderdag weg en vangt vooral de uitvoeringsorganisatie het op. Alleen bij S3 komt er externe inkoop bovenop, met in de nulmeting een uitschieter naar 45 GPU's op donderdag 04:00.

![Opgeteld GPU-gebruik per organisatie, nulmeting en beste combinatie per scenario](figuren/overzicht_1_gestapeld_gebruik.png)

### Belasting per organisatie

Met de beste combinatie blijft elke organisatie meestal onder haar headroom-plafond. De gemeenten komen in S0 nooit boven 70%: hun eigen chat draait bij anderen, en batches en werk voor anderen mogen de vrijgehouden 30% niet gebruiken.

![GPU-belasting per organisatie, nulmeting en beste combinatie per scenario](figuren/overzicht_2_belasting_per_organisatie.png)

### Extern ingekochte GPU-kracht

Alleen bij vraag ×2 gaat er werk naar onderzoek-ai of eu-cloud, ongeveer 2% van de tokens, vooral van de provincie. De uitvoeringsorganisatie koopt niets in. In S0 t/m S2 is externe inkoop vrijwel nul, met en zonder beleid.

![Extern ingekochte GPU-kracht per organisatie bij vraag x2](figuren/overzicht_3_extern_per_organisatie.png)

### Ranglijst van de hefboomcombinaties

Geen enkele combinatie wint overal. Headroom 10% met batchvenster en klein eerst scoort gemiddeld het best (0,44), maar is in geen enkel scenario de beste. Alleen headroom zonder venster helpt in een gewone week het meest; bij vraag ×2 werkt juist het venster zonder headroom het best.

![Totaalscore per hefboomcombinatie en scenario](figuren/overzicht_4_ranglijst.png)

## Wat opvalt

1. **De piek komt door batches die overdag draaien.** Headroom of het batchvenster haalt de P95-belasting in een gewone week van 100% naar 76%. Het aandeel kwartieren waarin een organisatie vol zit daalt van 36% naar 1%.
2. **Headroom helpt vooral wie van anderen afhankelijk is.** Gemeenten draaien hun chat altijd bij een ander. Met headroom stijgt hun chat binnen 10 seconden van 81% naar 100%.
3. **Bij overbelasting draait het effect om.** Bij vraag ×2 maakt headroom de chat slechter, omdat organisaties dan minder van elkaars werk opvangen. Daar is het batchvenster de beste hefboom, en het halveert de gemiste deadlines (8 → 3).
4. **De uitvoeringsorganisatie draagt het netwerk.** Zij heeft 15 van de 27 referentie-GPU's en vangt bij uitval van het ministerie het meeste op. In de aangifteperiode zit zij in 25% van de kwartieren boven 90%, ook met de beste combinatie.
5. **Het groottebeleid doet weinig.** Chat wordt meestal binnen zijn eigen kwartier verwerkt, dus er valt weinig te herordenen.
6. **Twee knelpunten bij kritiek werk lost capaciteit niet op.** De kritieke meldingen van de provincie hebben het groot-model nodig, dat alleen bij de uitvoeringsorganisatie draait; in S2 haalt de provincie daardoor maar 47% binnen 5 s. De kritieke vertalingen van gemeenten hebben al ongeveer 9 s rekentijd per prompt, dus de norm van 5 s is voor die prompts niet te halen.
7. **Extern en kosten spelen nauwelijks een rol.** Behalve bij vraag ×2 gaat er niets naar extern, en de kosten blijven rond €2.200 per week. De lagere kosten bij S3 met beleid komen vooral doordat meer werk na de week doorloopt.

## Beperkingen

- **Alles is fictief.** Er is geen echte vraag, capaciteit of tariefstructuur gemeten; de nulmeting is een eigen inschatting.
- **Eén week, één trekking.** Elk scenario draait één keer op één week vraagdata. Grote batches met een deadline van een week lopen deels door na het einde, en kosten en benutting tellen alleen wat binnen de week klaar is.
- **Werk is vloeibaar.** Een stuk werk kan binnen een kwartier over meerdere aanbieders verdeeld worden. Geheugen (VRAM), het laden van modellen en wisseltijden zitten er niet in.
- **Wachttijd is een schatting.** De wachttijd binnen een kwartier komt uit een standaard wachtrijformule; lees "binnen 5 of 10 seconden" als indicatie, niet als meting.
- **"Beste" hangt af van de weging.** De totaalscore weegt acht metrics gelijk. Weegt chat of kosten zwaarder, dan kan een andere combinatie winnen.
- **Organisaties gedragen zich voorbeeldig.** Iedereen volgt de regels; egoïsme, een uitleenplafond, een wachttijdgrens en een routeringsdrempel zijn bewust niet gemodelleerd.
- **Het rooster is grof.** Hefbomen zijn alleen in vaste stappen getest (headroom 0, 10, 20, 30%; venster aan of uit), dus het echte optimum kan ertussen liggen.

## Mogelijke aanvullingen

1. **Gewichten vastleggen** met de opdrachtgever, zodat "beste" aansluit bij wat het belangrijkst is (bijvoorbeeld chat boven kosten).
2. **Robuustheid testen** met de bestaande EMA Workbench-koppeling: veel weken en onzekere vraag (factor 0,8–1,4, piek 1,0–2,0) in plaats van één trekking.
3. **Het groot-model voor kritiek werk van de provincie** regelen: eigen capaciteit of een vaste reservering bij de uitvoeringsorganisatie, en dat als scenario doorrekenen.
4. **De norm voor kritieke vertalingen van gemeenten** herzien, of die prompts naar een kleiner model sturen.
5. **Extra capaciteit als hefboom** toevoegen, zodat zichtbaar wordt hoeveel GPU's bij vraag ×2 nodig zijn en bij welke organisatie.
6. **Gedrag en afspraken** toevoegen: een uitleenplafond, een wachttijdgrens en organisaties die eigen werk voorrang geven.
7. **Fijnmaziger modelleren:** VRAM, laadtijd van modellen en een maand of seizoen in plaats van één week.
8. **Echte vraagcijfers** invoeren zodra die beschikbaar zijn, en het model daarop kalibreren.
