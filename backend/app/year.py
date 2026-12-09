"""Jaarmodel: de dagsimulatie van de starter-repo, 365 keer, met een kalender van aannames.

Elke dag van het jaar is de gewone werkdag (data/demand/werkdag.csv), vermenigvuldigd met factoren per
organisatie en urgentie uit config/jaar.yaml: groei, dagsoort (maandag, vrijdag, weekend, feestdag), seizoen
(vakanties) en pieken (wettelijke termijnen). Die factoren gaan als gewone 'demand_multiplier'-overlays de
simulator in, precies het mechanisme dat de starter voor zijn scenario's gebruikt. De router, de simulator en de
verrekening zijn ongewijzigd.

Vereenvoudiging: elke dag begint met lege wachtrijen. Werk dat na 8 uur doorlopen na middernacht nog niet klaar
is, telt als 'niet klaar' en schuift niet door naar de volgende dag. Zie docs/JAARMODEL.md.

Alles is GESIMULEERD en de factoren zijn AANNAMES.

Gebruik vanaf de opdrachtregel (in backend/):

    .venv/bin/python -m app.year                       # gecoördineerd, basisbeleid
    .venv/bin/python -m app.year --mode naive --variant basis --out ../results/jaar
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import threading
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import yaml
from inferentienet.simulate import run

from .variants import load_variant, planning_raw

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "config" / "jaar.yaml"
CACHE_DIR = ROOT / "results" / "jaar"
TIERS = ("kritiek", "interactief", "batch")
WEEKDAYS = ("ma", "di", "wo", "do", "vr", "za", "zo")
MONTHS = ("jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec")


class YearConfigError(ValueError):
    pass


# --- kalender -------------------------------------------------------------------------------------------


def easter(year: int) -> dt.date:
    """Eerste paasdag (Gregoriaanse kalender, anonieme algoritme van Meeus/Jones/Butcher)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return dt.date(year, month, day)


def holidays(year: int) -> dict[dt.date, str]:
    """Nederlandse feestdagen die in het jaarmodel kunnen meetellen."""
    e = easter(year)
    koningsdag = dt.date(year, 4, 27)
    if koningsdag.weekday() == 6:  # valt hij op zondag, dan op zaterdag 26 april
        koningsdag = dt.date(year, 4, 26)
    return {
        dt.date(year, 1, 1): "nieuwjaarsdag",
        e + dt.timedelta(days=1): "tweede-paasdag",
        koningsdag: "koningsdag",
        e + dt.timedelta(days=39): "hemelvaartsdag",
        e + dt.timedelta(days=50): "tweede-pinksterdag",
        dt.date(year, 12, 25): "eerste-kerstdag",
        dt.date(year, 12, 26): "tweede-kerstdag",
    }


# --- aannames -------------------------------------------------------------------------------------------


def load_config(path: Path = CONFIG_PATH) -> dict:
    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))
    for key in ("year", "growth", "day_types", "holidays", "seasons", "peaks"):
        if key not in cfg:
            raise YearConfigError(f"{path.name}: '{key}' ontbreekt")
    known = set(holidays(cfg["year"]).values())
    unknown = set(cfg["holidays"]) - known
    if unknown:
        raise YearConfigError(f"{path.name}: onbekende feestdag(en) {', '.join(sorted(unknown))}")
    for item in cfg["seasons"] + cfg["peaks"]:
        for key in ("id", "name", "from", "to", "tiers", "feit", "aanname"):
            if key not in item:
                raise YearConfigError(f"{path.name}: '{key}' ontbreekt bij {item.get('id', '?')}")
        start, end = _date(cfg["year"], item["from"]), _date(cfg["year"], item["to"])
        if end < start:
            raise YearConfigError(f"{path.name}: {item['id']} eindigt vóór het begint")
        for tier in item["tiers"]:
            if tier not in TIERS:
                raise YearConfigError(f"{path.name}: onbekende urgentie '{tier}' bij {item['id']}")
    return cfg


def _date(year: int, mmdd: str) -> dt.date:
    month, day = (int(x) for x in mmdd.split("-"))
    return dt.date(year, month, day)


