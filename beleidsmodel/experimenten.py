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

from model import GROOTTEBELEID, NORM_S, ORGANISATIES, SLOT_S, Beleid, InferentieNetwerk, scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent
FIG = HERE / "figuren"
RES = HERE / "resultaten"
HEADROOMS = [0.0, 0.1, 0.2, 0.3]
NUL = Beleid()
GEEN = Beleid(delen=False)   # referentie zonder samenwerking ("ieder voor zich"); geen hefboomcombinatie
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


# Totaalscore voor de ranglijst: gelijk gewicht per metric (aanname). Per scenario geschaald op het
# bereik tussen de 24 combinaties: +1 = beste waarde, 0 = gelijk aan de nulmeting.
SCORE = [("p95_belasting_pct", -1), ("kwartieren_zonder_headroom_pct", -1), ("interactief_binnen_10s_pct", +1),
         ("chat_gemeenten_binnen_10s_pct", +1), ("kritiek_binnen_5s_pct", +1), ("gemiste_batch_deadlines", -1),
         ("aandeel_extern_tokens_pct", -1), ("kosten_per_mld_tokens_eur", -1)]
# Per organisatie: (sleutel, titel, richting)
ORG_METRICS = [
    ("bezetting_gem_pct", "Bezetting gemiddeld [% eigen GPU]", 0),
    ("bezetting_p95_pct", "Bezetting P95 [% eigen GPU]", -1),
    ("kwartieren_vol_pct", "Kwartieren >90% vol [%]", -1),
    ("chat_binnen_10s_pct", "Chat binnen 10 s [% tokens]", +1),
    ("kritiek_binnen_5s_pct", "Kritiek binnen 5 s [% tokens]", +1),
    ("gemiste_deadlines", "Gemiste batch-deadlines [aantal]", -1),
    ("tokens_bij_andere_overheid_pct", "Eigen tokens bij andere overheid [%]", 0),
    ("tokens_extern_pct", "Eigen tokens extern [%]", -1),
    ("netto_uitgeleend_gpu_uur", "Netto uitgeleend [GPU-uur]  (+ = helpt anderen)", 0),
    ("kosten_eur", "Kosten [EUR]", -1),
]
ORG_KLEUR = {"ministerie": "#1b9e77", "uitvoering": "#d95f02", "provincie": "#7570b3", "gemeenten": "#e7298a"}


def beleiden():
    return [Beleid(headroom=h, batchvenster=v, grootte=g)
            for v, g, h in itertools.product([False, True], range(3), HEADROOMS)]


def label(b: Beleid) -> str:
    return b.kort + ("  = nulmeting" if b == NUL else "")


def draai_alles(horizon: int):
    runs, metr, org = {}, {}, {}
    for sn, sc in scenarios(horizon).items():
        for b in beleiden():
            m = InferentieNetwerk(b, sc, horizon).run()
            runs[(sn, b)], metr[(sn, b)], org[(sn, b)] = m, m.metrics(), m.metrics_per_org()
    tag = "week" if horizon == 7 else "maand"
    with (RES / f"metrics_per_organisatie_{tag}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["scenario", "headroom", "batchvenster", "groottebeleid", "organisatie",
                    *[k for k, *_ in ORG_METRICS]])
        for (sn, b), om in org.items():
            for o in ORGANISATIES:
                w.writerow([sn, b.headroom, b.batchvenster, GROOTTEBELEID[b.grootte], o,
                            *[round(om[k][o], 3) for k, *_ in ORG_METRICS]])
    with (RES / f"metrics_{tag}.csv").open("w", newline="") as fh:
        w = None
        for (sn, b), mt in metr.items():
            row = {"scenario": sn, "headroom": b.headroom, "batchvenster": b.batchvenster,
                   "groottebeleid": GROOTTEBELEID[b.grootte], **mt}
            if w is None:
                w = csv.DictWriter(fh, fieldnames=list(row))
                w.writeheader()
            w.writerow(row)
    return runs, metr, org


def draai_geen_delen(horizon: int, metr):
    """Referentie zonder samenwerking per scenario, naast nulmeting en beste combinatie.

    Schrijft resultaten/geen_delen_<week|maand>.csv. Geeft (runs, metr, org) met sleutel scenario.
    """
    runs, gmetr, gorg = {}, {}, {}
    for sn, sc in scenarios(horizon).items():
        m = InferentieNetwerk(GEEN, sc, horizon).run()
        runs[sn], gmetr[sn], gorg[sn] = m, m.metrics(), m.metrics_per_org()
    tag = "week" if horizon == 7 else "maand"
    with (RES / f"geen_delen_{tag}.csv").open("w", newline="") as fh:
        w = None
        for sn in gmetr:
            for variant, mt in (("geen delen", gmetr[sn]), ("nulmeting", metr[(sn, NUL)]),
                                ("beste", metr[(sn, beste(metr, sn))])):
                row = {"scenario": sn, "variant": variant, **{k: round(v, 3) for k, v in mt.items()}}
                if w is None:
                    w = csv.DictWriter(fh, fieldnames=list(row))
                    w.writeheader()
                w.writerow(row)
    return runs, gmetr, gorg


