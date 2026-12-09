"""Draai alle scenario's x hefboomcombinaties (week en maand) en maak de figuren (GESIMULEERD).

    python experimenten.py            # resultaten/metrics_*.csv en figuren/*.png

Hefbomen: headroom (0/10/20/30%) x batchvenster (uit/aan) x groottebeleid (3) = 24 combinaties.
"""

from __future__ import annotations

import csv
import datetime as dt
import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import dataclasses  # noqa: E402

from model import GROOTTEBELEID, NORM_S, ORGANISATIES, Beleid, InferentieNetwerk, scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent
FIG = HERE / "figuren"
RES = HERE / "resultaten"
HEADROOMS = [0.0, 0.1, 0.2, 0.3]
NUL = Beleid()
KERN = [Beleid(), Beleid(headroom=0.2), Beleid(batchvenster=True),
        Beleid(headroom=0.2, batchvenster=True, grootte=2)]
KLEUR = ["#444444", "#1f77b4", "#1b9e77", "#d95f02"]
SIM = "GESIMULEERD - fictieve data"
# (sleutel, titel, eenheid, richting)  richting: -1 lager is beter, +1 hoger is beter, 0 ter info
METRICS = [
    ("p95_belasting_pct", "P95-belasting", "%", -1),
    ("piekbelasting_pct", "Piekbelasting", "%", -1),
    ("kwartieren_zonder_headroom_pct", "Org-kwartieren >90% vol", "%", -1),
    ("kritiek_binnen_5s_pct", "Kritiek binnen 5 s", "% tokens", +1),
    ("interactief_binnen_10s_pct", "Chat binnen 10 s", "% tokens", +1),
    ("wachttijd_interactief_p95_s", "Chat P95-wachttijd", "s", -1),
    ("gemiste_batch_deadlines", "Gemiste batch-deadlines", "aantal", -1),
    ("chat_gemeenten_binnen_10s_pct", "Chat gemeenten binnen 10 s", "% tokens", +1),
    ("aandeel_extern_tokens_pct", "Tokens extern", "%", -1),
    ("kosten_per_mld_tokens_eur", "Kosten per mld tokens", "EUR", -1),
    ("kosten_extern_eur", "Kosten extern", "EUR", -1),
    ("benutting_eigen_capaciteit_pct", "Benutting (24/7)", "%", +1),
    ("benutting_kantooruren_pct", "Benutting kantooruren", "%", 0),
]


def beleiden():
    return [Beleid(headroom=h, batchvenster=v, grootte=g)
            for v, g, h in itertools.product([False, True], range(3), HEADROOMS)]


def label(b: Beleid) -> str:
    return b.kort + ("  = nulmeting" if b == NUL else "")


def draai_alles(horizon: int):
    runs, metr = {}, {}
    for sn, sc in scenarios(horizon).items():
        for b in beleiden():
            m = InferentieNetwerk(b, sc, horizon).run()
            runs[(sn, b)], metr[(sn, b)] = m, m.metrics()
    with (RES / f"metrics_{'week' if horizon == 7 else 'maand'}.csv").open("w", newline="") as fh:
        w = None
        for (sn, b), mt in metr.items():
            row = {"scenario": sn, "headroom": b.headroom, "batchvenster": b.batchvenster,
                   "groottebeleid": GROOTTEBELEID[b.grootte], **mt}
            if w is None:
                w = csv.DictWriter(fh, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
    return runs, metr


def beste(metr, sn):
    """Laagste P95-belasting zonder dat chat, deadlines of extern slechter worden dan de nulmeting."""
    n = metr[(sn, NUL)]
    ok = [b for b in beleiden() if metr[(sn, b)]["interactief_binnen_10s_pct"] >= n["interactief_binnen_10s_pct"] - 0.5
          and metr[(sn, b)]["gemiste_batch_deadlines"] <= n["gemiste_batch_deadlines"]
          and metr[(sn, b)]["aandeel_extern_tokens_pct"] <= n["aandeel_extern_tokens_pct"] + 1.0]
    # Bij overbelasting is P95 overal 100%: dan beslist het aandeel kwartieren zonder headroom.
    return min(ok, key=lambda b: (round(metr[(sn, b)]["p95_belasting_pct"], 1),
                                  metr[(sn, b)]["kwartieren_zonder_headroom_pct"],
                                  -metr[(sn, b)]["interactief_binnen_10s_pct"]))


def uur(ts, key):
    x, t = np.array(ts[key]), np.array(ts["tijd"])
    n = len(x) // 4
    return t[: n * 4: 4], x[: n * 4].reshape(n, 4).mean(axis=1)


def as_tijd(ax, horizon):
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1 if horizon == 7 else 3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d-%m"))
    ax.grid(alpha=0.3)


def save(fig, naam, dpi=105):
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=dpi)
    plt.close(fig)


