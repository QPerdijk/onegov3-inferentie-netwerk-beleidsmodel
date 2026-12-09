"""API around the Mesa ABM in abm/. SIMULATED.

The ABM has its own Python environment (abm/.venv, see abm/README.md). This module never imports it: a run
is started as a separate process with `python -m abm.model_run`, one fresh output folder per run under
results/abm/, as the ABM README recommends. The output files are then read and reduced to what the
dashboard needs. The reduction is cached next to the run as dashboard-<mode>.json.
"""

from __future__ import annotations

import csv
import datetime as dt
import gzip
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "abm"
MODES = ("local", "sharing")
CACHE_VERSION = 1

router = APIRouter(prefix="/api/abm", tags=["abm"])
_procs: dict[str, subprocess.Popen] = {}
_lock = threading.Lock()


def _abm_python() -> Path:
    venv = ROOT / "abm" / ".venv"
    exe = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not exe.exists():
        raise HTTPException(503, "De ABM-omgeving ontbreekt. Voer eerst 'bash scripts/abm.sh setup' uit (zie abm/README.md).")
    return exe


def _run_dir(run_id: str) -> Path:
    if not run_id or any(c not in "abcdefghijklmnopqrstuvwxyz0123456789-_" for c in run_id.lower()):
        raise HTTPException(400, "Ongeldige run-id")
    path = RESULTS / run_id
    if not path.is_dir() and run_id not in _procs:
        raise HTTPException(404, f"Run {run_id} bestaat niet")
    return path


def _read_json(path: Path):
    raw = path.read_bytes()
    # Runs that were started outside this API on Windows may be written in the local code page.
    for enc in ("utf-8", "cp1252"):
        try:
            return json.loads(raw.decode(enc))
        except UnicodeDecodeError:
            continue
    return json.loads(raw.decode("utf-8", errors="replace"))


def _params(path: Path) -> dict:
    p = path / "params.json"
    if p.exists():
        return _read_json(p)
    # A run made from the command line: derive what we can from its frozen config.
    out = {"hours": None, "max_share": None, "seed": None, "label": path.name, "source": "cli"}
    summary = path / "sharing" / "summary.json"
    if summary.exists():
        s = _read_json(summary)
        out["hours"] = s.get("hours")
        out["seed"] = s.get("runtime", {}).get("seed")
    return out


def _status(run_id: str, path: Path) -> dict:
    proc = _procs.get(run_id)
    log = (RESULTS / f"{run_id}.log")
    if proc is not None and proc.poll() is None:
        done = [m for m in MODES if (path / m / "summary.json").exists()]
        return {"status": "running", "progress": done, "log": _tail(log)}
    if (path / "comparison.json").exists():
        return {"status": "done"}
    tail = _tail(log)
    if (proc is not None and proc.returncode not in (0, None)) or any("FAIL" in line or "Error" in line for line in tail):
        return {"status": "failed", "log": tail}
    # The API may have reloaded while the ABM process kept running: judge by recent log activity.
    touched = [log.stat().st_mtime] if log.exists() else []
    touched += [f.stat().st_mtime for f in path.rglob("*") if f.is_file()] if path.exists() else []
    if touched and time.time() - max(touched) < 10 * 60:
        return {"status": "running", "progress": [m for m in MODES if (path / m / "summary.json").exists()], "log": tail}
    return {"status": "failed", "log": tail or ["Geen comparison.json gevonden."]}


def _tail(path: Path, n: int = 6) -> list[str]:
    if not path.exists():
        return []
    return path.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-n:]


class RunRequest(BaseModel):
    hours: int | None = Field(None, ge=24, le=8784, description="Leeg = volledig kalenderjaar")
    max_share: float | None = Field(None, ge=0, le=1, description="Uniform deelplafond; leeg = per locatie uit network.yaml")
    seed: int | None = None
    label: str | None = Field(None, max_length=60)


@router.get("/runs")
def list_runs():
    RESULTS.mkdir(parents=True, exist_ok=True)
    runs = []
    for path in sorted(RESULTS.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not path.is_dir():
            continue
        runs.append({"id": path.name, "created": dt.datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="seconds"),
                     **_params(path), **_status(path.name, path)})
    return {"simulated": True, "runs": runs}


