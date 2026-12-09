"""Maak de synthetische vraagdataset voor het beleidsmodel (GESIMULEERD).

Uitgangspunt is de interactieve vraag per kwartier uit data/demand/werkdag.csv (starter, fictief).
Daaraan voegen we toe wat het governance-document vraagt en wat de starterdata mist:

* een prioriteit 1-3 binnen elke categorie;
* veel meer kritiek- en batchwerk, met batches die overdag worden ingediend;
* een verplichte deadline (datum en tijd) per batch: klein = 1 dag, groot = 1 week na indiening;
* batches als opdracht (batch_id) die is opgeknipt in stukken van hooguit 1 referentie-GPU-uur, zodat
  geen enkele regel de uitkomst domineert;
* per organisatie een eigen mix van taken, dataklassen en modelklassen (zoals abm/vraag.csv): alleen de
  uitvoeringsorganisatie heeft `bijzonder` en geen `openbaar`/zoekvraag, alleen de provincie heeft een
  `groot`-taak (analyse), gemeenten vragen chat op `middel` maar hebben dat model zelf niet;
* spreiding in tokens per verzoek (lognormaal) bij chat, kritiek en batch;
* 30 dagen (maandag 1 maart 2027 t/m dinsdag 30 maart), met een rustiger weekend.

Alle getallen zijn aannames. Draai opnieuw met:  python genereer_vraag.py
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "data" / "demand" / "werkdag.csv"
OUT = HERE / "data" / "vraag.csv.gz"

START = dt.date(2027, 3, 1)  # een maandag, geen feestdagen in maart
DAYS = 30
SLOT_S = 900

# Referentie-GPU-seconden per 1000 tokens (starter data/network.yaml) en modelkeuze per taak (policy.yaml).
COEF = {"klein": (0.02, 0.20), "middel": (0.06, 0.60), "groot": (0.15, 1.50), "embedding": (0.01, 0.0)}
TASK_MODEL = {"samenvatten": "klein", "classificeren": "klein", "analyse": "groot",
              "vertalen": "middel", "chat": "middel", "zoeken": "embedding"}
OUT_RATIO = {"samenvatten": 0.1, "classificeren": 0.02, "analyse": 0.2, "vertalen": 1.0,
             "chat": 0.1, "zoeken": 0.0}

# Aannames per organisatie: aantal batches per werkdag en kritieke meldingen per werkdag.
# Batchvolume is ongeveer 35-45% van de dagcapaciteit, zodat batches overdag een piek veroorzaken.
ORGS = {
    #            batches/werkdag, kritiek/werkdag, schaal batchgrootte (ref-GPU-s)
    "ministerie": (3, 8, 2.5),
    "uitvoering": (5, 10, 3.5),
    "provincie": (2, 6, 2.5),
    "gemeenten": (2, 6, 0.35),
}
# Per organisatie: (taak, omschrijving, mogelijke dataklassen). Volgt abm/vraag.csv.
BATCH_TASKS = {
    "ministerie": [("samenvatten", "Samenvatten archief", ["openbaar", "intern"]),
                   ("classificeren", "Classificeren beleidsdocumenten", ["intern", "vertrouwelijk"]),
                   ("vertalen", "Vertalen publicaties", ["openbaar"])],
    "uitvoering": [("classificeren", "Classificeren bezwaarschriften", ["bijzonder", "vertrouwelijk"]),
                   ("samenvatten", "Samenvatten dossiers", ["vertrouwelijk", "bijzonder", "intern"])],
    "provincie": [("analyse", "Analyse ruimtelijke plannen", ["openbaar", "intern"]),
                  ("samenvatten", "Samenvatten vergunningen", ["openbaar", "intern", "vertrouwelijk"])],
    "gemeenten": [("classificeren", "Classificeren Woo-documenten", ["intern", "openbaar"]),
                  ("vertalen", "Vertalen publieksinformatie", ["openbaar"]),
                  ("samenvatten", "Samenvatten raadsstukken", ["openbaar", "intern"])],
}
CRIT_TASKS = {
    "ministerie": [("vertalen", "Vertalen crisiscommunicatie", ["openbaar"]),
                   ("samenvatten", "Samenvatten incidentlog", ["intern", "vertrouwelijk"])],
    "uitvoering": [("samenvatten", "Samenvatten storingsmelding", ["intern", "vertrouwelijk"]),
                   ("classificeren", "Classificeren spoedbezwaar", ["bijzonder"])],
    "provincie": [("analyse", "Analyse handhavingsmelding", ["vertrouwelijk"])],
    "gemeenten": [("vertalen", "Vertalen calamiteitenbericht", ["openbaar"])],
}
CHUNK_S = 3600.0           # batchstuk: hooguit 1 referentie-GPU-uur
WEEKEND_INTERACTIVE = 0.2  # zaterdag/zondag 20% van de doordeweekse interactieve vraag
LARGE_SHARE = 0.3          # 30% van de batches is groot (deadline 1 week), de rest klein (1 dag)


def tokens_for(task: str, ref_s: float) -> tuple[int, int]:
    ci, co = COEF[TASK_MODEL[task]]
    r = OUT_RATIO[task]
    tin = ref_s * 1000 / (ci + r * co)
    return int(round(tin)), int(round(tin * r))


def ref_for(task: str, tin: int, tout: int) -> float:
    ci, co = COEF[TASK_MODEL[task]]
    return round(tin / 1000 * ci + tout / 1000 * co, 3)


def stamp(day: dt.date, slot: int) -> str:
    return (dt.datetime.combine(day, dt.time()) + dt.timedelta(seconds=slot * SLOT_S)).isoformat(timespec="minutes")


def main(seed: int = 20270301) -> None:
    rng = random.Random(seed)
    template = [r for r in csv.DictReader(TEMPLATE.open()) if r["tier"] == "interactief"]
    rows = []
    for d in range(DAYS):
        day = START + dt.timedelta(days=d)
        weekend = day.weekday() >= 5
        noise = {org: rng.uniform(0.9, 1.1) for org in ORGS}
        # 1. Interactief: starterprofiel per kwartier, met prioriteit en dag-/weekendfactor.
        for r in template:
            f = noise[r["org"]] * (WEEKEND_INTERACTIVE if weekend else 1.0)
            # Promptgrootte varieert binnen een taak (lognormaal, mediaan = starterwaarde); totale tokens
            # blijven gelijk, het aantal verzoeken past zich aan. Nodig voor het groottebeleid.
            req = max(1, round(int(r["requests"]) * f / rng.lognormvariate(0, 0.5)))
            tin, tout = round(int(r["tokens_in"]) * f), round(int(r["tokens_out"]) * f)
            slot = int(r["slot"])
            rows.append(dict(date=day.isoformat(), slot=slot, time=r["time"],
                             workload_id=f"{day}-{r['workload_id']}", org=r["org"], tier="interactief",
                             data_class=r["data_class"], priority=rng.choices([1, 2, 3], [0.2, 0.5, 0.3])[0],
                             deadline="", task=r["task"], model_class=TASK_MODEL[r["task"]], batch_id="",
                             job_ref_gpu_seconds="", requests=req, tokens_in=tin, tokens_out=tout,
                             ref_gpu_seconds=round(float(r["ref_gpu_seconds"]) * f, 3), description=""))
        for org, (n_batch, n_crit, scale) in ORGS.items():
            # 2. Kritiek: korte, losse opdrachten overdag (en een paar 's nachts en in het weekend).
            for k in range(n_crit // (4 if weekend else 1)):
                slot = rng.randrange(28, 80) if rng.random() < 0.85 else rng.randrange(96)
                task, desc, klassen = rng.choice(CRIT_TASKS[org])
                tin, tout = tokens_for(task, rng.uniform(5, 150))
                rows.append(dict(date=day.isoformat(), slot=slot, time=f"{slot // 4:02d}:{slot % 4 * 15:02d}",
                                 workload_id=f"{org}-{day}-{slot:02d}-kritiek-{k}", org=org, tier="kritiek",
                                 data_class=rng.choice(klassen), priority=rng.choices([1, 2, 3], [0.3, 0.4, 0.3])[0],
                                 deadline="", task=task, model_class=TASK_MODEL[task], batch_id="",
                                 job_ref_gpu_seconds="",
                                 requests=max(1, round(tin / (4000 * rng.lognormvariate(0, 0.6)))),
                                 tokens_in=tin, tokens_out=tout,
                                 ref_gpu_seconds=ref_for(task, tin, tout), description=desc))
            # 3. Batch: ingediend tijdens kantoortijd, met verplichte deadline.
            for k in range(0 if weekend else n_batch):
                slot = rng.randrange(32, 68)  # 08:00 - 16:45
                large = rng.random() < LARGE_SHARE
                size = (rng.uniform(25_000, 70_000) if large else rng.uniform(3_000, 15_000)) * scale
                task, desc, klassen = rng.choice(BATCH_TASKS[org])
                if task == "analyse":   # groot model: dezelfde rekentijd is minder documenten
                    size *= 0.5
                submit = dt.datetime.combine(day, dt.time()) + dt.timedelta(seconds=slot * SLOT_S)
                deadline = submit + dt.timedelta(days=7 if large else 1)
                batch_id = f"{org}-{day}-{slot:02d}-batch-{k}"
                dc = rng.choice(klassen)
                prio = rng.choices([1, 2, 3], [0.2, 0.5, 0.3])[0]
                prompt = 4000 * rng.lognormvariate(0, 0.6)   # tokens_in per verzoek, per opdracht
                n = math.ceil(size / CHUNK_S)
                for c in range(n):
                    tin, tout = tokens_for(task, size / n)
                    rows.append(dict(date=day.isoformat(), slot=slot, time=f"{slot // 4:02d}:{slot % 4 * 15:02d}",
                                     workload_id=f"{batch_id}-{c:03d}", org=org, tier="batch", data_class=dc,
                                     priority=prio, deadline=deadline.isoformat(timespec="minutes"), task=task,
                                     model_class=TASK_MODEL[task], batch_id=batch_id,
                                     job_ref_gpu_seconds=round(size, 1),
                                     requests=max(1, round(tin / prompt)), tokens_in=tin, tokens_out=tout,
                                     ref_gpu_seconds=ref_for(task, tin, tout),
                                     description=f"{desc} ({'groot, deadline 1 week' if large else 'klein, deadline 1 dag'}"
                                                 f", stuk {c + 1}/{n})"))
    rows.sort(key=lambda r: (r["date"], r["slot"], r["org"], r["workload_id"]))
    OUT.parent.mkdir(exist_ok=True)
    with gzip.open(OUT, "wt", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows):,} regels naar {OUT.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
