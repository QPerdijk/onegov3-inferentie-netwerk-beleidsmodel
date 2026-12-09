"""Koppeling met de EMA Workbench (XLRM): hefbomen testen over een ruimte van onzekerheden (GESIMULEERD).

    pip install ema_workbench
    python ema_koppeling.py --scenarios 40      # 40 steekproeven x 24 beleidsopties, horizon een week

X (onzekerheden): vraagfactor 0,8-1,4, piek bij de uitvoeringsorganisatie, aantal dagen uitval van het ministerie
L (hefbomen):     headroom, batchvenster, groottebeleid
R (relaties):     model.InferentieNetwerk (de regels van de picker)
M (uitkomsten):   de metrics uit het governance-document
"""

from __future__ import annotations

import argparse
import itertools
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from ema_workbench import (CategoricalParameter, IntegerParameter, Model,  # noqa: E402
                           MultiprocessingEvaluator, RealParameter, Sample, ScalarOutcome,
                           ema_logging, perform_experiments)
from ema_workbench.analysis import feature_scoring  # noqa: E402

from model import Beleid, InferentieNetwerk, Scenario  # noqa: E402

HERE = Path(__file__).resolve().parent
UITKOMSTEN = {  # metric-sleutel -> (korte naam voor EMA, titel)
    "p95_belasting_pct": ("p95", "P95-belasting [%]"),
    "kwartieren_zonder_headroom_pct": ("vol", "Org-kwartieren >90% vol [%]"),
    "kritiek_binnen_5s_pct": ("kritiek_5s", "Kritiek binnen 5 s [% tokens]"),
    "interactief_binnen_10s_pct": ("chat_10s", "Chat binnen 10 s [% tokens]"),
    "gemiste_batch_deadlines": ("gemist", "Gemiste batch-deadlines [aantal]"),
    "aandeel_extern_tokens_pct": ("extern", "Tokens extern [%]"),
    "chat_gemeenten_binnen_10s_pct": ("chat_gem", "Chat gemeenten binnen 10 s [% tokens]"),
    "kosten_per_mld_tokens_eur": ("eur_mld", "Kosten per mld tokens [EUR]"),
    "benutting_eigen_capaciteit_pct": ("benutting", "Benutting (24/7) [%]"),
}
TITEL = {kort: titel for kort, titel in UITKOMSTEN.values()}
# Normen voor 'satisficing': een beleid slaagt in een scenario als alle normen gehaald worden (aanname).
NORMEN = {"chat_10s": (">=", 95.0), "kritiek_5s": (">=", 80.0), "gemist": ("<=", 2), "extern": ("<=", 5.0),
          "vol": ("<=", 20.0)}


def picker(vraagfactor=1.0, piek_uitvoering=1.0, uitval_dagen=0, headroom=0.0, batchvenster=False, grootte=0,
           horizon=7):
    """Eén run van het model met platte argumenten, zoals de EMA Workbench die aanroept."""
    sc = Scenario("ema", vraagfactor=vraagfactor,
                  uitval=("ministerie", 1, 1 + uitval_dagen) if uitval_dagen else None,
                  piek=("uitvoering", "interactief", piek_uitvoering) if piek_uitvoering > 1.0 else None)
    b = Beleid(headroom=float(headroom), batchvenster=bool(batchvenster), grootte=int(grootte))
    mt = InferentieNetwerk(b, sc, horizon).run().metrics()
    return {kort: mt[key] for key, (kort, _) in UITKOMSTEN.items()}


def ema_model() -> Model:
    model = Model("picker", function=picker)
    model.uncertainties = [RealParameter("vraagfactor", 0.8, 1.4),
                           RealParameter("piek_uitvoering", 1.0, 2.0),
                           IntegerParameter("uitval_dagen", 0, 4)]
    model.levers = [CategoricalParameter("headroom", [0.0, 0.1, 0.2, 0.3]),
                    CategoricalParameter("batchvenster", [False, True]),
                    CategoricalParameter("grootte", [0, 1, 2])]
    model.outcomes = [ScalarOutcome(kort) for kort, _ in UITKOMSTEN.values()]
    return model


def beleidsopties():
    return [Sample(Beleid(headroom=h, batchvenster=v, grootte=g).kort, headroom=h, batchvenster=v, grootte=g)
            for v, g, h in itertools.product([False, True], range(3), [0.0, 0.1, 0.2, 0.3])]


