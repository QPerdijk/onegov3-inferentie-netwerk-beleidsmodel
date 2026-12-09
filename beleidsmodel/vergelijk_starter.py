"""Vergelijk de invoer en uitkomsten van dit beleidsmodel met de startermotor (engine/) (GESIMULEERD).

Vereist dat engine/ geïnstalleerd is (pip install -e ../engine).  python vergelijk_starter.py
Schrijft figuren/vergelijking_starter.png.
"""

from __future__ import annotations

import csv
import gzip
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from model import ORGANISATIES, Beleid, InferentieNetwerk, scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent
SITE = {"ministerie": "min-rc1", "uitvoering": "uvo-rc1", "provincie": "prov-dc1", "gemeenten": "gem-shared"}
REF = {o: g * s for o, (g, s) in ORGANISATIES.items()}   # referentie-GPU's per organisatie
KLEUR = {"ministerie": "#1b9e77", "uitvoering": "#d95f02", "provincie": "#7570b3", "gemeenten": "#e7298a"}


def vraagprofiel(rows, tiers):
    d = defaultdict(float)
    for r in rows:
        if r["tier"] in tiers:
            d[(r["org"], int(r["slot"]) // 4)] += float(r["ref_gpu_seconds"])
    return {o: np.array([d[(o, h)] / (g * 3600) * 100 for h in range(24)]) for o, g in REF.items()}


def startermotor():
    from inferentienet import simulate  # noqa: F401  (engine/)
    import subprocess
    import sys
    out = Path(tempfile.mkdtemp())
    subprocess.run([sys.executable, "-m", "inferentienet.simulate", "--scenario", "werkdag",
                    "--mode", "coordinated", "--out", str(out)], check=True, capture_output=True,
                   cwd=HERE.parent / "engine")
    served, cap = defaultdict(Counter), {}
    for x in csv.DictReader((out / "sites.csv").open()):
        served[x["site"]][int(x["slot"]) // 4] += float(x["served_s"])
        cap[x["site"]] = float(x["capacity_s"]) * 4
    return {o: np.array([served[s][h] / cap[s] * 100 for h in range(24)]) for o, s in SITE.items()}


def main():
    start = list(csv.DictReader((HERE.parent / "data" / "demand" / "werkdag.csv").open()))
    nieuw = [r for r in csv.DictReader(gzip.open(HERE / "data" / "vraag.csv.gz", "rt")) if r["date"] == "2027-03-01"]
    m = InferentieNetwerk(Beleid(), scenarios(7)["S0 nulmeting"], 7).run()
    ons = {o: np.array(m.ts[f"gebruik_{o}_pct"]).reshape(-1, 4).mean(1) for o in ORGANISATIES}
    starter = startermotor()
    uren = np.arange(24)

    fig, axes = plt.subplots(2, 3, figsize=(19, 9.5))
    panelen = [
        (axes[0, 0], vraagprofiel(start, {"interactief"}), "A. VRAAG interactief / eigen capaciteit\nstarterdata werkdag.csv (= jullie figuur)"),
        (axes[0, 1], vraagprofiel(nieuw, {"interactief"}), "B. VRAAG interactief / eigen capaciteit\nonze data, maandag (zelfde invoer, ±10% ruis)"),
        (axes[0, 2], vraagprofiel(nieuw, {"interactief", "batch", "kritiek"}), "C. VRAAG alle categorieën / eigen capaciteit\nonze data, maandag (batches overdag ingediend)"),
        (axes[1, 0], starter, "D. UITGEVOERD per site - startermotor\nwerkdag, gecoördineerd (gemeenten-overloop naar anderen)"),
        (axes[1, 1], {o: v[:24] for o, v in ons.items()}, "E. UITGEVOERD per organisatie - ons model\nnulmeting, maandag (overloop naar anderen, max 100%)"),
    ]
    for ax, data, titel in panelen:
        for o, v in data.items():
            ax.plot(uren, v, marker="o", ms=3, color=KLEUR[o], label=f"{o}: piek {v.max():.0f}%, gem. {v.mean():.0f}%")
        ax.axhline(100, ls="--", color="grey")
        ax.set_title(titel, fontsize=10, loc="left")
        ax.set_xticks(range(0, 24, 4), [f"{h:02d}:00" for h in range(0, 24, 4)])
        ax.set_ylabel("% van eigen capaciteit")
        ax.legend(fontsize=7.5, loc="upper left")
        ax.grid(alpha=0.3)
    # F. Waar het weekgemiddelde vandaan komt
    g = np.array(m.ts["gpu_gebruik_t.o.v._nominaal_pct"])
    wd = g[: 5 * 96].reshape(5, 96)
    tot_s = sum(starter[o] * REF[o] for o in REF) / sum(REF.values())
    balken = [("ons: werkdag\n08-18", wd[:, 32:72].mean()), ("ons: werkdag\n00-06", wd[:, :24].mean()),
              ("ons: werkdag\n24 uur", wd.mean()), ("ons: weekend", g[5 * 96:].mean()),
              ("ons: week\n(= benutting)", g.mean()), ("starter: werkdag\n24 uur", tot_s.mean())]
    ax = axes[1, 2]
    kleuren = ["#bbbbbb"] * 4 + ["#d95f02", "#1f78b4"]
    ax.bar(range(len(balken)), [b[1] for b in balken], color=kleuren)
    for i, (_, v) in enumerate(balken):
        ax.text(i, v + 1, f"{v:.0f}%", ha="center", fontsize=9)
    ax.set_xticks(range(len(balken)), [b[0] for b in balken], fontsize=8)
    ax.set_ylabel("GPU-gebruik 4 overheden samen [%]")
    ax.set_ylim(0, 110)
    ax.set_title("F. Waarom de benutting per week laag is:\nnachten en weekend tellen mee", fontsize=10, loc="left")
    fig.suptitle("Vergelijking invoer en uitkomsten: beleidsmodel tegenover startermotor - GESIMULEERD", fontsize=12)
    fig.tight_layout()
    fig.savefig(HERE / "figuren" / "vergelijking_starter.png", dpi=105)
    print("figuren/vergelijking_starter.png")


if __name__ == "__main__":
    main()
