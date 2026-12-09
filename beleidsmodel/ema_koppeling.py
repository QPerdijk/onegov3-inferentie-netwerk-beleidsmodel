"""Koppeling met de EMA Workbench (XLRM): hefbomen testen over een ruimte van onzekerheden (GESIMULEERD).

    pip install ema_workbench
    python ema_koppeling.py --scenarios 60      # 60 steekproeven x 8 beleidsopties, horizon een week

X (onzekerheden): vraagfactor, piek bij de uitvoeringsorganisatie, aantal dagen uitval van het ministerie
L (hefbomen):     capaciteitsplafond, batchvenster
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
import pandas as pd  # noqa: E402
from ema_workbench import (CategoricalParameter, IntegerParameter, Model,  # noqa: E402
                           MultiprocessingEvaluator, RealParameter, Sample, ScalarOutcome,
                           ema_logging, perform_experiments)
from ema_workbench.analysis import feature_scoring  # noqa: E402

from model import Beleid, InferentieNetwerk, Scenario  # noqa: E402

HERE = Path(__file__).resolve().parent
UITKOMSTEN = {  # metric-sleutel -> (korte naam voor EMA, titel)
    "piekbelasting_pct": ("piek", "Piekbelasting [%]"),
    "piek_t.o.v._gemiddelde_pct": ("piek_gem", "Piek t.o.v. gemiddelde [%]"),
    "wachttijd_kritiek_s": ("wacht_kritiek", "Doorlooptijd kritiek [s]"),
    "wachttijd_interactief_min": ("wacht_interactief", "Doorlooptijd interactief [min]"),
    "gemiste_batch_deadlines": ("gemist", "Gemiste batch-deadlines [aantal]"),
    "aandeel_extern_tokens_pct": ("extern", "Aandeel tokens extern [%]"),
    "benutting_eigen_capaciteit_pct": ("benutting", "Benutting eigen capaciteit [%]"),
}


def picker(vraagfactor=1.0, piek_uitvoering=1.0, uitval_dagen=0, plafond=1.0, batchvenster=False,
           horizon=7):
    """Eén run van het model met platte argumenten, zoals de EMA Workbench die aanroept."""
    sc = Scenario("ema", vraagfactor=vraagfactor,
                  uitval=("ministerie", 1, 1 + uitval_dagen) if uitval_dagen else None,
                  piek=("uitvoering", "interactief", piek_uitvoering) if piek_uitvoering > 1.0 else None)
    m = InferentieNetwerk(Beleid(plafond=float(plafond), batchvenster=bool(batchvenster)), sc, horizon).run()
    mt = m.metrics()
    return {kort: mt[key] for key, (kort, _) in UITKOMSTEN.items()}


def ema_model() -> Model:
    model = Model("picker", function=picker)
    model.uncertainties = [RealParameter("vraagfactor", 0.8, 2.0),
                           RealParameter("piek_uitvoering", 1.0, 2.5),
                           IntegerParameter("uitval_dagen", 0, 4)]
    model.levers = [CategoricalParameter("plafond", [1.0, 0.8, 0.7, 0.5]),
                    CategoricalParameter("batchvenster", [False, True])]
    model.outcomes = [ScalarOutcome(kort) for kort, _ in UITKOMSTEN.values()]
    return model


def beleidsopties():
    return [Sample(f"{p:.0%} {'venster' if v else 'geen venster'}", plafond=p, batchvenster=v)
            for v, p in itertools.product([False, True], [1.0, 0.8, 0.7, 0.5])]


def figuren(experiments: pd.DataFrame, outcomes: dict, fig_dir: Path):
    fig_dir.mkdir(exist_ok=True)
    pols = list(dict.fromkeys(experiments["policy"]))
    # 1. Robuustheid: spreiding van elke uitkomst over alle onzekerheden, per beleidsoptie.
    fig, axes = plt.subplots(2, 4, figsize=(20, 8.5))
    for ax, (kort, titel) in zip(axes.flat, UITKOMSTEN.values()):
        data = [outcomes[kort][experiments["policy"] == p] for p in pols]
        ax.boxplot(data, orientation="horizontal", showfliers=False)
        ax.set_yticks(range(1, len(pols) + 1), pols, fontsize=8)
        ax.set_title(titel, fontsize=10)
        ax.grid(alpha=0.3, axis="x")
    ax = axes.flat[-1]
    kleuren = plt.cm.tab10(np.linspace(0, 1, len(pols)))
    for p, c in zip(pols, kleuren):
        sel = experiments["policy"] == p
        ax.scatter(outcomes["piek"][sel], outcomes["wacht_interactief"][sel], s=10, color=c, label=p)
    ax.set_xlabel("Piekbelasting [%]")
    ax.set_ylabel("Doorlooptijd interactief [min]")
    ax.set_yscale("log")
    ax.set_title("Afweging: piek tegenover wachttijd", fontsize=10)
    ax.legend(fontsize=6.5)
    fig.suptitle(f"EMA Workbench: {len(experiments) // len(pols)} onzekerheidsscenario's x {len(pols)} "
                 "beleidsopties (spreiding = robuustheid) - horizon week - GESIMULEERD", fontsize=12)
    fig.tight_layout()
    fig.savefig(fig_dir / "ema_1_robuustheid.png", dpi=100)
    plt.close(fig)
    # 2. Feature scoring: welke X en L verklaren elke uitkomst het meest?
    x = experiments[["vraagfactor", "piek_uitvoering", "uitval_dagen", "plafond", "batchvenster"]].copy()
    x["plafond"] = x["plafond"].astype(float)
    x["batchvenster"] = x["batchvenster"].astype(bool).astype(int)
    scores = feature_scoring.get_feature_scores_all(x, {k: np.asarray(v) for k, v in outcomes.items()})
    fig, ax = plt.subplots(figsize=(10, 4.5))
    im = ax.imshow(scores.values, cmap="viridis", aspect="auto")
    for i in range(scores.shape[0]):
        for j in range(scores.shape[1]):
            ax.text(j, i, f"{scores.values[i, j]:.2f}", ha="center", va="center",
                    color="white" if scores.values[i, j] < scores.values.max() * 0.6 else "black", fontsize=9)
    ax.set_xticks(range(scores.shape[1]), [UITKOMSTEN_TITEL[c] for c in scores.columns], rotation=25,
                  ha="right", fontsize=8)
    ax.set_yticks(range(scores.shape[0]), [f"{r} ({'L' if r in ('plafond', 'batchvenster') else 'X'})"
                                           for r in scores.index], fontsize=9)
    fig.colorbar(im, ax=ax, label="relatief belang")
    ax.set_title("Feature scoring (extra trees): welke onzekerheid (X) of hefboom (L) stuurt welke uitkomst",
                 fontsize=10)
    fig.tight_layout()
    fig.savefig(fig_dir / "ema_2_feature_scoring.png", dpi=110)
    plt.close(fig)


UITKOMSTEN_TITEL = {kort: titel for kort, titel in UITKOMSTEN.values()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", type=int, default=60)
    args = ap.parse_args()
    ema_logging.log_to_stderr(ema_logging.INFO)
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