def toelaatbaar(metr, sn, b) -> bool:
    """Geen verslechtering t.o.v. de nulmeting op chat, deadlines en extern (harde voorwaarden)."""
    n, m = metr[(sn, NUL)], metr[(sn, b)]
    return (m["interactief_binnen_10s_pct"] >= n["interactief_binnen_10s_pct"] - 0.5
            and m["gemiste_batch_deadlines"] <= n["gemiste_batch_deadlines"]
            and m["aandeel_extern_tokens_pct"] <= n["aandeel_extern_tokens_pct"] + 1.0)


def totaalscore(metr, sn) -> dict:
    """Gemiddelde geschaalde verbetering t.o.v. de nulmeting over de SCORE-metrics (-1..+1)."""
    bel = beleiden()
    score = {b: 0.0 for b in bel}
    for k, r in SCORE:
        v = {b: r * metr[(sn, b)][k] for b in bel}
        n, hi, lo = v[NUL], max(v.values()), min(v.values())
        for b in bel:
            if v[b] >= n:
                score[b] += (v[b] - n) / (hi - n) if hi - n > 1e-9 else 0.0
            else:
                score[b] -= (n - v[b]) / (n - lo) if n - lo > 1e-9 else 0.0
    return {b: sc / len(SCORE) for b, sc in score.items()}


def beste(metr, sn):
    """Hoogste totaalscore onder de toelaatbare combinaties (zie toelaatbaar en totaalscore)."""
    sc = totaalscore(metr, sn)
    ok = [b for b in beleiden() if toelaatbaar(metr, sn, b)]
    return max(ok, key=lambda b: (sc[b], -metr[(sn, b)]["p95_belasting_pct"]))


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
    fig, axes = plt.subplots(2, 2, figsize=(26, 21))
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


def fig_bezetting_org(runs, metr, horizon, naam):
    """Bezetting van de eigen GPU's per organisatie (uurgemiddelde): nulmeting tegenover beste combinatie."""
    scen = list(scenarios(horizon))
    orgs = list(ORGANISATIES)
    fig, axes = plt.subplots(len(scen), len(orgs), figsize=(24, 3 * len(scen)), sharex=True, sharey=True)
    for i, sn in enumerate(scen):
        best = beste(metr, sn)
        for j, o in enumerate(orgs):
            ax = axes[i, j]
            for b, c, lab in [(NUL, "#444444", "nulmeting"), (best, ORG_KLEUR[o], "beste: " + best.kort)]:
                t, y = uur(runs[(sn, b)].ts, f"gebruik_{o}_pct")
                gem = np.mean(runs[(sn, b)].ts[f"gebruik_{o}_pct"])
                ax.plot(t, y, color=c, lw=1.0 if b == NUL else 1.3, alpha=0.7 if b == NUL else 1.0,
                        label=f"{lab} (gem. {gem:.0f}%)")
            ax.axhline(90, color="red", ls=":", lw=0.8)
            ax.set_ylim(0, 105)
            ax.legend(fontsize=7, loc="upper right")
            as_tijd(ax, horizon)
            ax.tick_params(labelsize=7)
            if i == 0:
                ax.set_title(f"{o} ({ORGANISATIES[o][0]} GPU's x {ORGANISATIES[o][1]})", fontsize=11)
            if j == 0:
                ax.set_ylabel(f"{sn}\nbezetting %", fontsize=9)
    fig.suptitle("Bezetting van de eigen GPU-capaciteit per organisatie (eigen werk + werk voor anderen), uurgemiddelde. "
                 f"Grijs = nulmeting, kleur = beste combinatie; rode stippellijn = 90% - "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=11)
    fig.autofmt_xdate()
    save(fig, naam, dpi=95)