def _factor(spec, day: dt.date, start: dt.date, end: dt.date) -> float:
    if isinstance(spec, dict):
        span = (end - start).days
        t = (day - start).days / span if span else 1.0
        return spec["factor_from"] + (spec["factor_to"] - spec["factor_from"]) * t
    return float(spec)


def day_plan(day: dt.date, cfg: dict, orgs: list[str]) -> dict:
    """De factoren voor één dag, per organisatie en urgentie, met de redenen erbij."""
    year = cfg["year"]
    free = {d: n for d, n in holidays(year).items() if n in cfg["holidays"]}
    if day in free:
        day_type = "feestdag"
    elif day.weekday() >= 5:
        day_type = "weekend"
    elif day.weekday() == 0:
        day_type = "maandag"
    elif day.weekday() == 4:
        day_type = "vrijdag"
    else:
        day_type = "werkdag"

    months_in = (day.month - 1) + (day.day - 1) / 31
    growth = (1 + cfg["growth"]["per_month"]) ** months_in
    factors = {(o, t): growth for o in orgs for t in TIERS}
    base = cfg["day_types"].get(day_type, {})
    for o in orgs:
        for t in TIERS:
            factors[(o, t)] *= float(base.get(t, 1.0))

    active: list[str] = []
    for item in cfg["seasons"] + cfg["peaks"]:
        start, end = _date(year, item["from"]), _date(year, item["to"])
        if not start <= day <= end:
            continue
        active.append(item["id"])
        targets = [item["org"]] if item.get("org") else orgs
        for o in targets:
            for t, spec in item["tiers"].items():
                factors[(o, t)] *= _factor(spec, day, start, end)
    return {
        "date": day.isoformat(),
        "weekday": WEEKDAYS[day.weekday()],
        "day_type": day_type,
        "holiday": free.get(day),
        "events": active,
        "growth": round(growth, 4),
        "factors": {f"{o}/{t}": round(v, 4) for (o, t), v in factors.items()},
    }


def overlays_for(plan: dict) -> list[dict]:
    out = []
    for key, factor in plan["factors"].items():
        if abs(factor - 1.0) < 1e-9:
            continue
        org, tier = key.split("/")
        out.append({"type": "demand_multiplier", "org": org, "tier": tier, "start": 0, "end": 24, "factor": factor})
    return out


# --- simulatie ------------------------------------------------------------------------------------------


def _simulate_day(args: tuple) -> dict:
    """Eén dag simuleren. Draait in een apart proces; alleen eenvoudige gegevens gaan heen en weer.

    args = (variant, mode, plan) of (variant, mode, plan, carry_in): carry_in is het werk dat de vorige dag
    doorschoof (alleen bij een variant met planning.carry_over_tiers)."""
    variant, mode, plan = args[:3]
    carry_in = args[3] if len(args) > 3 else None
    _, _, world = load_variant(variant)
    scenario = {
        "id": f"jaar-{plan['date']}",
        "name": f"Jaarmodel {plan['date']}",
        "description": "Gewone werkdag met de factoren uit config/jaar.yaml",
        "demand": "demand/werkdag.csv",
        "overlays": overlays_for(plan),
    }
    result = run(world, scenario["id"], mode, scenario=scenario, carry_in=carry_in)
    s = result.summary
    demand: dict[str, float] = defaultdict(float)
    for key, v in s["org_tier"].items():
        demand[key.split("/")[0]] += v["gpu_hours_ref"]
    t = s["totals"]
    return {
        **{k: plan[k] for k in ("date", "weekday", "day_type", "holiday", "events", "growth")},
        "demand_gpu_hours": {k: round(v, 3) for k, v in demand.items()},
        "gpu_hours": t["gpu_hours_ref"],
        "chunks": t["chunks"],
        "mean_delay_s": t["mean_delay_s"],
        "within_norm_share": t["within_norm_share"],
        "migrated_work_share": t["migrated_work_share"],
        "federation_eur": t["federation_eur"],
        "external_eur": t["external_eur"],
        "deferred_chunks": t["deferred_chunks"],
        "unfinished_chunks": t["unfinished_chunks"],
        "carried_in_chunks": t.get("carried_in_chunks", 0),
        "carried_out_chunks": t.get("carried_out_chunks", 0),
        "_carry_out": result.carry_out,
        "org_tier": {
            k: {"gpu_hours": v["gpu_hours_ref"], "mean_delay_s": v["mean_delay_s"], "within_norm_share": v["within_norm_share"],
                "unfinished_chunks": v["unfinished_chunks"]}
            for k, v in s["org_tier"].items()
        },
        "sites": {
            k: {"utilisation": v["utilisation"], "own_users_within_norm_share": v["own_users_within_norm_share"]}
            for k, v in s["sites"].items()
        },
        "net_eur": {k: v["net_eur"] for k, v in s["settlement"].items()},
    }


