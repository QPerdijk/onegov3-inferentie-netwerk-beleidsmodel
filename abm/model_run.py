"""Start een reproduceerbare Mesa-run en exporteer samenvatting, tijdreeksen en auditbestanden.

Vanaf de repo-root: bash scripts/abm.sh run --mode compare
Een runmap bevat een bevroren kopie van alle invoer. Grote itemlogs worden gestreamd en gecomprimeerd.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import sys
import uuid
from contextlib import ExitStack
from pathlib import Path

import mesa
import yaml

from .model import DEFAULT_CONFIG, InferenceNetwork


def freeze_inputs(config_path: Path, destination: Path, max_share: float | None) -> Path:
    """Kopieer invoer en herschrijf paden, zodat een latere run dezelfde gegevens kan gebruiken."""
    config_path = config_path.resolve()
    config = yaml.safe_load(config_path.read_text())
    destination.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for key in ("network", "policy", "year", "planning", "demand"):
        source = (config_path.parent / config[key]).resolve()
        name = key + (".csv" if key == "demand" else ".yaml")
        data = source.read_bytes()
        (destination / name).write_bytes(data)
        hashes[key] = {"source": str(source), "sha256": hashlib.sha256(data).hexdigest()}
        config[key] = name
    if max_share is not None:
        # Een uniforme override is handig om het effect van het deelplafond te vergelijken.
        network = yaml.safe_load((destination / "network.yaml").read_text())
        for org in network["organisations"]:
            config.setdefault("organisations", {}).setdefault(org["id"], {})["max_share"] = max_share
    (destination / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
    (destination / "sources.json").write_text(json.dumps(hashes, indent=2))
    return destination / "config.yaml"


def run(config: Path, mode: str, hours: int | None, seed: int | None, out: Path) -> dict:
    """Stream item- en routeringsregels; houd alleen de open wachtrij in het geheugen."""
    out.mkdir()
    with ExitStack() as stack:
        writers = {}

        def sink(kind: str, row: dict):
            # De eerste regel bepaalt de kolommen. Lege logs krijgen geen bestand.
            if kind not in writers:
                handle = stack.enter_context(gzip.open(out / f"{kind}.csv.gz", "wt", newline="", encoding="utf-8"))
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writers[kind] = writer
            writers[kind].writerow(row)

        model = InferenceNetwork(config, mode=mode, seed=seed, sink=sink)
        horizon = model.year_hours if hours is None else hours
        if not 1 <= horizon <= model.year_hours:
            raise ValueError(f"hours moet tussen 1 en {model.year_hours} liggen")
        for _ in range(horizon):
            model.step()
        model.finish()
        summary = model.summary()
        summary["runtime"] = {"mesa": mesa.__version__, "python": sys.version.split()[0],
                              "seed": model.config["seed"] if seed is None else seed}
        summary["limitations"] = [
            "GESIMULEERD: geen echte GPU-, model- of HTTP-gatewayverbindingen.",
            "Uurresolutie: alle kwartierbundels binnen het uur komen aan het begin van dat uur aan.",
            "Eén Item per datasetrij per dag; een Item kan meerdere verzoeken bundelen.",
            "Eén uitvoerder per Item vanaf de eerste uitvoering; geen migratie van lopend werk.",
            "Wachttijdgemiddelden gelden alleen voor afgeronde verzoeken; open werk is apart vermeld.",
            "Onderhandeling is een configureerbare prijsformule, geen iteratief biedproces.",
            "Vier overheidsagents, één locatie per organisatie; geen commerciële of onderzoeksaanbieders.",
            "Geen automatische deadlinevoorrang; deadlines leiden tot rapportage, niet tot verwijderen.",
        ]
        (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
        model.datacollector.get_model_vars_dataframe().to_csv(out / "hours.csv", index=False)
        model.datacollector.get_agent_vars_dataframe().to_csv(out / "organisations-hourly.csv")
        for name, rows in (("settlement", summary["settlement"]), ("flows", summary["flows"]), ("groups", summary["groups"])):
            if rows:
                # Sommige telvelden komen alleen voor wanneer een gebeurtenis echt optrad.
                columns = list(dict.fromkeys(key for row in rows for key in row))
                with (out / f"{name}.csv").open("w", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=columns)
                    writer.writeheader()
                    writer.writerows(rows)
    return summary


def main():
    parser = argparse.ArgumentParser(description="GESIMULEERD Mesa-ABM van het Overheid Inferentie Netwerk")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--mode", choices=("local", "sharing", "compare"), default="compare")
    parser.add_argument("--hours", type=int, help="Kortere proefrun; standaard een volledig kalenderjaar")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--max-share", type=float, help="Uniform deelplafond als fractie, bijvoorbeeld 0.25")
    parser.add_argument("--out", type=Path, default=Path("results/abm") / ("run-" + uuid.uuid4().hex[:8]))
    args = parser.parse_args()
    if args.max_share is not None and not 0 <= args.max_share <= 1:
        parser.error("--max-share moet tussen 0 en 1 liggen")
    if args.out.exists():
        parser.error("Uitvoermap bestaat al. Kies een nieuwe --out om oude runs te behouden.")
    try:
        args.out.mkdir(parents=True)
        config = freeze_inputs(args.config, args.out / "inputs", args.max_share)
        modes = ("local", "sharing") if args.mode == "compare" else (args.mode,)
        comparison = {}
        print("GESIMULEERD: vier fictieve overheidsorganisaties, uurstappen, expliciete regels.", flush=True)
        for mode in modes:
            print(f"Rekenen: {mode} ...", flush=True)
            result = run(config, mode, args.hours, args.seed, args.out / mode)
            comparison[mode] = result["totals"]
            total = result["totals"]
            print(f"{mode}: {result['hours']} uur, {total['completed_items']:,} items klaar, "
                  f"{total['open_items']:,} open, {total['rejected_items']:,} geweigerd, "
                  f"EUR {total['federation_eur']:,.2f} onderling verrekend.", flush=True)
        (args.out / "comparison.json").write_text(json.dumps(comparison, indent=2))
        print(f"Resultaten: {args.out.resolve()}")
    except (OSError, ValueError, KeyError) as exc:
        # Een fout levert geen 'geslaagde run' op; het shellscript houdt de niet-nul exitcode.
        parser.exit(1, f"FAIL: {exc}\n")


if __name__ == "__main__":
    main()