def fig_belasting_org(org, metr, horizon, naam):
    """Belasting per organisatie per scenario: gemiddeld, P95 en piek, nulmeting en beste combinatie."""
    scen = list(scenarios(horizon))
    orgs = list(ORGANISATIES)
    maten = [("bezetting_gem_pct", "gemiddeld"), ("bezetting_p95_pct", "P95"), ("bezetting_piek_pct", "piek"),
             ("kwartieren_vol_pct", "kwartieren >90% vol")]
    fig, axes = plt.subplots(1, len(maten), figsize=(24, 5.5), sharey=False)
    breedte = 0.8 / (2 * len(orgs))
    for ax, (k, titel) in zip(axes, maten):
        for si, sn in enumerate(scen):
            for v, b in enumerate([NUL, beste(metr, sn)]):
                for oi, o in enumerate(orgs):
                    x = si - 0.4 + (v * len(orgs) + oi + 0.5) * breedte
                    val = org[(sn, b)][k][o]
                    ax.bar(x, val, breedte * 0.95, color=ORG_KLEUR[o], alpha=1.0 if v == 0 else 0.5,
                           hatch=None if v == 0 else "//", edgecolor="white", lw=0.3,
                           label=(o if si == 0 and v == 0 else None))
                    ax.text(x, val, f"{val:.0f}", ha="center", va="bottom", fontsize=5.5, rotation=90)
        ax.set_xticks(range(len(scen)), [s.replace(" (", "\n(") for s in scen], fontsize=8)
        ax.set_title(f"Bezetting {titel} [%]", fontsize=10)
        ax.grid(alpha=0.3, axis="y")
    axes[0].legend(fontsize=8, title="links vol = nulmeting\nrechts gearceerd = beste", title_fontsize=7)
    fig.suptitle("Belasting per organisatie per scenario (t.o.v. de eigen GPU-capaciteit) - "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=11)
    save(fig, naam)


