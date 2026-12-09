"""Draai alle scenario's x hefboomcombinaties (week en maand) en maak de figuren (GESIMULEERD).

    python experimenten.py            # alles: resultaten/*.csv en figuren/*.png
"""

from __future__ import annotations

import csv
import datetime as dt
import itertools
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from model import SLOT_S, Beleid, InferentieNetwerk, scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent
FIG = HERE / "figuren"
RES = HERE / "resultaten"
PLAFONDS = [1.0, 0.8, 0.7, 0.5]
VENSTERS = [False, True]
NULMETING = Beleid()
KERN = [Beleid(), Beleid(batchvenster=True), Beleid(plafond=0.7), Beleid(plafond=0.7, batchvenster=True)]
KLEUR = {Beleid().naam: "#444444", Beleid(batchvenster=True).naam: "#1b9e77",
         Beleid(plafond=0.7).naam: "#d95f02", Beleid(plafond=0.7, batchvenster=True).naam: "#7570b3"}
PLAFOND_KLEUR = {1.0: "#444444", 0.8: "#1f77b4", 0.7: "#d95f02", 0.5: "#d62728"}
METRICS = [  # (sleutel, titel, eenheid, richting)
    ("piek_t.o.v._gemiddelde_pct", "Piek t.o.v. gemiddelde", "%", "min"),
    ("piekbelasting_pct", "Piekbelasting (GPU-gebruik)", "%", "min"),
    ("wachttijd_kritiek_s", "Doorlooptijd kritiek", "s", "min"),
    ("wachttijd_interactief_min", "Doorlooptijd interactief", "min", "min"),
    ("gemiste_batch_deadlines", "Gemiste batch-deadlines", "aantal", "min"),
    ("aandeel_extern_tokens_pct", "Aandeel tokens extern", "%", "min"),
    ("benutting_eigen_capaciteit_pct", "Benutting eigen capaciteit", "%", "max"),
    ("aandeel_andere_overheid_tokens_pct", "Tokens bij andere overheid", "%", "info"),
]
SIM = "GESIMULEERD - fictieve data"


def beleiden():
    return [Beleid(plafond=p, batchvenster=v) for v, p in itertools.product(VENSTERS, PLAFONDS)]


def kort(b: Beleid) -> str:
    return f"{b.plafond:.0%} / {'venster' if b.batchvenster else 'geen venster'}" + (
        "  (nulmeting)" if b == NULMETING else "")


