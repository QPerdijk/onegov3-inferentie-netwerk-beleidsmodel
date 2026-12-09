# Overzicht per scenario (week) - GESIMULEERD

Nulmeting = headroom 0%, batchvenster uit, FIFO. Beste = hoogste totaalscore zonder verslechtering van chat, deadlines en extern (zie README).

## S0 nulmeting

Beste combinatie: **headroom 30%, venster uit, klein eerst**

| Metric | Nulmeting | Beste | |
|---|---:|---:|---|
| P95-belasting [%] | 100.0 | 76.2 | beter |
| Kwartieren >90% vol [%] | 35.5 | 0.6 | beter |
| Chat binnen 10 s [%] | 95.7 | 100.0 | beter |
| Chat gemeenten <10 s [%] | 81.2 | 99.8 | beter |
| Kritiek binnen 5 s [%] | 98.8 | 98.9 | = |
| Gemiste deadlines [aantal] | 0.0 | 0.0 | = |
| Tokens extern [%] | 0.0 | 0.0 | = |
| Kosten [EUR] | 2,181.8 | 2,192.8 | = |

| Organisatie | Bezetting gem. (nul → beste) | Kwartieren >90% | Chat <10 s | Kritiek <5 s |
|---|---|---|---|---|
| ministerie | 42 → 44% | 34 → 1% | 96 → 100% | 99 → 99% |
| uitvoering | 54 → 52% | 48 → 0% | 100 → 100% | 100 → 100% |
| provincie | 41 → 44% | 34 → 1% | 91 → 100% | 96 → 96% |
| gemeenten | 35 → 37% | 27 → 0% | 81 → 100% | 77 → 80% |

## S1 uitval ministerie

Beste combinatie: **headroom 10%, venster uit, klein eerst**

| Metric | Nulmeting | Beste | |
|---|---:|---:|---|
| P95-belasting [%] | 100.0 | 90.0 | beter |
| Kwartieren >90% vol [%] | 42.0 | 5.8 | beter |
| Chat binnen 10 s [%] | 94.7 | 99.1 | beter |
| Chat gemeenten <10 s [%] | 78.2 | 98.1 | beter |
| Kritiek binnen 5 s [%] | 98.0 | 98.2 | = |
| Gemiste deadlines [aantal] | 0.0 | 0.0 | = |
| Tokens extern [%] | 0.0 | 0.0 | = |
| Kosten [EUR] | 2,151.7 | 2,159.0 | = |

| Organisatie | Bezetting gem. (nul → beste) | Kwartieren >90% | Chat <10 s | Kritiek <5 s |
|---|---|---|---|---|
| ministerie | 21 → 22% | 29 → 1% | 95 → 99% | 99 → 98% |
| uitvoering | 59 → 58% | 54 → 8% | 99 → 100% | 100 → 100% |
| provincie | 50 → 52% | 44 → 9% | 90 → 98% | 78 → 84% |
| gemeenten | 42 → 42% | 35 → 3% | 78 → 98% | 69 → 73% |

## S2 aangifte (chat uitv. x1,5)

Beste combinatie: **headroom 20%, venster uit, geen**

| Metric | Nulmeting | Beste | |
|---|---:|---:|---|
| P95-belasting [%] | 100.0 | 94.1 | beter |
| Kwartieren >90% vol [%] | 44.3 | 8.6 | beter |
| Chat binnen 10 s [%] | 93.7 | 94.4 | beter |
| Chat gemeenten <10 s [%] | 75.9 | 98.3 | beter |
| Kritiek binnen 5 s [%] | 96.9 | 96.9 | = |
| Gemiste deadlines [aantal] | 0.0 | 0.0 | = |
| Tokens extern [%] | 0.0 | 0.0 | = |
| Kosten [EUR] | 2,471.9 | 2,470.2 | = |

| Organisatie | Bezetting gem. (nul → beste) | Kwartieren >90% | Chat <10 s | Kritiek <5 s |
|---|---|---|---|---|
| ministerie | 49 → 48% | 43 → 4% | 95 → 99% | 99 → 99% |
| uitvoering | 59 → 60% | 55 → 25% | 97 → 92% | 100 → 100% |
| provincie | 48 → 48% | 43 → 4% | 89 → 99% | 47 → 47% |
| gemeenten | 42 → 40% | 36 → 1% | 76 → 98% | 60 → 62% |

## S3 druk (vraag x2)

Beste combinatie: **headroom 0%, venster aan, klein eerst**

| Metric | Nulmeting | Beste | |
|---|---:|---:|---|
| P95-belasting [%] | 100.0 | 100.0 | = |
| Kwartieren >90% vol [%] | 86.1 | 42.3 | beter |
| Chat binnen 10 s [%] | 62.0 | 65.9 | beter |
| Chat gemeenten <10 s [%] | 57.5 | 60.8 | beter |
| Kritiek binnen 5 s [%] | 93.1 | 93.1 | = |
| Gemiste deadlines [aantal] | 8.0 | 3.0 | beter |
| Tokens extern [%] | 2.0 | 2.0 | = |
| Kosten [EUR] | 4,515.8 | 4,005.2 | beter |

| Organisatie | Bezetting gem. (nul → beste) | Kwartieren >90% | Chat <10 s | Kritiek <5 s |
|---|---|---|---|---|
| ministerie | 88 → 86% | 86 → 42% | 70 → 72% | 92 → 92% |
| uitvoering | 96 → 82% | 95 → 43% | 58 → 63% | 100 → 100% |
| provincie | 88 → 76% | 86 → 42% | 69 → 73% | 29 → 29% |
| gemeenten | 79 → 58% | 77 → 42% | 58 → 61% | 14 → 14% |