@router.post("/runs")
def start_run(body: RunRequest):
    exe = _abm_python()
    run_id = time.strftime("run-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    out = RESULTS / run_id
    RESULTS.mkdir(parents=True, exist_ok=True)
    cmd = [str(exe), "-m", "abm.model_run", "--mode", "compare", "--out", str(out)]
    if body.hours:
        cmd += ["--hours", str(body.hours)]
    if body.max_share is not None:
        cmd += ["--max-share", str(body.max_share)]
    if body.seed is not None:
        cmd += ["--seed", str(body.seed)]
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    log = open(RESULTS / f"{run_id}.log", "w", encoding="utf-8")
    with _lock:
        _procs[run_id] = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, env=env)

    # params.json is written once the ABM has created the folder (it refuses an existing folder).
    def write_params():
        for _ in range(200):
            if out.exists():
                (out / "params.json").write_text(json.dumps({**body.model_dump(), "source": "dashboard"}), encoding="utf-8")
                return
            time.sleep(0.05)

    threading.Thread(target=write_params, daemon=True).start()
    return {"id": run_id, "status": "running"}


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    path = _run_dir(run_id)
    status = _status(run_id, path)
    result = {"id": run_id, "simulated": True, **_params(path), **status}
    if status["status"] != "done":
        return result
    result["modes"] = {m: _dashboard(path / m) for m in MODES if (path / m / "summary.json").exists()}
    result["inputs"] = _inputs(path / "inputs")
    return result


# Same per-agent defaults as abm/agents.py (subclass strategy_defaults), used when config.yaml is silent.
STRATEGY_DEFAULTS = {
    "gemeente": {"bargaining_discount": 0.0, "scarcity_markup": 0.0},
    "ministerie": {"bargaining_discount": 0.10, "scarcity_markup": 0.20},
    "uitvoeringsorganisatie": {"bargaining_discount": 0.15, "scarcity_markup": 0.30},
    "provincie": {"bargaining_discount": 0.05, "scarcity_markup": 0.10},
}


def _inputs(folder: Path) -> dict | None:
    """The frozen inputs of the run: what each agent was told to do, and its site."""
    if not (folder / "config.yaml").exists():
        return None
    cfg = yaml.safe_load((folder / "config.yaml").read_text(encoding="utf-8"))
    net = yaml.safe_load((folder / "network.yaml").read_text(encoding="utf-8"))
    policy = yaml.safe_load((folder / "policy.yaml").read_text(encoding="utf-8"))
    model_class = {m["id"]: m["model_class"] for m in net["models"]}
    agents = {}
    for org in net["organisations"]:
        site = next(s for s in net["sites"] if s["kind"] == "overheid" and s["owner"] == org["id"])
        settings = {**STRATEGY_DEFAULTS.get(org["role"], {}), **cfg.get("defaults", {}), **(cfg.get("organisations") or {}).get(org["id"], {})}
        agents[org["id"]] = {
            "name": org["name"].replace(" (fictief)", ""),
            "role": org["role"],
            "site": site["id"],
            "site_name": site["name"].replace(" (fictief)", ""),
            "gpus": site["gpus"],
            "speed_factor": site["speed_factor"],
            "capacity_ref_per_hour": site["gpus"] * site["speed_factor"],
            "tariff_eur_per_gpu_hour": site["tariff_eur_per_gpu_hour"],
            "model_classes": sorted({model_class[m] for m in site["models"]}),
            "accepts_from_others": site["accepts_from_others"],
            "max_share": settings.get("max_share", site["max_external_share"]),
            "settings": settings,
        }
    return {
        "seed": cfg.get("seed"),
        "service_deadline_h": cfg.get("service_deadline_h"),
        "agents": agents,
        "model_classes": [{"id": m["model_class"], "gpu_s_per_1k_in": m["gpu_s_per_1k_in"], "gpu_s_per_1k_out": m["gpu_s_per_1k_out"]} for m in net["models"]],
        "tiers": [{"id": t["id"], "label": t["label"], "priority": t["priority"], "price_multiplier": t["price_multiplier"]} for t in policy["tiers"]],
        "data_classes": [{"id": d["id"], "label": d["label"], "allowed_relations": d["allowed_relations"]} for d in policy["data_classes"]],
    }


# ---------------------------------------------------------------- reduction for the dashboard

def _f(v: str) -> float:
    return float(v) if v not in ("", None) else 0.0