def draai_alles(horizon: int):
    runs = {}
    for sn, sc in scenarios(horizon).items():
        for b in beleiden():
            runs[(sn, b)] = InferentieNetwerk(b, sc, horizon).run()
    with (RES / f"metrics_{'week' if horizon == 7 else 'maand'}.csv").open("w", newline="") as fh:
        w = None
        for (sn, b), m in runs.items():
            METR[id(m)] = m.metrics()
            row = {"scenario": sn, "plafond": b.plafond, "batchvenster": b.batchvenster, **METR[id(m)]}
            if w is None:
                w = csv.DictWriter(fh, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
    return runs


METR: dict = {}


def uurgemiddelde(ts, key):
    x = np.array(ts[key])
    t = np.array(ts["tijd"])
    n = len(x) // 4
    return t[: n * 4: 4], x[: n * 4].reshape(n, 4).mean(axis=1)


def as_tijd(ax, horizon):
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1 if horizon == 7 else 3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d-%m"))
    ax.grid(alpha=0.3)


def fig_scenarios_nulmeting(runs, horizon, naam):
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(len(scen), 1, figsize=(13, 2.6 * len(scen)), sharex=True, sharey=True)
    for ax, sn in zip(axes, scen):
        m = runs[(sn, NULMETING)]
        t, y = uurgemiddelde(m.ts, "gpu_gebruik_t.o.v._nominaal_pct")
        stack = [uurgemiddelde(m.ts, f"gebruik_{k}_pct")[1] * _schaal(m) for k in ("kritiek", "interactief", "batch")]
        ax.stackplot(t, *stack, labels=["kritiek", "interactief", "batch"],
                     colors=["#e31a1c", "#1f78b4", "#e6ab02"], alpha=0.75)
        ax.plot(t, y, color="black", lw=0.8)
        mt = METR[id(m)]
        ax.set_title(f"{sn}: piek {mt['piekbelasting_pct']:.0f}%, piek/gemiddelde "
                     f"{mt['piek_t.o.v._gemiddelde_pct']:.0f}%, extern {mt['aandeel_extern_tokens_pct']:.1f}% tokens",
                     loc="left", fontsize=10)
        ax.set_ylabel("GPU-gebruik %")
        ax.set_ylim(0, 105)
        as_tijd(ax, horizon)
    axes[0].legend(loc="upper right", ncol=3, fontsize=8)
    fig.suptitle(f"Scenario's onder de nulmeting ({kort(NULMETING)}) - GPU-gebruik van alle overheden samen, "
                 f"uurgemiddelde - {SIM}", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=110)
    plt.close(fig)


def _schaal(m):
    """gebruik_<tier>_pct is t.o.v. beschikbare capaciteit; zet om naar nominale capaciteit (uitval)."""
    a = np.array(m.ts["gpu_gebruik_pct"])
    b = np.array(m.ts["gpu_gebruik_t.o.v._nominaal_pct"])
    r = np.divide(b, a, out=np.ones_like(a), where=a > 0)
    n = len(r) // 4
    return r[: n * 4].reshape(n, 4).mean(axis=1)


def fig_hefboom(runs, horizon, hefboom, naam):
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(len(scen), 1, figsize=(13, 2.6 * len(scen)), sharex=True, sharey=True)
    if hefboom == "plafond":
        varianten = [(Beleid(plafond=p), f"plafond {p:.0%}" + (" (nulmeting)" if p == 1 else ""),
                      PLAFOND_KLEUR[p]) for p in PLAFONDS]
    else:
        varianten = [(Beleid(), "batchvenster uit (nulmeting)", "#444444"),
                     (Beleid(batchvenster=True), "batchvenster aan", "#1b9e77")]
    for ax, sn in zip(axes, scen):
        for b, label, c in varianten:
            t, y = uurgemiddelde(runs[(sn, b)].ts, "gpu_gebruik_t.o.v._nominaal_pct")
            mt = METR[id(runs[(sn, b)])]
            ax.plot(t, y, color=c, lw=1.2, label=f"{label}: piek {mt['piekbelasting_pct']:.0f}%, "
                                                  f"piek/gem. {mt['piek_t.o.v._gemiddelde_pct']:.0f}%")
        ax.set_title(sn, loc="left", fontsize=10)
        ax.set_ylabel("GPU-gebruik %")
        ax.set_ylim(0, 105)
        ax.legend(loc="upper right", fontsize=7.5)
        as_tijd(ax, horizon)
    titel = ("Hefboom capaciteitsplafond (batchvenster uit)" if hefboom == "plafond"
             else "Hefboom batchvenster (plafond 100%)")
    fig.suptitle(f"{titel} - totaal GPU-gebruik overheden, uurgemiddelde - {SIM}", fontsize=11)
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=110)
    plt.close(fig)


def fig_metrics_heatmap(runs, horizon, naam):
    scen = list(scenarios(horizon))
    bel = beleiden()
    fig, axes = plt.subplots(2, 4, figsize=(20, 9))
    for ax, (key, titel, eenheid, richting) in zip(axes.flat, METRICS):
        data = np.array([[METR[id(runs[(sn, b)])][key] for sn in scen] for b in bel], dtype=float)
        cmap = {"min": "RdYlGn_r", "max": "RdYlGn", "info": "Blues"}[richting]
        # kleur per scenario-kolom geschaald: zo zie je per scenario welke hefboom het best scoort
        lo, hi = data.min(axis=0), data.max(axis=0)
        norm = np.divide(data - lo, hi - lo, out=np.full_like(data, 0.5), where=(hi - lo) > 1e-9)
        ax.imshow(norm, cmap=cmap, aspect="auto", vmin=0, vmax=1)
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                v = data[i, j]
                ax.text(j, i, f"{v:.0f}" if abs(v) >= 10 else f"{v:.1f}", ha="center", va="center", fontsize=8)
        ax.set_xticks(range(len(scen)), [s.split(" (")[0] for s in scen], rotation=20, fontsize=8)
        ax.set_yticks(range(len(bel)), [kort(b) for b in bel], fontsize=8)
        pijl = {"min": "lager is beter", "max": "hoger is beter", "info": "ter info"}[richting]
        ax.set_title(f"{titel} [{eenheid}]\n({pijl})", fontsize=10)
    fig.suptitle(f"Alle metrics: hefboomcombinatie (plafond / batchvenster) x scenario - horizon "
                 f"{'week' if horizon == 7 else 'maand'} - kleur per kolom (scenario) - {SIM}", fontsize=12)
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=100)
    plt.close(fig)


