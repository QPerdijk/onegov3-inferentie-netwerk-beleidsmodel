"""Maak de databestanden voor het dashboard (GESIMULEERD).

    python dashboard_data.py          # schrijft dashboard/kpi.json, org.json, tijd.json en geen.json

Draait alle 4 scenario's x 24 hefboomcombinaties voor een week (zoals experimenten.py) en schrijft:
* kpi.json  - per scenario en combinatie de netwerkmetrics, totaalscore, nulmeting en beste;
* org.json  - per scenario, combinatie en organisatie de metrics per organisatie;
* tijd.json - per uur de bezetting, de GPU's in gebruik en extern ingekochte GPU-kracht per organisatie,
  voor nulmeting, beste en de referentie "geen delen" (ieder voor zich);
* geen.json - per scenario de kerncijfers van geen delen, nulmeting en beste naast elkaar.
Elk bestand is {rows, meta}; meta bevat de code van dit script.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from experimenten import (GROOTTEBELEID, NUL, ORG_METRICS, ORGANISATIES, beleiden, beste, draai_alles,
                          draai_geen_delen, toelaatbaar, totaalscore)
from model import scenarios

HERE = Path(__file__).resolve().parent
OUT = HERE / "dashboard"
KPI = ["p95_belasting_pct", "piekbelasting_pct", "kwartieren_zonder_headroom_pct", "interactief_binnen_10s_pct",
       "chat_gemeenten_binnen_10s_pct", "kritiek_binnen_5s_pct", "wachttijd_interactief_p95_s",
       "gemiste_batch_deadlines", "aandeel_extern_tokens_pct", "kosten_totaal_eur", "kosten_extern_eur",
       "kosten_per_mld_tokens_eur", "benutting_eigen_capaciteit_pct", "benutting_kantooruren_pct"]


def r(v, n=2):
    return round(float(v), n)


def main():
    OUT.mkdir(exist_ok=True)
    runs, metr, org = draai_alles(7)
    geen_runs, geen_metr, _ = draai_geen_delen(7, metr)
    kpi, orgrows, tijd, geen = [], [], [], []
    for sn in scenarios(7):
        sid = sn.split()[0]
        best = beste(metr, sn)
        score = totaalscore(metr, sn)
        for b in beleiden():
            basis = dict(sid=sid, scenario=sn, beleid=b.kort, headroom_pct=int(round(b.headroom * 100)),
                         batchvenster="aan" if b.batchvenster else "uit", groottebeleid=GROOTTEBELEID[b.grootte],
                         is_nul="ja" if b == NUL else "nee", is_beste="ja" if b == best else "nee")
            kpi.append({**basis, "totaalscore": r(score[b], 3),
                        "toelaatbaar": "ja" if toelaatbaar(metr, sn, b) else "nee",
                        **{k: r(metr[(sn, b)][k]) for k in KPI}})
            for o in ORGANISATIES:
                orgrows.append({**basis, "organisatie": o, "rij": f"{sid}|{b.kort}|{o}",
                                **{k: r(org[(sn, b)][k][o]) for k, *_ in ORG_METRICS}})
        for variant, b, mt in (("geen delen", None, geen_metr[sn]), ("nulmeting", NUL, metr[(sn, NUL)]),
                               ("beste", best, metr[(sn, best)])):
            geen.append(dict(sid=sid, scenario=sn, variant=variant, rij=f"{sid}|{variant}",
                             beleid="geen delen" if b is None else b.kort,
                             **{k: r(mt[k]) for k in [*KPI, *(f"chat_{o}_binnen_10s_pct" for o in ORGANISATIES)]}))
        for variant, b in (("nulmeting", NUL), ("beste", best), ("geen_delen", None)):
            m = geen_runs[sn] if b is None else runs[(sn, b)]
            ts = m.ts
            uren = [t.isoformat(timespec="minutes") for t in ts["tijd"][::4]]

            def per_uur(key):
                return np.array(ts[key]).reshape(-1, 4).mean(axis=1)

            reeksen = {"alle overheden": (per_uur("gpu_gebruik_t.o.v._nominaal_pct"),
                                          sum(per_uur(f"extern_{o}_ref_gpus") for o in ORGANISATIES), m.nominaal)}
            for o in ORGANISATIES:
                reeksen[o] = (per_uur(f"gebruik_{o}_pct"), per_uur(f"extern_{o}_ref_gpus"), m.orgs[o].ref_gpus)
            for o, (bez, ext, gpus) in reeksen.items():
                for u, bz, ex in zip(uren, bez, ext):
                    # gpus_in_gebruik: eigen referentie-GPU's in gebruik (bezetting x eigen capaciteit)
                    tijd.append(dict(sid=sid, variant=variant, beleid="geen delen" if b is None else b.kort, tijd=u, organisatie=o,
                                     bezetting_pct=r(bz, 1), gpus_in_gebruik=r(bz * gpus / 100, 2),
                                     extern_ref_gpus=r(ex, 3)))
    code = Path(__file__).read_text(encoding="utf-8")
    meta = [{"label": "dashboard_data.py", "value": code, "type": "code", "lang": "python"},
            {"label": "Model", "value": "beleidsmodel/model.py en experimenten.py, branch model_quintus"},
            {"label": "Invoer", "value": "beleidsmodel/data/vraag.csv.gz (synthetisch, week 1-7 maart 2027)"}]
    for naam, rows in (("kpi", kpi), ("org", orgrows), ("tijd", tijd), ("geen", geen)):
        (OUT / f"{naam}.json").write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False),
                                          encoding="utf-8")
        print(naam, len(rows))


if __name__ == "__main__":
    main()