def fig_metrics_org(org, metr, horizon, naam):
    """Elke metric per organisatie (één lijn per organisatie) over alle 24 hefboomcombinaties, per scenario."""
    scen = list(scenarios(horizon))
    bel = sorted(beleiden(), key=lambda b: (b.batchvenster, b.grootte, b.headroom))
    x = np.arange(len(bel))
    fig, axes = plt.subplots(len(ORG_METRICS), len(scen), figsize=(26, 3.0 * len(ORG_METRICS)), sharex=True)
    for j, sn in enumerate(scen):
        best = beste(metr, sn)
        for i, (k, titel, _) in enumerate(ORG_METRICS):
            ax = axes[i, j]
            for o in ORGANISATIES:
                ax.plot(x, [org[(sn, b)][k][o] for b in bel], "o-", ms=2.5, lw=1.2, color=ORG_KLEUR[o], label=o)
            ax.axvline(bel.index(NUL), color="grey", lw=0.8)
            ax.axvline(bel.index(best), color="red", lw=0.8, ls="--")
            for g in range(1, 6):
                ax.axvline(g * 4 - 0.5, color="#dddddd", lw=0.6)
            ax.grid(alpha=0.3, axis="y")
            ax.tick_params(labelsize=7)
            if i == 0:
                ax.set_title(f"{sn}\n(grijs = nulmeting, rood = beste: {best.kort})", fontsize=9)
            if j == 0:
                ax.set_ylabel(titel, fontsize=8)
            if i == len(ORG_METRICS) - 1:
                ax.set_xticks(x, [b.kort for b in bel], rotation=90, fontsize=6.5)
    axes[0, 0].legend(fontsize=8, ncol=2)
    fig.suptitle("Metrics per organisatie voor alle hefboomcombinaties (x-as: headroom | batchvenster | groottebeleid, "
                 f"in blokken van 4 headroomwaarden) - {'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    fig.savefig(FIG / naam, dpi=80)
    plt.close(fig)


def fig_ranglijst(metr, horizon, naam):
    """Welke hefboomcombinatie presteert het best in welk scenario (totaalscore)."""
    scen = list(scenarios(horizon))
    bel = beleiden()
    sc = {sn: totaalscore(metr, sn) for sn in scen}
    gem = {b: np.mean([sc[sn][b] for sn in scen]) for b in bel}
    bel = sorted(bel, key=lambda b: -gem[b])
    data = np.array([[sc[sn][b] for sn in scen] + [gem[b]] for b in bel])
    fig, ax = plt.subplots(figsize=(13, 11))
    ax.imshow(data, cmap="RdYlGn", vmin=-0.6, vmax=0.6, aspect="auto")
    for i, b in enumerate(bel):
        for j in range(data.shape[1]):
            sn = scen[j] if j < len(scen) else None
            tekst = f"{data[i, j]:+.2f}"
            if sn and not toelaatbaar(metr, sn, b):
                tekst += " x"
            vet = sn is not None and b == beste(metr, sn)
            ax.text(j, i, tekst + (" *" if vet else ""), ha="center", va="center", fontsize=8,
                    fontweight="bold" if vet else "normal")
    ax.set_xticks(range(data.shape[1]), [s.replace(" (", "\n(") for s in scen] + ["gemiddeld\nover scenario's"],
                  fontsize=8)
    ax.set_yticks(range(len(bel)), [label(b) for b in bel], fontsize=8)
    ax.set_title("Ranglijst hefboomcombinaties: totaalscore = gemiddelde verbetering t.o.v. de nulmeting over\n"
                 "P95-belasting, kwartieren >90%, chat, chat gemeenten, kritiek, deadlines, extern en kosten (+1 = overal "
                 "de beste waarde).\n* = beste per scenario; x = verslechtert chat, deadlines of extern t.o.v. de "
                 f"nulmeting - {'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=9)
    fig.tight_layout()
    fig.savefig(FIG / naam, dpi=100)
    plt.close(fig)


KPI = [  # (sleutel, titel, eenheid, richting) voor het overzicht
    ("p95_belasting_pct", "P95-belasting", "%", -1),
    ("kwartieren_zonder_headroom_pct", "Kwartieren >90% vol", "%", -1),
    ("interactief_binnen_10s_pct", "Chat binnen 10 s", "%", +1),
    ("chat_gemeenten_binnen_10s_pct", "Chat gemeenten <10 s", "%", +1),
    ("kritiek_binnen_5s_pct", "Kritiek binnen 5 s", "%", +1),
    ("gemiste_batch_deadlines", "Gemiste deadlines", "aantal", -1),
    ("aandeel_extern_tokens_pct", "Tokens extern", "%", -1),
    ("kosten_totaal_eur", "Kosten", "EUR", -1),
]


def status(v, n, richting, eenheid):
    """Pijl en kleur voor de verandering t.o.v. de nulmeting."""
    drempel = 0.5 if eenheid in ("%", "aantal") else 0.01 * max(abs(n), 1)
    if richting == 0 or abs(v - n) <= drempel:
        return "=", "#888888"
    beter = (v - n) * richting > 0
    return ("beter" if beter else "slechter"), ("#1a9850" if beter else "#d73027")


def fig_overzicht(runs, metr, org, horizon, naam):
    """Eén pagina: per scenario de kerncijfers (nulmeting -> beste), de belasting over de week en per organisatie."""
    scen = list(scenarios(horizon))
    orgs = list(ORGANISATIES)
    fig = plt.figure(figsize=(26, 30))
    gs = fig.add_gridspec(6, len(scen), height_ratios=[1.25, 1.0, 1.0, 1.0, 1.0, 1.0], hspace=0.38, wspace=0.18)
    for j, sn in enumerate(scen):
        best = beste(metr, sn)
        n, b = metr[(sn, NUL)], metr[(sn, best)]
        # 1. kerncijfers
        ax = fig.add_subplot(gs[0, j])
        ax.axis("off")
        ax.set_title(f"{sn}\nbeste combinatie: {best.kort}", fontsize=12, fontweight="bold", loc="left")
        ax.text(0.00, 0.93, "metric", fontsize=9, color="#555555", transform=ax.transAxes)
        ax.text(0.50, 0.93, "nulmeting", fontsize=9, color="#555555", transform=ax.transAxes, ha="right")
        ax.text(0.72, 0.93, "beste", fontsize=9, color="#555555", transform=ax.transAxes, ha="right")
        for r, (k, titel, eenh, richting) in enumerate(KPI):
            y = 0.83 - r * 0.105
            woord, kleur = status(b[k], n[k], richting, eenh)
            fmt = (lambda v: f"{v:,.0f}") if eenh in ("EUR", "aantal") else (lambda v: f"{v:.1f}")
            ax.text(0.00, y, f"{titel} [{eenh}]", fontsize=10, transform=ax.transAxes)
            ax.text(0.50, y, fmt(n[k]), fontsize=10, transform=ax.transAxes, ha="right")
            ax.text(0.72, y, fmt(b[k]), fontsize=10, transform=ax.transAxes, ha="right", fontweight="bold")
            ax.text(0.76, y, woord, fontsize=10, transform=ax.transAxes, color=kleur, fontweight="bold")
        # 2. belasting over de week (alle overheden)
        ax = fig.add_subplot(gs[1, j])
        for bb, c, lab in [(NUL, "#999999", "nulmeting"), (best, "#d95f02", "beste")]:
            t, y = uur(runs[(sn, bb)].ts, "gpu_gebruik_t.o.v._nominaal_pct")
            ax.plot(t, y, color=c, lw=1.2, label=lab)
        ax.axhline(90, color="red", ls=":", lw=0.8)
        ax.set_ylim(0, 105)
        as_tijd(ax, horizon)
        ax.tick_params(labelsize=7)
        ax.set_title("GPU-belasting alle overheden [% van 27 ref-GPU's], uurgemiddelde", fontsize=9, loc="left")
        if j == 0:
            ax.legend(fontsize=8, loc="lower left")
        # 3. per organisatie: gemiddelde bezetting en kwartieren >90% vol
        ax = fig.add_subplot(gs[2, j])
        x = np.arange(len(orgs))
        for v, (bb, alpha, lab) in enumerate([(NUL, 0.45, "nulmeting"), (best, 1.0, "beste")]):
            gem = [org[(sn, bb)]["bezetting_gem_pct"][o] for o in orgs]
            vol = [org[(sn, bb)]["kwartieren_vol_pct"][o] for o in orgs]
            xs = x + (v - 0.5) * 0.38
            ax.bar(xs, gem, 0.36, color=[ORG_KLEUR[o] for o in orgs], alpha=alpha,
                   label=f"gem. bezetting ({lab})")
            ax.scatter(xs, vol, marker="v" if v == 0 else "D", color="black", s=25, zorder=3,
                       label=f"kwartieren >90% vol ({lab})")
            for xi, g in zip(xs, gem):
                ax.text(xi, g + 1, f"{g:.0f}", ha="center", fontsize=7)
        ax.set_xticks(x, orgs, fontsize=9)
        ax.set_ylim(0, 105)
        ax.grid(alpha=0.3, axis="y")
        ax.set_title("Per organisatie: balk = gemiddelde bezetting eigen GPU's [%] (licht = nulmeting),\n"
                     "zwart = % kwartieren boven 90%", fontsize=9, loc="left")
        if j == 0:
            ax.legend(fontsize=7, loc="upper left")
        # 4/5. GPU-belasting per organisatie over de week: nulmeting en beste combinatie
        for r, (bb, lab) in enumerate([(NUL, "nulmeting"), (best, f"beste: {best.kort}")]):
            ax = fig.add_subplot(gs[3 + r, j])
            for o in orgs:
                t, y = uur(runs[(sn, bb)].ts, f"gebruik_{o}_pct")
                ax.plot(t, y, color=ORG_KLEUR[o], lw=1.1, label=o)
            ax.axhline(90, color="red", ls=":", lw=0.8)
            ax.set_ylim(0, 105)
            as_tijd(ax, horizon)
            ax.tick_params(labelsize=7)
            ax.set_title(f"Per organisatie [% eigen GPU's], uurgem. - {lab}", fontsize=9, loc="left")
            if j == 0:
                ax.legend(fontsize=7, loc="lower left", ncol=2)
        # 6. extern ingekochte GPU-kracht per organisatie (onderzoek-ai + eu-cloud samen)
        ax = fig.add_subplot(gs[5, j])
        ymax = 1.0
        for o in orgs:
            for bb, ls, lw, alpha in [(NUL, "--", 0.9, 0.6), (best, "-", 1.3, 1.0)]:
                t, y = uur(runs[(sn, bb)].ts, f"extern_{o}_ref_gpus")
                ymax = max(ymax, y.max())
                ax.plot(t, y, color=ORG_KLEUR[o], ls=ls, lw=lw, alpha=alpha,
                        label=f"{o} ({'nulmeting' if bb == NUL else 'beste'})")
        totaal = {lab: sum(np.sum(runs[(sn, bb)].ts[f"extern_{o}_ref_gpus"]) for o in orgs) * SLOT_S / 3600
                  for lab, bb in (("nul", NUL), ("beste", best))}
        ax.set_ylim(0, ymax * 1.1)
        as_tijd(ax, horizon)
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.3)
        ax.set_title(f"Extern ingekocht (onderzoek-ai + eu-cloud) [ref-GPU's], uurgem.\nweektotaal: nulmeting "
                     f"{totaal['nul']:.0f}, beste {totaal['beste']:.0f} ref-GPU-uur  (- - nulmeting, — beste)",
                     fontsize=9, loc="left")
        if j == 0:
            ax.set_ylabel("ref-GPU's extern", fontsize=8)
            ax.legend([plt.Line2D([], [], color=ORG_KLEUR[o]) for o in orgs], orgs, fontsize=7, loc="upper left")
    fig.suptitle("OVERZICHT - een week per scenario: nulmeting (geen headroom, geen batchvenster, FIFO) tegenover de "
                 f"beste hefboomcombinatie - {SIM}", fontsize=14, fontweight="bold")
    fig.savefig(FIG / naam, dpi=90, bbox_inches="tight")
    plt.close(fig)


def schrijf_overzicht(metr, org, horizon, pad):
    """Dezelfde kerncijfers als markdown-tabel (resultaten/overzicht_week.md)."""
    scen = list(scenarios(horizon))
    regels = ["# Overzicht per scenario (week) - GESIMULEERD", "",
              "Nulmeting = headroom 0%, batchvenster uit, FIFO. Beste = hoogste totaalscore zonder verslechtering van "
              "chat, deadlines en extern (zie README).", ""]
    for sn in scen:
        best = beste(metr, sn)
        n, b = metr[(sn, NUL)], metr[(sn, best)]
        regels += [f"## {sn}", "", f"Beste combinatie: **{best.naam}**", "",
                   "| Metric | Nulmeting | Beste | |", "|---|---:|---:|---|"]
        for k, titel, eenh, richting in KPI:
            woord, _ = status(b[k], n[k], richting, eenh)
            regels.append(f"| {titel} [{eenh}] | {n[k]:,.1f} | {b[k]:,.1f} | {woord} |")
        regels += ["", "| Organisatie | Bezetting gem. (nul → beste) | Kwartieren >90% | Chat <10 s | Kritiek <5 s |",
                   "|---|---|---|---|---|"]
        for o in ORGANISATIES:
            on, ob = org[(sn, NUL)], org[(sn, best)]
            regels.append(f"| {o} | {on['bezetting_gem_pct'][o]:.0f} → {ob['bezetting_gem_pct'][o]:.0f}% | "
                          f"{on['kwartieren_vol_pct'][o]:.0f} → {ob['kwartieren_vol_pct'][o]:.0f}% | "
                          f"{on['chat_binnen_10s_pct'][o]:.0f} → {ob['chat_binnen_10s_pct'][o]:.0f}% | "
                          f"{on['kritiek_binnen_5s_pct'][o]:.0f} → {ob['kritiek_binnen_5s_pct'][o]:.0f}% |")
        regels.append("")
    pad.write_text("\n".join(regels), encoding="utf-8")


GEEN_KPI = [("p95_belasting_pct", "P95-belasting [%]"), ("kwartieren_zonder_headroom_pct", "Org-kwartieren >90% vol [%]"),
            ("interactief_binnen_10s_pct", "Chat binnen 10 s [% tokens]"),
            ("chat_gemeenten_binnen_10s_pct", "Chat gemeenten binnen 10 s [%]"),
            ("kritiek_binnen_5s_pct", "Kritiek binnen 5 s [% tokens]"), ("gemiste_batch_deadlines", "Gemiste deadlines"),
            ("aandeel_extern_tokens_pct", "Tokens extern [%]"), ("kosten_totaal_eur", "Kosten [EUR]")]
GEEN_KLEUR = {"geen delen": "#bbbbbb", "nulmeting": "#444444", "beste": "#1f77b4"}


def fig_geen_delen_gestapeld(runs, metr, geen_runs, horizon, naam):
    """Gestapeld GPU-gebruik per organisatie (+ extern): geen delen, nulmeting en beste combinatie."""
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(len(scen), 3, figsize=(20, 2.8 * len(scen)), sharex=True, sharey=True)
    for i, sn in enumerate(scen):
        for j, (titel, m) in enumerate([("geen delen (ieder voor zich)", geen_runs[sn]),
                                         ("nulmeting (delen zonder regels)", runs[(sn, NUL)]),
                                         ("beste: " + beste(metr, sn).kort, runs[(sn, beste(metr, sn))])]):
            ax = axes[i, j]
            lagen, t = [], None
            for o in ORGANISATIES:
                t, y = uur(m.ts, f"gebruik_{o}_pct")
                lagen.append(y * m.orgs[o].ref_gpus / 100)
            lagen.append(sum(uur(m.ts, f"extern_{o}_ref_gpus")[1] for o in ORGANISATIES))
            ax.stackplot(t, *lagen, colors=[*ORG_KLEUR.values(), "#999999"], alpha=0.85,
                         labels=[*ORGANISATIES, "extern ingekocht"])
            ax.axhline(m.nominaal, color="red", ls=":", lw=0.8)
            as_tijd(ax, horizon)
            ax.tick_params(labelsize=7)
            if i == 0:
                ax.set_title(titel, fontsize=11)
            else:
                ax.set_title(titel if j == 2 else "", fontsize=9)
            if j == 0:
                ax.set_ylabel(f"{sn}\nref-GPU's", fontsize=9)
    axes[0, 0].legend(fontsize=7, loc="upper left", ncol=2)
    fig.suptitle("Opgeteld GPU-gebruik per organisatie, uurgemiddelde: zonder samenwerking, delen zonder regels en "
                 f"de beste combinatie. Rode stippellijn = eigen capaciteit (27) - "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=11)
    fig.autofmt_xdate()
    save(fig, naam, dpi=90)


def fig_geen_delen_kpi(metr, geen_metr, horizon, naam):
    """Kerncijfers per scenario: geen delen, nulmeting en beste combinatie naast elkaar."""
    scen = list(scenarios(horizon))
    fig, axes = plt.subplots(2, 4, figsize=(22, 8))
    for ax, (k, titel) in zip(axes.flat, GEEN_KPI):
        for si, sn in enumerate(scen):
            for v, (var, mt) in enumerate([("geen delen", geen_metr[sn]), ("nulmeting", metr[(sn, NUL)]),
                                           ("beste", metr[(sn, beste(metr, sn))])]):
                x = si + (v - 1) * 0.27
                ax.bar(x, mt[k], 0.26, color=GEEN_KLEUR[var], label=var if si == 0 else None)
                ax.text(x, mt[k], f"{mt[k]:.0f}", ha="center", va="bottom", fontsize=7)
        ax.set_xticks(range(len(scen)), [s.split(" (")[0].replace(" ", "\n", 1) for s in scen], fontsize=8)
        ax.set_title(titel, fontsize=10)
        ax.grid(alpha=0.3, axis="y")
    axes[0, 0].legend(fontsize=8)
    fig.suptitle("Wat levert delen op? Geen delen (ieder voor zich) tegenover delen zonder regels (nulmeting) en de "
                 f"beste combinatie - {'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=12)
    save(fig, naam, dpi=90)


# (sleutel, label, eenheid, decimalen, richting: +1 hoger is beter, drempel voor "gelijk")
DRIE_KPI = [("p95_belasting_pct", "P95-belasting", "%", 0, -1, 0.5),
            ("kwartieren_zonder_headroom_pct", "Kwartieren >90% vol", "%", 0, -1, 0.5),
            ("interactief_binnen_10s_pct", "Chat <10 s", "%", 1, +1, 0.5),
            ("chat_gemeenten_binnen_10s_pct", "Chat gemeenten <10 s", "%", 1, +1, 0.5),
            ("kritiek_binnen_5s_pct", "Kritiek <5 s", "%", 1, +1, 0.5),
            ("gemiste_batch_deadlines", "Gemiste deadlines", "", 0, -1, 0),
            ("aandeel_extern_tokens_pct", "Tokens extern", "%", 1, -1, 0.1),
            ("kosten_totaal_eur", "Kosten", "EUR", 0, -1, 25)]


def fig_drie_varianten(sn, m_geen, m_nul, m_best, horizon, naam):
    """Eén scenario, drie varianten onder elkaar: geen delen, delen zonder regels, delen met regels."""
    varianten = [("1. Geen delen (ieder voor zich)", m_geen),
                 ("2. Delen zonder regels (nulmeting)", m_nul),
                 (f"3. Delen met regels (beste: {m_best.beleid.kort})", m_best)]
    fig, grid = plt.subplots(3, 2, figsize=(18, 11), gridspec_kw={"width_ratios": [3.2, 1.25]})
    axes = grid[:, 0]
    for ax in axes[1:]:
        ax.sharex(axes[0])
        ax.sharey(axes[0])
    ref = m_geen.metrics()
    for ax, tax, (titel, m) in zip(axes, grid[:, 1], varianten):
        tax.axis("off")
        lagen, t = [], None
        for o in ORGANISATIES:
            t, y = uur(m.ts, f"gebruik_{o}_pct")
            lagen.append(y * m.orgs[o].ref_gpus / 100)
        lagen.append(sum(uur(m.ts, f"extern_{o}_ref_gpus")[1] for o in ORGANISATIES))
        ax.stackplot(t, *lagen, colors=[*ORG_KLEUR.values(), "#999999"], alpha=0.85,
                     labels=[*ORGANISATIES, "extern ingekocht"])
        ax.axhline(m.nominaal, color="red", ls=":", lw=1)
        ax.text(t[0], m.nominaal + 0.5, f"eigen capaciteit overheden ({m.nominaal:.0f})", color="red", fontsize=8)
        if m.scen.uitval:
            o, van, tot = m.scen.uitval
            ax.axvspan(m.start + dt.timedelta(days=van), m.start + dt.timedelta(days=tot), color="#000", alpha=0.06)
            ax.text(m.start + dt.timedelta(days=van + 0.05), 1, f"uitval {o}", fontsize=8, color="#444")
        x, x0 = m.metrics(), ref
        cel, kleur = [], []
        for k, lab, eenh, d, richting, eps in DRIE_KPI:
            v = x[k]
            waarde = (f"EUR {v:,.0f}".replace(",", ".") if eenh == "EUR" else f"{v:.{d}f}{eenh}").replace(".", ",", 1 if eenh != "EUR" else 0)
            if m is m_geen:
                cel.append([lab, waarde, "referentie"])
                kleur.append(["#ffffff", "#ffffff", "#f2f2f2"])
                continue
            diff = v - x0[k]
            beter = diff * richting > eps
            slechter = diff * richting < -eps
            teken = "+" if diff > 0 else ("−" if diff < 0 else "±")
            dtxt = (f"{teken}EUR {abs(diff):,.0f}".replace(",", ".") if eenh == "EUR"
                    else f"{teken}{abs(diff):.{d}f}".replace(".", ",") + (" pp" if eenh == "%" else ""))
            c = "#c7e9c0" if beter else ("#fcbba1" if slechter else "#f2f2f2")
            cel.append([lab, waarde, dtxt if (beter or slechter) else "gelijk"])
            kleur.append(["#ffffff", c, c])
        tab = tax.table(cellText=cel, cellColours=kleur, colLabels=["", "waarde", "t.o.v. geen delen"],
                       colWidths=[0.44, 0.26, 0.30], bbox=[0.0, 0.0, 1.0, 1.0], cellLoc="right")
        tab.auto_set_font_size(False)
        tab.set_fontsize(8.5)
        for (r, c), cell in tab.get_celld().items():
            cell.set_edgecolor("#dddddd")
            cell.PAD = 0.04
            if c == 0:
                cell._loc = "left"
                cell.get_text().set_horizontalalignment("left")
            if r == 0:
                cell.set_text_props(fontweight="bold", color="#555555")
        ax.set_title(titel, loc="left", fontsize=12, fontweight="bold")
        ax.set_ylabel("referentie-GPU's in gebruik")
        as_tijd(ax, horizon)
    axes[0].legend(fontsize=8, loc="upper right", ncol=5)
    fig.suptitle(f"{sn}: opgeteld GPU-gebruik per organisatie (uurgemiddelde) - "
                 f"{'week' if horizon == 7 else 'maand'} - {SIM}", fontsize=13)
    fig.autofmt_xdate()
    fig.text(0.99, 0.01, "Groen = beter dan geen delen, rood = slechter, grijs = gelijk. pp = procentpunt.",
             ha="right", fontsize=9, color="#555555")
    for ax in axes[:-1]:
        ax.tick_params(labelbottom=False)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    fig.savefig(FIG / naam, dpi=100)
    plt.close(fig)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--maand", action="store_true", help="ook de horizon van een maand draaien")
    a = ap.parse_args()
    FIG.mkdir(exist_ok=True)
    RES.mkdir(exist_ok=True)
    for old in [*FIG.glob("week_*.png"), *FIG.glob("maand_*.png")]:
        old.unlink()
    for horizon, tag in [(7, "week")] + ([(30, "maand")] if a.maand else []):
        runs, metr, org = draai_alles(horizon)
        fig_overzicht(runs, metr, org, horizon, f"{tag}_00_OVERZICHT.png")
        schrijf_overzicht(metr, org, horizon, RES / f"overzicht_{tag}.md")
        fig_tijdreeks(runs, metr, horizon, f"{tag}_01_tijdreeks_nulmeting_vs_beste.png")
        fig_bezetting_org(runs, metr, horizon, f"{tag}_02_bezetting_per_organisatie.png")
        fig_belasting_org(org, metr, horizon, f"{tag}_03_belasting_per_organisatie_per_scenario.png")
        fig_ranglijst(metr, horizon, f"{tag}_04_ranglijst_hefbomen.png")
        fig_metrics_org(org, metr, horizon, f"{tag}_05_metrics_per_organisatie.png")
        fig_scorekaart(metr, horizon, f"{tag}_06_scorekaart.png")
        fig_duurkromme(runs, metr, horizon, f"{tag}_07_belastingduurkromme.png")
        fig_afweging(metr, horizon, f"{tag}_08_afweging_piek_vs_chat.png")
        fig_wachttijd_cdf(runs, horizon, f"{tag}_09_wachttijdverdeling.png")
        fig_dag_uur(runs, metr, horizon, f"{tag}_10_kalender_dag_x_uur.png")
        fig_over_tijd(runs, horizon, f"{tag}_11_metrics_per_dag.png")
        fig_kosten(runs, metr, horizon, f"{tag}_12_kosten_per_organisatie.png")
        geen_runs, geen_metr, _ = draai_geen_delen(horizon, metr)
        fig_geen_delen_gestapeld(runs, metr, geen_runs, horizon, f"{tag}_13_geen_delen_gestapeld.png")
        fig_geen_delen_kpi(metr, geen_metr, horizon, f"{tag}_14_geen_delen_kerncijfers.png")
        for sn in scenarios(horizon):
            fig_drie_varianten(sn, geen_runs[sn], runs[(sn, NUL)], runs[(sn, beste(metr, sn))], horizon,
                               f"{tag}_15_drie_varianten_{sn.split()[0]}.png")
        for sn in scenarios(horizon):
            print(f"{tag} {sn}: beste = {beste(metr, sn).naam}", flush=True)
        del runs


if __name__ == "__main__":
    main()