def dagreeksen(m: InferentieNetwerk):
    """Metrics per dag (of per uur voor gebruik)."""
    dagen = m.horizon_dagen
    wacht = {t: np.zeros(dagen) for t in ("kritiek", "interactief")}
    tok = {t: np.zeros(dagen) for t in ("kritiek", "interactief")}
    for i in m.done:
        if i.tier in wacht:
            d = int(i.arrival_s // 86400)
            wacht[i.tier][d] += (i.completed_s - i.arrival_s) * i.tokens
            tok[i.tier][d] += i.tokens
    w = {t: np.divide(wacht[t], tok[t], out=np.zeros(dagen), where=tok[t] > 0) for t in wacht}
    ext = np.array(m.ts["extern_tokens"]).reshape(dagen, 96).sum(axis=1)
    gemist = np.zeros(dagen)
    end_s = m.n_slots * SLOT_S
    for i in m.done + m.pending:
        if i.tier == "batch" and i.deadline_s < end_s:
            if i.completed_s is None or i.completed_s > i.deadline_s + 1:
                gemist[int(i.deadline_s // 86400)] += 1
    benut = np.array(m.ts["gpu_gebruik_t.o.v._nominaal_pct"]).reshape(dagen, 96).mean(axis=1)
    rij = np.array(m.ts["wachtrij_tokens"]).reshape(dagen, 96).max(axis=1)
    return {"Doorlooptijd kritiek [s]": w["kritiek"], "Doorlooptijd interactief [min]": w["interactief"] / 60,
            "Gemiste batch-deadlines, cumulatief [aantal]": np.cumsum(gemist),
            "Tokens naar extern per dag [mln]": ext / 1e6,
            "Benutting eigen capaciteit per dag [%]": benut,
            "Grootste wachtrij per dag [mln tokens]": rij / 1e6}


def fig_metrics_over_tijd(runs, horizon, naam):
    scen = list(scenarios(horizon))
    reeksen = {(sn, b): dagreeksen(runs[(sn, b)]) for sn in scen for b in KERN}
    keys = list(next(iter(reeksen.values())))
    fig, axes = plt.subplots(len(keys), len(scen), figsize=(5 * len(scen), 2.3 * len(keys)), sharex=True)
    start = runs[(scen[0], NULMETING)].start
    dagen = [start + dt.timedelta(days=d) for d in range(horizon)]
    for j, sn in enumerate(scen):
        for i, key in enumerate(keys):
            ax = axes[i, j]
            for b in KERN:
                ax.plot(dagen, reeksen[(sn, b)][key], marker="o", ms=2.5, lw=1.2, color=KLEUR[b.naam],
                        label=kort(b))
            if i == 0:
                ax.set_title(sn, fontsize=10)
            if j == 0:
                ax.set_ylabel(key, fontsize=8)
            as_tijd(ax, horizon)
            ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=7)
    fig.suptitle(f"Metrics over tijd per dag - vier hefboomcombinaties (plafond / batchvenster) - horizon "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=12)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=95)
    plt.close(fig)


def main():
    FIG.mkdir(exist_ok=True)
    RES.mkdir(exist_ok=True)
    for horizon, tag in ((7, "week"), (30, "maand")):
        runs = draai_alles(horizon)
        fig_scenarios_nulmeting(runs, horizon, f"{tag}_1_scenarios_nulmeting.png")
        fig_hefboom(runs, horizon, "plafond", f"{tag}_2_hefboom_plafond.png")
        fig_hefboom(runs, horizon, "batchvenster", f"{tag}_3_hefboom_batchvenster.png")
        fig_metrics_heatmap(runs, horizon, f"{tag}_4_metrics_alle_combinaties.png")
        fig_metrics_over_tijd(runs, horizon, f"{tag}_5_metrics_over_tijd.png")
        print(f"{tag}: {len(runs)} runs, figuren in {FIG.relative_to(HERE.parent)}")


if __name__ == "__main__":
    main()