def slaagt(outcomes, idx):
    ok = np.ones(len(idx), dtype=bool)
    for k, (op, grens) in NORMEN.items():
        v = np.asarray(outcomes[k])[idx]
        ok &= v >= grens if op == ">=" else v <= grens
    return ok


def figuren(experiments, outcomes, fig_dir: Path):
    pols = list(dict.fromkeys(experiments["policy"]))
    n_sc = len(experiments) // len(pols)
    # 1. Robuustheid: spreiding van elke uitkomst over alle onzekerheden, per beleidsoptie.
    fig, axes = plt.subplots(2, 5, figsize=(30, 13))
    for ax, (kort, titel) in zip(axes.flat, [(k, TITEL[k]) for k in TITEL]):
        data = [np.asarray(outcomes[kort])[experiments["policy"] == p] for p in pols]
        ax.boxplot(data, orientation="horizontal", showfliers=False)
        ax.set_yticks(range(1, len(pols) + 1), pols, fontsize=7)
        ax.set_title(titel, fontsize=10)
        ax.grid(alpha=0.3, axis="x")
    # 2. Satisficing: in hoeveel % van de onzekere toekomsten haalt een beleid alle normen?
    ax = axes.flat[-1]
    pct = [100 * slaagt(outcomes, np.where(experiments["policy"] == p)[0]).mean() for p in pols]
    ax.barh(range(1, len(pols) + 1), pct, color=["#1b9e77" if v == max(pct) else "#999999" for v in pct])
    ax.set_yticks(range(1, len(pols) + 1), pols, fontsize=7)
    ax.set_xlim(0, 100)
    ax.set_title("Robuustheid: % toekomsten waarin ALLE normen gehaald worden\n"
                 + ", ".join(f"{k} {op} {g}" for k, (op, g) in NORMEN.items()), fontsize=8.5)
    ax.grid(alpha=0.3, axis="x")
    fig.suptitle(f"EMA Workbench: {n_sc} onzekerheidsscenario's x {len(pols)} beleidsopties "
                 "(headroom | batchvenster | groottebeleid) - spreiding = gevoeligheid voor onzekerheid - week - "
                 "GESIMULEERD", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(fig_dir / "ema_1_robuustheid.png", dpi=95)
    plt.close(fig)
    # 3. Feature scoring: welke X en L verklaren elke uitkomst het meest?
    x = experiments[["vraagfactor", "piek_uitvoering", "uitval_dagen", "headroom", "batchvenster", "grootte"]].copy()
    x["headroom"] = x["headroom"].astype(float)
    x["batchvenster"] = x["batchvenster"].astype(bool).astype(int)
    x["grootte"] = x["grootte"].astype(int)
    scores = feature_scoring.get_feature_scores_all(x, {k: np.asarray(v) for k, v in outcomes.items()})
    fig, ax = plt.subplots(figsize=(11, 5))
    im = ax.imshow(scores.values, cmap="viridis", aspect="auto")
    for i in range(scores.shape[0]):
        for j in range(scores.shape[1]):
            ax.text(j, i, f"{scores.values[i, j]:.2f}", ha="center", va="center",
                    color="white" if scores.values[i, j] < scores.values.max() * 0.6 else "black", fontsize=9)
    ax.set_xticks(range(scores.shape[1]), [TITEL[c] for c in scores.columns], rotation=25, ha="right", fontsize=8)
    ax.set_yticks(range(scores.shape[0]), [f"{r} ({'L' if r in ('headroom', 'batchvenster', 'grootte') else 'X'})"
                                           for r in scores.index], fontsize=9)
    fig.colorbar(im, ax=ax, label="relatief belang")
    ax.set_title("Feature scoring (extra trees): welke onzekerheid (X) of hefboom (L) stuurt welke uitkomst",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(fig_dir / "ema_2_feature_scoring.png", dpi=110)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", type=int, default=40)
    args = ap.parse_args()
    ema_logging.log_to_stderr(30)  # 30 = WARNING
    model = ema_model()
    with MultiprocessingEvaluator(model) as ev:  # werkt ook met SequentialEvaluator
        experiments, outcomes = perform_experiments(model, scenarios=args.scenarios,
                                                    policies=beleidsopties(), evaluator=ev)
    (HERE / "resultaten").mkdir(exist_ok=True)
    df = experiments.copy()
    for k, v in outcomes.items():
        df[k] = v
    df.to_csv(HERE / "resultaten" / "ema_experimenten.csv", index=False)
    figuren(experiments, outcomes, HERE / "figuren")


if __name__ == "__main__":
    main()
