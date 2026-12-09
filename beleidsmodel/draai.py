"""De knoppen: draai één scenario met je eigen hefboomwaarden en vergelijk met de nulmeting (GESIMULEERD).

    python draai.py --scenario S2 --headroom 0.2 --batchvenster aan --grootte 2 --horizon week
    python draai.py --scenario S4 --extra-gpus-uitvoering 12 --horizon week
    python draai.py --scenario S0 --gemeenten-middel --headroom 0.1

Schrijft figuren/eigen_run.png en print alle metrics naast elkaar.
"""

from __future__ import annotations

import argparse
import dataclasses
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from experimenten import METRICS, as_tijd, uur  # noqa: E402
from model import Beleid, InferentieNetwerk, scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", default="S0", choices=["S0", "S1", "S2", "S3", "S4"])
    ap.add_argument("--headroom", type=float, default=0.0, help="vrij te houden deel, 0-0.3 (nulmeting 0)")
    ap.add_argument("--grootte", type=int, default=0, choices=[0, 1, 2],
                    help="groottebeleid: 0 geen, 1 klein eerst, 2 klein eerst + kleine batch direct")
    ap.add_argument("--extra-gpus-uitvoering", type=int, default=0, help="extra GPU's uitvoeringsorganisatie")
    ap.add_argument("--gemeenten-middel", action="store_true", help="geef gemeenten een eigen middel-model")
    ap.add_argument("--batchvenster", default="uit", choices=["aan", "uit"])
    ap.add_argument("--horizon", default="week", choices=["week", "maand"])
    ap.add_argument("--escalatie", type=float, default=0.5, help="escalatiedrempel batch (aanname 0.5)")
    ap.add_argument("--out", type=Path, default=HERE / "figuren" / "eigen_run.png")
    a = ap.parse_args()
    dagen = 7 if a.horizon == "week" else 30
    sc = next(v for k, v in scenarios(dagen).items() if k.startswith(a.scenario))
    eigen = Beleid(headroom=a.headroom, batchvenster=a.batchvenster == "aan", grootte=a.grootte,
                   escalatie_drempel=a.escalatie)
    sc_eigen = dataclasses.replace(sc, extra_gpus=(("uitvoering", a.extra_gpus_uitvoering),),
                                   extra_modellen=(("gemeenten", "middel"),) if a.gemeenten_middel else ())
    runs = {"nulmeting": InferentieNetwerk(Beleid(), sc, dagen).run(),
            "jouw keuze": InferentieNetwerk(eigen, sc_eigen, dagen).run()}
    mt = {k: m.metrics() for k, m in runs.items()}

    fig = plt.figure(figsize=(22, 8))
    ax = fig.add_subplot(2, 1, 1)
    for (naam, m), c in zip(runs.items(), ("#444444", "#d95f02")):
        t, y = uur(m.ts, "gpu_gebruik_t.o.v._nominaal_pct")
        ax.plot(t, y, color=c, lw=1.3, label=f"{naam}: piek {mt[naam]['piekbelasting_pct']:.0f}%")
    ax.set_ylabel("GPU-gebruik %")
    ax.set_ylim(0, 105)
    ax.legend(loc="upper right")
    as_tijd(ax, dagen)
    ax.set_title(f"{sc.naam} - jouw keuze: {eigen.naam} - GESIMULEERD", loc="left")
    for i, (key, titel, eenheid, _) in enumerate(METRICS):
        ax = fig.add_subplot(2, len(METRICS), len(METRICS) + i + 1)
        vals = [mt["nulmeting"][key], mt["jouw keuze"][key]]
        ax.bar(["nul", "keuze"], vals, color=["#444444", "#d95f02"])
        for x, v in enumerate(vals):
            ax.text(x, v, f"{v:.1f}", ha="center", va="bottom", fontsize=8)
        ax.set_title(f"{titel}\n[{eenheid}]", fontsize=8)
        ax.tick_params(labelsize=7)
    fig.tight_layout()
    a.out.parent.mkdir(exist_ok=True)
    fig.savefig(a.out, dpi=110)
    print(f"{'metric':40s} {'nulmeting':>12s} {'jouw keuze':>12s}")
    for key, titel, eenheid, _ in METRICS:
        print(f"{titel + ' [' + eenheid + ']':40s} {mt['nulmeting'][key]:12.1f} {mt['jouw keuze'][key]:12.1f}")
    print(f"Figuur: {a.out}")


if __name__ == "__main__":
    main()