def _dashboard(mode_dir: Path) -> dict:
    cache = mode_dir / "dashboard.json"
    if cache.exists():
        cached = _read_json(cache)
        if cached.get("cache_version") == CACHE_VERSION:
            return cached
    summary = _read_json(mode_dir / "summary.json")
    hours = int(summary["hours"])
    year = int(summary["year"])
    # A week or month is shown per hour; anything longer per day, so a year stays light.
    step = 1 if hours <= 24 * 31 else 24
    buckets = (hours + step - 1) // step
    start = dt.datetime(year, 1, 1)
    labels = [(start + dt.timedelta(hours=i * step)).isoformat(timespec="hours" if step == 1 else "minutes")[: 13 if step == 1 else 10] for i in range(buckets)]

    fields = ("capacity_ref_gpu_hours", "offered_ref_gpu_hours", "shared_ref_gpu_hours", "own_ref_gpu_hours",
              "other_ref_gpu_hours", "queue_work_before", "queue_items_before")
    orgs: dict[str, dict[str, list[float]]] = defaultdict(lambda: {k: [0.0] * buckets for k in fields})
    paid_end: dict[str, list[float]] = defaultdict(lambda: [0.0] * buckets)
    received_end: dict[str, list[float]] = defaultdict(lambda: [0.0] * buckets)
    with (mode_dir / "organisations-hourly.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            h = int(float(row["Step"])) - 1  # Step n is collected after hour n-1 ran.
            b = min(h // step, buckets - 1)
            o = orgs[row["organisation"]]
            for k in fields:
                if k.startswith("queue"):
                    o[k][b] = max(o[k][b], _f(row[k]))  # peak within the bucket
                else:
                    o[k][b] += _f(row[k])
            paid_end[row["organisation"]][b] = _f(row["paid_eur_cumulative"])
            received_end[row["organisation"]][b] = _f(row["received_eur_cumulative"])

    open_items = [0.0] * buckets
    open_work = [0.0] * buckets
    with (mode_dir / "hours.csv").open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            b = min((int(row["hour"]) - 1) // step, buckets - 1)
            open_items[b] = max(open_items[b], _f(row["open_items"]))
            open_work[b] = max(open_work[b], _f(row["open_ref_gpu_hours"]))

    # Why work went where, and why work was refused or is still open.
    routes = Counter()
    route_requests = Counter()
    p = mode_dir / "routes.csv.gz"
    if p.exists():
        with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row["from"] != row["to"]:
                    key = (row["from"], row["to"], row["urgency"], row["classification"])
                    routes[key] += 1
    refusals = Counter()
    refused_requests = Counter()
    late = Counter()
    waits = defaultdict(list)
    p = mode_dir / "items.csv.gz"
    if p.exists():
        with gzip.open(p, "rt", encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                if row["status"] == "geweigerd":
                    reason = _short_reason(row["reason"])
                    refusals[(row["owner"], row["urgency"], row["classification"], row["model_class"], reason)] += 1
                    refused_requests[(row["owner"], row["urgency"], row["classification"], row["model_class"], reason)] += int(row["requests"])
                elif row["status"] == "afgerond" and row["started_hour"] not in ("", None):
                    wait = int(float(row["started_hour"])) - int(float(row["arrival_hour"]))
                    if wait > 0:
                        waits[(row["owner"], row["urgency"])].append(wait)
                    if float(row["completed_hour"]) > float(row["deadline_hour"]):
                        late[(row["owner"], row["urgency"])] += 1

    result = {
        "cache_version": CACHE_VERSION,
        "summary": summary,
        "series": {
            "resolution": "hour" if step == 1 else "day",
            "labels": labels,
            "orgs": {k: v for k, v in orgs.items()},
            "paid_eur_cumulative": dict(paid_end),
            "received_eur_cumulative": dict(received_end),
            "open_items": open_items,
            "open_ref_gpu_hours": open_work,
        },
        "routes": [{"from": a, "to": b, "urgency": u, "classification": c, "items": n} for (a, b, u, c), n in routes.most_common()],
        "refusals": [{"owner": o, "urgency": u, "classification": c, "model_class": m, "reason": r, "items": n,
                      "requests": refused_requests[(o, u, c, m, r)]} for (o, u, c, m, r), n in refusals.most_common()],
        "waits": [{"owner": o, "urgency": u, "items_waited": len(v), "max_wait_h": max(v), "late_items": late[(o, u)]}
                  for (o, u), v in sorted(waits.items())],
    }
    cache.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def _short_reason(reason: str) -> str:
    # "geen toegestane uitvoerder; gemeenten: model ontbreekt" -> keep the per-organisation causes.
    parts = [p.strip() for p in reason.split(";") if p.strip()]
    causes = [p for p in parts if ":" in p]
    return "; ".join(causes) if causes else (parts[0] if parts else "onbekend")