# ------------------------------------------------------------------------------------- figuren
def fig_tijdreeks(runs, metr, horizon, naam):
    """Gestapeld GPU-gebruik per categorie: nulmeting tegenover de beste combinatie, per scenario."""
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(len(scen), 2, figsize=(18, 2.7 * len(scen)), sharex=True, sharey=True)
    for i, sn in enumerate(scen):
        for j, b in enumerate([NUL, beste(metr, sn)]):
            ax, m, mt = axes[i, j], runs[(sn, b)], metr[(sn, b)]
            t = uur(m.ts, "gpu_gebruik_t.o.v._nominaal_pct")[0]
            stack = [uur(m.ts, f"gebruik_{k}_nominaal_pct")[1] for k in ("kritiek", "interactief", "batch")]
            ax.stackplot(t, *stack, labels=["kritiek", "interactief (chat)", "batch"],
                         colors=["#e31a1c", "#1f78b4", "#e6ab02"], alpha=0.8)
            ax.set_ylim(0, 105)
            ax.set_title(f"{sn} - {'NULMETING' if j == 0 else 'BESTE: ' + b.kort}\nP95 {mt['p95_belasting_pct']:.0f}%, "
                         f"piek {mt['piekbelasting_pct']:.0f}%, chat<10s {mt['interactief_binnen_10s_pct']:.1f}%, "
                         f"gemist {mt['gemiste_batch_deadlines']}, extern {mt['aandeel_extern_tokens_pct']:.1f}%",
                         loc="left", fontsize=9)
            as_tijd(ax, horizon)
            if j == 0:
                ax.set_ylabel("GPU-gebruik %")
    axes[0, 0].legend(loc="upper right", fontsize=8)
    fig.suptitle("GPU-gebruik van alle overheden per categorie (uurgemiddelde). Links nulmeting, rechts de "
                 f"combinatie met de laagste P95-belasting die chat, deadlines en extern niet verslechtert - {SIM}",
                 fontsize=11)
    save(fig, naam)


