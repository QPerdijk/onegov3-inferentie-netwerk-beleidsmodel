"""Eenmalige, herhaalbare omzetting van bestaande fictieve invoer naar twee zelfstandige CSV's.

Dit script is geen runtime-afhankelijkheid van abm/. Het gebruikt de eerdere jaarberekening als bron.
Uitvoeren vanaf de repo-root met backend/.venv/bin/python scripts/export-abm-inputs.py --out <nieuwe-map>.
Bestaande uitvoer wordt nooit overschreven: later door het team gemaakte CSV's moeten behouden blijven.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.year import day_plan, load_config  # noqa: E402 - onafhankelijke eerdere jaarberekening.


def export(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    if any((destination / name).exists() for name in ("aanbieders.csv", "vraag.csv")):
        raise ValueError("Kies een nieuwe uitvoermap; bestaande CSV's worden niet overschreven")
    network = yaml.safe_load((ROOT / "data/network.yaml").read_text())
    policy = yaml.safe_load((ROOT / "data/policy.yaml").read_text())
    planning = yaml.safe_load((ROOT / "config/variants/batchplanning.yaml").read_text())["planning"]
    year = load_config()
    orgs = {o["id"]: o for o in network["organisations"]}
    models = {m["id"]: m for m in network["models"]}
    tiers = {t["id"]: t for t in policy["tiers"]}
    provider_rows = []
    for site in network["sites"]:
        window = site.get("availability", [])
        if len(window) > 1:
            raise ValueError("Het compacte CSV-schema ondersteunt nu één dagelijks venster per locatie")
        window = window[0] if window else {}
        provider_id = site["owner"] or site["id"]
        for model_id in site["models"]:
            model = models[model_id]
            provider_rows.append({
                "provider_id": provider_id, "name": site["name"],
                "role": orgs[provider_id]["role"] if provider_id in orgs else site["kind"],
                "kind": site["kind"], "gpus": site["gpus"], "speed_factor": site["speed_factor"],
                "model_id": model_id, "model_class": model["model_class"],
                "gpu_s_per_1k_in": model["gpu_s_per_1k_in"], "gpu_s_per_1k_out": model["gpu_s_per_1k_out"],
                "max_share": site["max_external_share"], "own_protection": 0.75,
                "fixed_eur_per_gpu_hour": "" if site["kind"] == "commercieel" else 0.15,
                "operating_eur_per_gpu_hour": "" if site["kind"] == "commercieel" else 1.0,
                "external_tariff_eur_per_gpu_hour": site["tariff_eur_per_gpu_hour"] if site["kind"] == "commercieel" else "",
                "kwh_per_gpu_hour": site["kwh_per_gpu_hour"],
                "accepts_data_classes": ";".join(site["accepts_from_others"]["data_classes"]),
                "accepts_urgencies": ";".join(site["accepts_from_others"]["tiers"]),
                "properties": ";".join(site["properties"]),
                "window_start_h": window.get("start", ""), "window_end_h": window.get("end", ""),
                "window_share": window.get("share", ""),
                "source": f"starter:data/network.yaml#sites/{site['id']};models/{model_id};ABM:agents.py/config.yaml@0bce4bb",
                "fact": "",
                "assumption": "Netwerk en prestaties zijn fictieve starterdata; eigenbescherming 0.75 en kostcomponenten 0.15/1.00 zijn door Codex bedachte demo-aannames, geen metingen. Extern commercieel tarief is fictieve starterprijs."
            })
    with (destination / "aanbieders.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(provider_rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(provider_rows)

    fields = ["record_type", "id", "date", "organisation", "urgency", "data_class", "task", "model_class",
              "priority", "hour", "requests", "tokens_in", "tokens_out", "max_delay_s", "factor", "description",
              "source", "fact", "assumption"]
    with (destination / "vraag.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        with (ROOT / "data/demand/werkdag.csv").open(newline="") as demand:
            for row in csv.DictReader(demand):
                count, tokens_in = int(row["requests"]), int(row["tokens_in"])
                rule = next(r for r in policy["task_models"] if r["task"] == row["task"]
                            and tokens_in/count <= r.get("max_tokens_in_per_request", float("inf")))
                delay = tiers[row["tier"]]["max_delay_s"]
                for deadline in planning["deadlines"]:
                    if all(row.get(k) == deadline[k] for k in ("org", "tier", "task", "data_class") if k in deadline):
                        delay = deadline["max_delay_h"] * 3600
                        break
                for cap in planning["max_delay_cap"]:
                    if cap["tier"] == row["tier"]:
                        delay = min(delay, cap["max_delay_h"] * 3600)
                writer.writerow({"record_type": "workload", "id": row["workload_id"], "organisation": row["org"],
                                 "urgency": row["tier"], "data_class": row["data_class"], "task": row["task"],
                                 "model_class": rule["model_class"], "priority": tiers[row["tier"]]["priority"],
                                 "hour": int(row["slot"])//4, "requests": count, "tokens_in": tokens_in,
                                 "tokens_out": row["tokens_out"], "max_delay_s": delay, "description": row["description"],
                                 "source": "starter:data/demand/werkdag.csv#"+row["workload_id"]+";data/policy.yaml#task_models/tiers;team:config/variants/batchplanning.yaml",
                                 "fact": "", "assumption": "Fictieve dagelijkse bundel; kwartier naar uur gegroepeerd op verzoek Bruce. Modelkeuze uit starterregels; deadlines uit eerdere teamvariant."})
        start = dt.date(year["year"], 1, 1)
        days = (dt.date(year["year"]+1, 1, 1)-start).days
        for index in range(days):
            day = start + dt.timedelta(days=index)
            plan = day_plan(day, year, list(orgs))
            for key, factor in plan["factors"].items():
                org, urgency = key.split("/")
                writer.writerow({"record_type": "day_factor", "id": day.isoformat()+"/"+key,
                                 "date": day.isoformat(), "organisation": org, "urgency": urgency, "factor": factor,
                                 "description": ";".join(plan["events"]),
                                 "source": "team:config/jaar.yaml;backend/app/year.py#day_plan",
                                 "fact": "Kalenderdatum "+day.isoformat()+"; "+plan["weekday"],
                                 "assumption": "Afgeronde dagfactor uit eerdere jaarmodel: groei, dagsoort, vakanties en organisatiepieken; hoogte is verzonnen, niet gemeten."})
    print(f"OK: twee CSV's geëxporteerd naar {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    export(args.out)