def _weighted(rows: list[dict], key: str, weight: str = "gpu_hours") -> float | None:
    pairs = [(r[key], r[weight]) for r in rows if r[key] is not None and r[weight]]
    total = sum(w for _, w in pairs)
    return round(sum(v * w for v, w in pairs) / total, 4) if total else None


def _aggregate(rows: list[dict]) -> dict:
    orgs = sorted({o for r in rows for o in r["demand_gpu_hours"]})
    org_tier_keys = sorted({k for r in rows for k in r["org_tier"]})
    org_tier = {}
    for key in org_tier_keys:
        sub = [r["org_tier"][key] | {"gpu_hours_w": r["org_tier"][key]["gpu_hours"]} for r in rows if key in r["org_tier"]]
        org_tier[key] = {
            "gpu_hours": round(sum(x["gpu_hours"] for x in sub), 2),
            "mean_delay_s": _weighted(sub, "mean_delay_s", "gpu_hours_w"),
            "within_norm_share": _weighted(sub, "within_norm_share", "gpu_hours_w"),
            "unfinished_chunks": sum(x.get("unfinished_chunks", 0) for x in sub),
        }
    return {
        "days": len(rows),
        "gpu_hours": round(sum(r["gpu_hours"] for r in rows), 2),
        "demand_gpu_hours": {o: round(sum(r["demand_gpu_hours"].get(o, 0.0) for r in rows), 2) for o in orgs},
        "mean_delay_s": _weighted(rows, "mean_delay_s"),
        "within_norm_share": _weighted(rows, "within_norm_share"),
        "migrated_work_share": _weighted(rows, "migrated_work_share"),
        "federation_eur": round(sum(r["federation_eur"] for r in rows), 2),
        "external_eur": round(sum(r["external_eur"] for r in rows), 2),
        "deferred_chunks": sum(r["deferred_chunks"] for r in rows),
        "unfinished_chunks": sum(r["unfinished_chunks"] for r in rows),
        "days_with_unfinished": sum(1 for r in rows if r["unfinished_chunks"]),
        "carried_out_chunks": sum(r.get("carried_out_chunks", 0) for r in rows),
        "days_with_carry_out": sum(1 for r in rows if r.get("carried_out_chunks")),
        "net_eur": {o: round(sum(r["net_eur"].get(o, 0.0) for r in rows), 2) for o in orgs},
        "org_tier": org_tier,
    }


def _cache_key(variant: str, mode: str, cfg_text: str) -> str:
    network_raw, policy_raw, _ = load_variant(variant)
    engine = b"".join((ROOT / "engine" / "inferentienet" / f).read_bytes() for f in ("simulate.py", "router.py", "model.py"))
    blob = json.dumps([variant, mode, cfg_text, network_raw, policy_raw, planning_raw(variant)], sort_keys=True).encode() + engine
    return hashlib.sha256(blob + (ROOT / "backend" / "app" / "year.py").read_bytes()).hexdigest()[:16]


_lock = threading.Lock()