def fig_duurkromme(runs, metr, horizon, naam):
    """Belastingduurkromme: kwartieren gesorteerd van hoog naar laag. Piek-scheren is direct zichtbaar."""
    scen = list(scenarios(horizon))
    rijen = [("Headroom (venster uit, FIFO)", [(Beleid(headroom=h), f"headroom {h:.0%}") for h in HEADROOMS]),
             ("Batchvenster (headroom 0%, FIFO)", [(NUL, "venster uit"), (Beleid(batchvenster=True), "venster aan")]),
             ("Groottebeleid (venster aan, headroom 0%)",
              [(Beleid(batchvenster=True, grootte=g), GROOTTEBELEID[g]) for g in range(3)])]
    kleuren = ["#444444", "#1f77b4", "#d95f02", "#d62728"]
    fig, axes = plt.subplots(len(rijen), len(scen), figsize=(24, 11), sharey=True)
    for i, (titel, varianten) in enumerate(rijen):
        for j, sn in enumerate(scen):
            ax = axes[i, j]
            for (b, lab), c in zip(varianten, kleuren):
                g = np.sort(np.array(runs[(sn, b)].ts["gpu_gebruik_t.o.v._nominaal_pct"]))[::-1]
                x = np.arange(len(g)) / len(g) * 100
                ax.plot(x, g, color=c, lw=1.4, label=f"{lab}: P95 {metr[(sn, b)]['p95_belasting_pct']:.0f}%")
            ax.axvline(5, color="grey", ls=":", lw=0.8)
            ax.set_xlim(0, 60)
            ax.grid(alpha=0.3)
            ax.legend(fontsize=7)
            if i == 0:
                ax.set_title(sn, fontsize=10)
            if j == 0:
                ax.set_ylabel(f"{titel}\nGPU-gebruik %", fontsize=9)
            if i == len(rijen) - 1:
                ax.set_xlabel("% van de tijd dat de belasting minstens zo hoog is")
    fig.suptitle("Belastingduurkromme per hefboom (lijn bij 5% = P95). Een lagere, vlakkere kromme links = "
                 f"minder piekbelasting - horizon {'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=11)
    save(fig, naam)


def fig_scorekaart(metr, horizon, naam):
    """Waarde per metric (getal) en verbetering t.o.v. de nulmeting (kleur: groen beter, rood slechter)."""
    scen = list(scenarios(horizon))
    bel = beleiden()
    fig, axes = plt.subplots(3, 2, figsize=(26, 31))
    axes.flat[-1].axis("off")
    for ax, sn in zip(axes.flat, scen):
        n = metr[(sn, NUL)]
        best = beste(metr, sn)
        waarden = np.array([[metr[(sn, b)][k] for k, *_ in METRICS] for b in bel], dtype=float)
        kleur = np.zeros_like(waarden)
        for j, (k, _, _, richting) in enumerate(METRICS):
            # relatieve verandering t.o.v. de nulmeting; 30% beter/slechter = volle kleur
            kleur[:, j] = np.clip(richting * (waarden[:, j] - n[k]) / max(abs(n[k]), 1.0) / 0.3, -1, 1)
        ax.imshow(kleur, cmap="RdYlGn", vmin=-1, vmax=1, aspect="auto")
        for i in range(waarden.shape[0]):
            for j in range(waarden.shape[1]):
                v = waarden[i, j]
                ax.text(j, i, f"{v:.0f}" if abs(v) >= 100 else f"{v:.1f}", ha="center", va="center", fontsize=7.5,
                        fontweight="bold" if bel[i] == best else "normal")
        ax.set_xticks(range(len(METRICS)), [f"{t}\n[{e}]" for _, t, e, _ in METRICS], fontsize=7.5, rotation=30,
                      ha="right")
        ax.set_yticks(range(len(bel)), [label(b) + ("  << beste" if b == best else "") for b in bel], fontsize=7.5)
        ax.set_title(sn, fontsize=11)
    fig.suptitle("Scorekaart: alle 24 hefboomcombinaties (headroom | batchvenster | groottebeleid). Getal = waarde, "
                 "kleur = beter (groen) of slechter (rood) dan de nulmeting, volle kleur bij 30% verschil;\ngeel = geen "
                 f"verschil of ter info - vet = beste - horizon {'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(FIG / naam, dpi=90)
    plt.close(fig)


def fig_afweging(metr, horizon, naam):
    """Trade-off: piekbelasting tegen dienstverlening, met de Pareto-rand."""
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(1, len(scen), figsize=(26, 5.8))
    for ax, sn in zip(axes, scen):
        pts = [(metr[(sn, b)]["p95_belasting_pct"], metr[(sn, b)]["interactief_binnen_10s_pct"], b) for b in beleiden()]
        vmax = max(1.0, max(metr[(sn, c)]["aandeel_extern_tokens_pct"] for c in beleiden()))
        for x, y, b in pts:
            mt = metr[(sn, b)]
            sc = ax.scatter(x, y, s=30 + 25 * mt["gemiste_batch_deadlines"], c=[mt["aandeel_extern_tokens_pct"]],
                            cmap="viridis", vmin=0, vmax=vmax, marker="s" if b.batchvenster else "o",
                            edgecolor="black", lw=0.5)
        pareto = sorted([p for p in pts if not any(q[0] <= p[0] and q[1] >= p[1] and q[:2] != p[:2] for q in pts)],
                        key=lambda p: p[0])
        ax.plot([p[0] for p in pareto], [p[1] for p in pareto], color="red", lw=1, ls="--", label="Pareto-rand")
        best = beste(metr, sn)
        for x, y, b in pts:
            if b in (NUL, best):
                ax.annotate("nulmeting" if b == NUL else "beste", (x, y), textcoords="offset points", xytext=(6, 6),
                            fontsize=8, color="red")
        ax.set_xlabel("P95-belasting [%]  (lager = minder piek)")
        ax.set_title(sn, fontsize=10)
        ax.grid(alpha=0.3)
        fig.colorbar(sc, ax=ax, label="tokens extern [%]")
    axes[0].set_ylabel("Chat binnen 10 s [% tokens]  (hoger = beter)")
    axes[0].legend(fontsize=8)
    fig.suptitle("Afweging piek tegenover chat-snelheid. Vierkant = batchvenster aan, rond = uit; grootte van de "
                 f"stip = gemiste batch-deadlines; kleur = aandeel extern - {SIM}", fontsize=11)
    save(fig, naam)


def fig_wachttijd_cdf(runs, horizon, naam):
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(2, len(scen), figsize=(24, 8))
    for j, sn in enumerate(scen):
        for i, tier in enumerate(("interactief", "kritiek")):
            ax = axes[i, j]
            for b, c in zip(KERN, KLEUR):
                s = sorted(runs[(sn, b)].wacht[tier])
                w = np.array([x[0] for x in s])
                t = np.cumsum([x[1] for x in s])
                ax.plot(np.maximum(w, 0.01), t / t[-1] * 100, color=c, lw=1.3, label=label(b))
            ax.axvline(NORM_S[tier], color="red", ls="--", lw=0.8)
            ax.set_xscale("log")
            ax.set_xlim(0.01, 1e5)
            ax.set_ylim(0, 101)
            ax.grid(alpha=0.3, which="both")
            ax.set_title(f"{sn} - {'chat (interactief)' if tier == 'interactief' else 'kritiek'}", fontsize=9)
            if j == 0:
                ax.set_ylabel("% tokens klaar binnen x seconden")
            if i == 1:
                ax.set_xlabel("doorlooptijd [s] (log)")
    axes[0, 0].legend(fontsize=7)
    fig.suptitle(f"Verdeling van de doorlooptijd (rode lijn = norm: chat 10 s, kritiek 5 s) - {SIM}", fontsize=11)
    save(fig, naam)


def fig_dag_uur(runs, metr, horizon, naam):
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(2, len(scen), figsize=(24, 4 + horizon * 0.28))
    im = None
    for j, sn in enumerate(scen):
        for i, b in enumerate([NUL, beste(metr, sn)]):
            g = np.array(runs[(sn, b)].ts["gpu_gebruik_t.o.v._nominaal_pct"]).reshape(horizon, 24, 4).mean(axis=2)
            ax = axes[i, j]
            im = ax.imshow(g, cmap="magma_r", vmin=0, vmax=100, aspect="auto")
            start = runs[(sn, b)].start
            ax.set_yticks(range(horizon), [(start + dt.timedelta(days=d)).strftime("%a %d") for d in range(horizon)],
                          fontsize=6 if horizon > 7 else 8)
            ax.set_xticks(range(0, 24, 3), [f"{h:02d}" for h in range(0, 24, 3)], fontsize=8)
            ax.set_title(f"{sn}\n{'NULMETING' if i == 0 else 'BESTE: ' + b.kort}", fontsize=9)
            if i == 1:
                ax.set_xlabel("uur van de dag")
    fig.colorbar(im, ax=axes, label="GPU-gebruik %", shrink=0.6)
    fig.suptitle(f"Kalender van de belasting (dag x uur): waar zit de piek en waar is ruimte? - {SIM}", fontsize=11)
    fig.savefig(FIG / naam, dpi=100)
    plt.close(fig)


def dagreeksen(m: InferentieNetwerk):
    d = m.horizon_dagen
    uit = {}
    for tier, norm in (("kritiek", 5), ("interactief", 10)):
        tot, binnen = np.zeros(d), np.zeros(d)
        for w, t, dag, _ in m.wacht[tier]:
            tot[dag] += t
            binnen[dag] += t * (w <= norm)
        uit[f"{'Kritiek' if tier == 'kritiek' else 'Chat'} binnen {norm} s [% tokens]"] = \
            np.divide(binnen, tot, out=np.full(d, 100.0), where=tot > 0) * 100
    gemist = np.zeros(d)
    for j in m.gemiste_opdrachten():
        gemist[int(j.deadline_s // 86400)] += 1
    g = np.array(m.ts["gpu_gebruik_t.o.v._nominaal_pct"]).reshape(d, 96)
    uit["P95-belasting per dag [%]"] = np.percentile(g, 95, axis=1)
    uit["Benutting per dag [%]"] = g.mean(axis=1)
    uit["Gemiste batch-deadlines, cumulatief"] = np.cumsum(gemist)
    uit["Tokens extern per dag [mld]"] = np.array(m.ts["extern_tokens"]).reshape(d, 96).sum(axis=1) / 1e9
    return uit


def fig_over_tijd(runs, horizon, naam):
    scen = list(scenarios(horizon))
    reeksen = {(sn, b): dagreeksen(runs[(sn, b)]) for sn in scen for b in KERN}
    keys = list(next(iter(reeksen.values())))
    dagen = [runs[(scen[0], NUL)].start + dt.timedelta(days=d) for d in range(horizon)]
    fig, axes = plt.subplots(len(keys), len(scen), figsize=(5 * len(scen), 2.2 * len(keys)), sharex=True)
    for j, sn in enumerate(scen):
        for i, key in enumerate(keys):
            ax = axes[i, j]
            for b, c in zip(KERN, KLEUR):
                ax.plot(dagen, reeksen[(sn, b)][key], marker="o", ms=2.5, lw=1.2, color=c, label=label(b))
            if i == 0:
                ax.set_title(sn, fontsize=10)
            if j == 0:
                ax.set_ylabel(key, fontsize=8)
            as_tijd(ax, horizon)
            ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=7)
    fig.suptitle(f"Metrics per dag voor vier kerncombinaties - horizon {'week' if horizon == 7 else 'maand'} - {SIM}",
                 fontsize=12)
    fig.autofmt_xdate()
    save(fig, naam, dpi=95)


SOORT_KLEUR = {"eigen": "#4d4d4d", "andere overheid": "#1f77b4", "onderzoek-ai": "#2ca02c", "eu-cloud": "#d62728"}


def fig_kosten(runs, metr, horizon, naam):
    """Kosten per organisatie, naar wie het werk uitvoert (regel 10)."""
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(1, len(scen), figsize=(26, 5.5), sharey=True)
    orgs = list(ORGANISATIES)
    for ax, sn in zip(axes, scen):
        varianten = [(NUL, "nul"), (beste(metr, sn), "beste")]
        breedte = 0.38
        for v, (b, lab) in enumerate(varianten):
            k = runs[(sn, b)].kosten()
            onder = np.zeros(len(orgs))
            x = np.arange(len(orgs)) + (v - 0.5) * breedte
            for soort, c in SOORT_KLEUR.items():
                val = np.array([k[o][soort] for o in orgs])
                ax.bar(x, val, breedte * 0.95, bottom=onder, color=c, alpha=1 if v == 0 else 0.6,
                       label=soort if v == 0 else None, edgecolor="white", lw=0.5)
                onder += val
            for xi, tot in zip(x, onder):
                ax.text(xi, tot, f"{lab}\n{tot:,.0f}", ha="center", va="bottom", fontsize=7)
        ax.set_xticks(range(len(orgs)), orgs, fontsize=9)
        ax.set_title(f"{sn}\nbeste = {beste(metr, sn).kort}", fontsize=9)
        ax.grid(alpha=0.3, axis="y")
    axes[0].set_ylabel("kosten [EUR] over de horizon")
    axes[0].legend(fontsize=8, title="uitgevoerd door")
    fig.suptitle("Kosten per organisatie naar uitvoerder (overheid/onderzoek EUR 1,15 en eu-cloud EUR 4,50 per GPU-uur, "
                 f"demo-aannames). Links nulmeting, rechts (licht) beste combinatie - horizon "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=11)
    save(fig, naam)


def fig_capaciteit(naam):
    """Twee capaciteitsvragen (week): hoeveel extra GPU's heeft de uitvoeringsorganisatie nodig in de extreme
    aangifteperiode, en helpt een eigen middel-model de gemeenten?"""
    sc4 = scenarios(7)["S4 aangifte extreem (x2,5)"]
    s0 = scenarios(7)["S0 nulmeting"]
    extra = [0, 2, 4, 6, 8, 10, 12, 14, 16]
    varianten = [(NUL, "nulmeting"), (Beleid(headroom=0.2, batchvenster=True, grootte=2), "H20 | venster | klein1e+batch")]
    fig, axes = plt.subplots(1, 3, figsize=(20, 5.5))
    for (b, lab), c in zip(varianten, ["#444444", "#d95f02"]):
        res = [InferentieNetwerk(b, dataclasses.replace(sc4, extra_gpus=(("uitvoering", n),)), 7).run().metrics()
               for n in extra]
        axes[0].plot(extra, [r["chat_uitvoering_binnen_10s_pct"] for r in res], "o-", color=c, label=lab)
        axes[1].plot(extra, [r["max_achterstand_chat_kritiek_gpu_uur"] for r in res], "o-", color=c, label=lab)
    axes[0].axhline(95, color="red", ls="--", lw=0.8, label="doel 95%")
    axes[0].set_ylabel("chat uitvoering binnen 10 s [% tokens]")
    axes[1].set_ylabel("grootste achterstand chat + kritiek [ref-GPU-uur]")
    for ax in axes[:2]:
        ax.set_xlabel("extra GPU's bij de uitvoeringsorganisatie (nu 12, snelheid 1,25)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    axes[0].set_title("S4 aangifte extreem: wanneer is de piek haalbaar?", fontsize=10)
    axes[1].set_title("S4: onverwerkte chat/kritiek op het slechtste moment", fontsize=10)
    ax = axes[2]
    hs = HEADROOMS
    for mod, lab, c in [((), "gemeenten zonder middel (spec)", "#1f77b4"),
                        ((("gemeenten", "middel"),), "gemeenten met eigen middel-model", "#2ca02c")]:
        res = [InferentieNetwerk(Beleid(headroom=h), dataclasses.replace(s0, extra_modellen=mod), 7).run().metrics()
               for h in hs]
        ax.plot([h * 100 for h in hs], [r["chat_gemeenten_binnen_10s_pct"] for r in res], "o-", color=c, label=lab)
    ax.set_xlabel("headroom [%]")
    ax.set_ylabel("chat gemeenten binnen 10 s [% tokens]")
    ax.set_title("S0: chat van gemeenten (2 GPU's) - afhankelijk van anderen of eigen model?", fontsize=10)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.suptitle(f"Capaciteitsvragen (week) - {SIM}", fontsize=11)
    save(fig, naam)


def main():
    FIG.mkdir(exist_ok=True)
    RES.mkdir(exist_ok=True)
    for old in [*FIG.glob("week_*.png"), *FIG.glob("maand_*.png")]:
        old.unlink()
    for horizon, tag in ((7, "week"), (30, "maand")):
        runs, metr = draai_alles(horizon)
        fig_tijdreeks(runs, metr, horizon, f"{tag}_1_tijdreeks_nulmeting_vs_beste.png")
        fig_duurkromme(runs, metr, horizon, f"{tag}_2_belastingduurkromme.png")
        fig_scorekaart(metr, horizon, f"{tag}_3_scorekaart.png")
        fig_afweging(metr, horizon, f"{tag}_4_afweging_piek_vs_chat.png")
        fig_wachttijd_cdf(runs, horizon, f"{tag}_5_wachttijdverdeling.png")
        fig_dag_uur(runs, metr, horizon, f"{tag}_6_kalender_dag_x_uur.png")
        fig_over_tijd(runs, horizon, f"{tag}_7_metrics_per_dag.png")
        fig_kosten(runs, metr, horizon, f"{tag}_8_kosten_per_organisatie.png")
        for sn in scenarios(horizon):
            print(f"{tag} {sn}: beste = {beste(metr, sn).naam}", flush=True)
    fig_capaciteit("week_9_capaciteitsvragen.png")


if __name__ == "__main__":
    main()
