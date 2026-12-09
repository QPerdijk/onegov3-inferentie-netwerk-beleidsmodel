"""Start een reproduceerbare Mesa-run en exporteer samenvatting, tijdreeksen en auditbestanden.

Vanaf de repo-root: bash scripts/abm.sh run --mode compare
HERKOMST: dit start-/exportbestand is door Codex geschreven voor de teamopdracht.
Het roept Mesa aan en schrijft CSV/JSON met standaard Python-libraries; geen gekopieerde startermotor.
Een runmap bevat een bevroren kopie van de twee invoer-CSV's. Grote itemlogs worden gestreamd en gecomprimeerd.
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

# Ook direct uitvoerbaar wanneer alleen deze map naar een andere machine wordt gekopieerd.
if __package__:
    from .model import DEFAULT_DATA_DIR, InferenceNetwork
else:
    from model import DEFAULT_DATA_DIR, InferenceNetwork


def freeze_inputs(data_dir: Path, destination: Path, max_share: float | None) -> Path:
    """Bewaar de twee gebruikte CSV's. Dit is mijn reproduceerbaarheidsvoorziening, geen startercode.

    Een uniforme deelplafond-override verandert alleen de overheidsregels in de uitvoerkopie.
    De bronbestanden worden niet aangepast; hashes verwijzen naar de originele invoer.
    """
    data_dir = data_dir.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    hashes = {}
    for name in ("aanbieders.csv", "vraag.csv"):
        source = data_dir / name
        data = source.read_bytes()
        (destination / name).write_bytes(data)
        hashes[name] = {"source": str(source), "sha256": hashlib.sha256(data).hexdigest()}
    if max_share is not None:
        path = destination / "aanbieders.csv"
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            fields, rows = reader.fieldnames, list(reader)
        for row in rows:
            if row["kind"] == "overheid":
                row["max_share"] = str(max_share)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    (destination / "sources.json").write_text(json.dumps(hashes, indent=2))
    return destination


def run(data_dir: Path, mode: str, hours: int | None, seed: int | None, out: Path) -> dict:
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

        model = InferenceNetwork(data_dir, mode=mode, seed=seed, sink=sink)
        horizon = model.year_hours if hours is None else hours
        if not 1 <= horizon <= model.year_hours:
            raise ValueError(f"hours moet tussen 1 en {model.year_hours} liggen")
        for _ in range(horizon * 3600 // model.slot_seconds):
            model.step()
        model.finish()
        summary = model.summary()
        summary["runtime"] = {"mesa": mesa.__version__, "python": sys.version.split()[0],
                              "seed": model.seed_value}
        summary["limitations"] = [
            "GESIMULEERD: geen echte GPU-, model- of HTTP-gatewayverbindingen.",
            "Uurstappen; alle bundels komen aan het uurbegin aan, individuele aankomsten zijn onbekend.",
            "Eén Item per datasetrij per dag; een Item kan meerdere verzoeken bundelen.",
            "Eén uitvoerder per Item vanaf de eerste uitvoering; geen migratie van lopend werk.",
            "Wachttijdgemiddelden gelden alleen voor afgeronde verzoeken; open werk is apart vermeld.",
            "Overheid/onderzoek rekenen aangenomen kosten door; commercieel gebruikt een fictief extern tarief.",
            "Vier afnemers met eigen vraag; onderzoek en commercieel zijn in deze dataset uitsluitend aanbieder.",
            "Vertragingsnormen gelden na het aankomstvenster; dit bewijst geen individuele seconden-SLA.",
            "Er zijn geen gemodelleerde model-laadtijden, VRAM-grenzen of netwerkvertragingen.",
            "Geen automatische deadlinevoorrang; deadlines leiden tot rapportage, niet tot verwijderen.",
        ]
        (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False))
        slots = model.datacollector.get_model_vars_dataframe()
        slots.to_csv(out / "slots.csv", index=False)
        # Uurtellers zijn rapportage; rekenwerk en tijdstippen blijven intern seconden.
        slots["hour"] = ((slots["elapsed_s"] - model.slot_seconds) // 3600).astype(int)
        slots.groupby("hour", as_index=False).last().to_csv(out / "hours.csv", index=False)
        agents = model.datacollector.get_agent_vars_dataframe().reset_index()
        agents.to_csv(out / "organisations-slots.csv", index=False)
        agents["hour"] = (((agents["Step"] - 1) * model.slot_seconds) // 3600).astype(int)
        sums = ("capacity_ref_gpu_seconds", "offered_ref_gpu_seconds", "shared_ref_gpu_seconds",
                "own_ref_gpu_seconds", "other_ref_gpu_seconds")
        aggregation = {key: "sum" for key in sums}
        aggregation.update(queue_items_before="max", queue_ref_gpu_seconds_before="max",
                           paid_eur_cumulative="last", received_eur_cumulative="last")
        hourly = agents.groupby(["organisation", "kind", "hour"], as_index=False).agg(aggregation)
        hourly.rename(columns={"queue_items_before": "queue_peak_items_before",
                               "queue_ref_gpu_seconds_before": "queue_peak_ref_gpu_seconds_before"}).to_csv(
                                   out / "organisations-hourly.csv", index=False)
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
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--mode", choices=("local", "federation", "sharing", "compare"), default="compare")
    parser.add_argument("--hours", type=int, help="Kortere proefrun; standaard een volledig kalenderjaar")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--max-share", type=float, help="Uniform deelplafond als fractie, bijvoorbeeld 0.25")
    parser.add_argument("--out", type=Path, default=DEFAULT_DATA_DIR / "results" / ("run-" + uuid.uuid4().hex[:8]))
    args = parser.parse_args()
    if args.max_share is not None and not 0 <= args.max_share <= 1:
        parser.error("--max-share moet tussen 0 en 1 liggen")
    if args.out.exists():
        parser.error("Uitvoermap bestaat al. Kies een nieuwe --out om oude runs te behouden.")
    try:
        args.out.mkdir(parents=True)
        data_dir = freeze_inputs(args.data_dir, args.out / "inputs", args.max_share)
        modes = ("local", "federation", "sharing") if args.mode == "compare" else (args.mode,)
        comparison = {}
        print("GESIMULEERD: overheid, onderzoek en commercieel; GPU-seconden en uurstappen.", flush=True)
        for mode in modes:
            print(f"Rekenen: {mode} ...", flush=True)
            result = run(data_dir, mode, args.hours, args.seed, args.out / mode)
            comparison[mode] = result["totals"]
            total = result["totals"]
            print(f"{mode}: {result['hours']} uur, {total['completed_items']:,} items klaar, "
                  f"{total['open_items']:,} open, {total['rejected_items']:,} geweigerd, "
                  f"EUR {total['federation_eur']:,.2f} binnen overheid, "
                  f"EUR {total['external_eur']:,.2f} extern.", flush=True)
        (args.out / "comparison.json").write_text(json.dumps(comparison, indent=2))
        print(f"Resultaten: {args.out.resolve()}")
    except (OSError, ValueError, KeyError) as exc:
        # Een fout levert geen 'geslaagde run' op; het shellscript houdt de niet-nul exitcode.
        parser.exit(1, f"FAIL: {exc}\n")


if __name__ == "__main__":
    main()