def run_year(variant: str = "basis", mode: str = "coordinated", workers: int | None = None, use_cache: bool = True) -> dict:
    """Simuleer het hele jaar. Het resultaat wordt in results/jaar/ bewaard, zodat het daarna direct laadt."""
    cfg_text = CONFIG_PATH.read_text(encoding="utf-8")
    cfg = load_config()
    key = _cache_key(variant, mode, cfg_text)
    cache = CACHE_DIR / f"{variant}-{mode}-{key}.json"
    with _lock:
        if use_cache and cache.exists():
            return json.loads(cache.read_text(encoding="utf-8"))
        _, _, world = load_variant(variant)
        orgs = list(world.network.organisations)
        year = cfg["year"]
        days = [dt.date(year, 1, 1) + dt.timedelta(days=i) for i in range((dt.date(year + 1, 1, 1) - dt.date(year, 1, 1)).days)]
        plans = [day_plan(d, cfg, orgs) for d in days]
        jobs = [(variant, mode, p) for p in plans]
        with ProcessPoolExecutor(max_workers=workers or os.cpu_count()) as pool:
            rows = list(pool.map(_simulate_day, jobs, chunksize=8))
        # Doorschuiven (alleen bij een variant met planning.carry_over_tiers): een dag die werk van de vorige
        # dag erft, wordt opnieuw gerekend, in volgorde. Een dag zonder geërfd werk klopt al uit de eerste ronde.
        for i in range(1, len(rows)):
            if rows[i - 1]["_carry_out"]:
                rows[i] = _simulate_day((variant, mode, plans[i], rows[i - 1]["_carry_out"]))
        left_at_year_end = len(rows[-1]["_carry_out"]) if rows else 0
        for r in rows:
            r.pop("_carry_out", None)
        months = []
        for m in range(1, 13):
            sub = [r for r in rows if int(r["date"][5:7]) == m]
            months.append({"month": m, "label": MONTHS[m - 1], **_aggregate(sub)})
        result = {
            "year": year,
            "variant": variant,
            "mode": mode,
            "cache_key": key,
            "assumptions": cfg,
            "holidays": {d.isoformat(): n for d, n in holidays(year).items() if n in cfg["holidays"]},
            "days": rows,
            "months": months,
            "total": _aggregate(rows) | {"left_at_year_end_chunks": left_at_year_end},
            "planning": planning_raw(variant),
            "simulated": "Alles is gesimuleerd: fictieve organisaties, capaciteit en vraag; de factoren zijn aannames.",
        }
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        return result


# --- opdrachtregel --------------------------------------------------------------------------------------


def _write_csv(result: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"jaar-{result['variant']}-{result['mode']}.csv"
    orgs = sorted(result["total"]["demand_gpu_hours"])
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["datum", "dag", "dagsoort", "gebeurtenissen", *[f"vraag_{o}_gpu_uur" for o in orgs], "gemiddelde_wachttijd_s",
                    "binnen_norm", "elders", "federatie_eur", "extern_eur", "uitgesteld", "niet_klaar"])
        for r in result["days"]:
            w.writerow([r["date"], r["weekday"], r["day_type"], " ".join(r["events"]),
                        *[r["demand_gpu_hours"].get(o, 0) for o in orgs], r["mean_delay_s"], r["within_norm_share"],
                        r["migrated_work_share"], r["federation_eur"], r["external_eur"], r["deferred_chunks"], r["unfinished_chunks"]])
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--variant", default="basis")
    parser.add_argument("--mode", choices=["naive", "coordinated"], default="coordinated")
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "jaar")
    parser.add_argument("--no-cache", action="store_true")
    args = parser.parse_args(argv)
    result = run_year(args.variant, args.mode, use_cache=not args.no_cache)
    t = result["total"]
    print(f"Jaarmodel {result['year']}, variant {args.variant}, {args.mode} (GESIMULEERD, aannames in config/jaar.yaml)")
    print(f"  vraag {t['gpu_hours']:.0f} referentie-GPU-uur; gemiddelde wachttijd {t['mean_delay_s']:.0f} s; "
          f"binnen norm {t['within_norm_share']:.1%}; elders {t['migrated_work_share']:.1%}")
    print(f"  federatie EUR {t['federation_eur']:.2f}; buiten de overheid EUR {t['external_eur']:.2f}; "
          f"dagen met werk dat niet klaar kwam: {t['days_with_unfinished']}")
    print("  maand  vraag(uur)  wachttijd(s)  binnen norm  extern(EUR)")
    for m in result["months"]:
        print(f"  {m['label']:>5}  {m['gpu_hours']:>10.0f}  {m['mean_delay_s'] or 0:>12.0f}  {m['within_norm_share'] or 0:>11.1%}  {m['external_eur']:>11.2f}")
    print(f"  dagresultaten: {_write_csv(result, args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
