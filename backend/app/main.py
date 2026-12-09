"""API around the inference-network engine (engine/inferentienet).

Everything here is SIMULATED: fictitious organisations, sites and demand. The API only reads the rules in
data/ and config/variants/ and runs the deterministic router and simulator; no language model makes a
routing, priority or settlement decision.

Run:  uvicorn app.main:app --reload --port 8000   (from backend/)
"""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from inferentienet import catalog
from inferentienet.router import Request, RoutingError, route, snapshots_from_utilisation
from inferentienet.simulate import DAY_SLOTS, SimResult, run

from . import abm_runs, federation, year
from .variants import BASE_ID, VariantError, clear_cache, list_variants, load_variant

SIMULATED = "Gesimuleerd: fictieve organisaties, capaciteit en vraag. Geen echte data of koppelingen."

app = FastAPI(title="Overheid Inferentie Netwerk (simulatie)", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(abm_runs.router)


def _variant(variant: str):
    try:
        return load_variant(variant)
    except VariantError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "simulated": SIMULATED}


@app.get("/api/variants")
def variants() -> dict:
    return {"variants": list_variants(), "simulated": SIMULATED}


@app.post("/api/reload")
def reload() -> dict:
    """Re-read data/ and config/variants/ after editing them."""
    clear_cache()
    _simulate.cache_clear()
    federation.reset()
    return {"ok": True}


@app.get("/api/catalog")
def catalog_view(variant: str = BASE_ID) -> dict:
    network_raw, policy_raw, world = _variant(variant)
    scenarios = catalog.load("scenarios")["scenarios"]
    return {
        "variant": variant,
        "network": network_raw,
        "policy": policy_raw,
        "tasks": sorted({rule["task"] for rule in policy_raw["task_models"]}),
        "model_classes": world.network.model_classes(),
        "scenarios": [
            {"id": s["id"], "name": s.get("name", s["id"]), "description": s.get("description", "")}
            for s in scenarios
        ],
        "simulated": SIMULATED,
    }


class RouteBody(BaseModel):
    variant: str = BASE_ID
    org: str
    tier: str = "interactief"
    data_class: str
    task: str = "chat"
    tokens_in: int = Field(4000, ge=0)
    tokens_out: int = Field(400, ge=0)
    requests: int = Field(1, ge=1)
    model_class: str | None = None
    hour: float = Field(10.0, ge=0, lt=24)
    mode: Literal["naive", "coordinated"] | None = None
    loads: dict[str, float] = Field(default_factory=dict, description="share of capacity already in use")


@app.post("/api/route")
def route_request(body: RouteBody) -> dict:
    _, _, world = _variant(body.variant)
    unknown = set(body.loads) - set(world.network.sites)
    if unknown:
        raise HTTPException(status_code=400, detail=f"unknown site(s): {', '.join(sorted(unknown))}")
    snaps = snapshots_from_utilisation(world, body.hour, body.loads)
    req = Request(
        org=body.org,
        tier=body.tier,
        data_class=body.data_class,
        task=body.task,
        tokens_in=body.tokens_in,
        tokens_out=body.tokens_out,
        requests=body.requests,
        model_class=body.model_class or None,
        id="ui-1",
    )
    try:
        decision = route(req, snaps, world, mode=body.mode)
    except RoutingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "decision": decision.to_dict(),
        "explain": decision.explain(),
        "capacity_s": {site: round(s.capacity_s, 1) for site, s in snaps.items()},
        "simulated": SIMULATED,
    }


def _timeseries(result: SimResult, sites: list[str]) -> dict:
    slots = sorted({s["slot"] for s in result.site_slots})
    series = {
        site: {"utilisation": [None] * len(slots), "backlog_s": [0.0] * len(slots), "external_s": [0.0] * len(slots)}
        for site in sites
    }
    index = {slot: i for i, slot in enumerate(slots)}
    for row in result.site_slots:
        i = index[row["slot"]]
        series[row["site"]]["utilisation"][i] = row["utilisation"]
        series[row["site"]]["backlog_s"][i] = row["backlog_s"]
        series[row["site"]]["external_s"][i] = row["external_served_s"]
    labels = [f"{(s % DAY_SLOTS) // 4:02d}:{(s % 4) * 15:02d}" + ("+" if s >= DAY_SLOTS else "") for s in slots]
    return {"slots": labels, "sites": series}


def _flows(result: SimResult) -> list[dict]:
    totals: dict[tuple[str, str, str], dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for e in result.ledger:
        row = totals[(e.consumer, e.provider, e.relation)]
        row["gpu_hours"] += e.gpu_hours
        row["amount_eur"] += e.amount_eur
        row["energy_kwh"] += e.energy_kwh
    return [
        {"consumer": c, "provider": p, "relation": r, **{k: round(v, 3) for k, v in vals.items()}}
        for (c, p, r), vals in sorted(totals.items())
    ]


def _outcomes(result: SimResult) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for r in result.records:
        counts[r.outcome] += 1
    return dict(sorted(counts.items()))


@lru_cache(maxsize=64)
def _simulate(scenario: str, variant: str, mode: str) -> dict:
    _, _, world = _variant(variant)
    result = run(world, scenario, mode)
    sites = list(world.network.sites)
    return {
        "summary": result.summary,
        "timeseries": _timeseries(result, sites),
        "flows": _flows(result),
        "outcomes": _outcomes(result),
    }


@app.get("/api/simulate")
def simulate(
    scenario: str = "werkdag",
    variant: str = BASE_ID,
    mode: Literal["compare", "naive", "coordinated"] = "compare",
) -> dict:
    modes = ["naive", "coordinated"] if mode == "compare" else [mode]
    try:
        runs = {m: _simulate(scenario, variant, m) for m in modes}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"scenario": scenario, "variant": variant, "runs": runs, "simulated": SIMULATED}


# --- Federated mock gateways (approach A, Must M1) ------------------------------------------------------
# Four real HTTP gateways per variant, started on free local ports inside this process. See federation.py.


def _federation(variant: str) -> federation.Federation:
    _, _, world = _variant(variant)
    return federation.get(variant, world)


@app.get("/api/gateways")
def gateways_state(variant: str = BASE_ID) -> dict:
    return {**_federation(variant).state(), "simulated": SIMULATED}


@app.post("/api/gateways/reset")
def gateways_reset(variant: str = BASE_ID) -> dict:
    federation.reset(variant)
    return gateways_state(variant)


class LoadBody(BaseModel):
    variant: str = BASE_ID
    org: str
    loads: dict[str, float | dict[str, float]] = Field(description="share of capacity per site, or per site a share per tier")


@app.post("/api/gateways/load")
def gateways_load(body: LoadBody) -> dict:
    fed = _federation(body.variant)
    if body.org not in fed.gateways:
        raise HTTPException(status_code=400, detail=f"unknown organisation {body.org!r}")
    try:
        fed.set_load(body.org, body.loads)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return gateways_state(body.variant)


class ClockBody(BaseModel):
    variant: str = BASE_ID
    seconds: float = Field(60, ge=0, le=86400)


@app.post("/api/gateways/advance")
def gateways_advance(body: ClockBody) -> dict:
    _federation(body.variant).advance(body.seconds)
    return gateways_state(body.variant)


class FreezeBody(BaseModel):
    variant: str = BASE_ID
    org: str
    frozen: bool


@app.post("/api/gateways/freeze")
def gateways_freeze(body: FreezeBody) -> dict:
    fed = _federation(body.variant)
    if body.org not in fed.gateways:
        raise HTTPException(status_code=400, detail=f"unknown organisation {body.org!r}")
    fed.freeze(body.org, body.frozen)
    return gateways_state(body.variant)


class ChatBody(BaseModel):
    variant: str = BASE_ID
    org: str
    data_class: str | None = Field(None, description="leave empty to see the gateway refuse (fail closed)")
    tier: str = "interactief"
    task: str = "chat"
    text: str = Field("Vat dit dossier samen. " * 200, max_length=200_000)
    max_tokens: int = Field(400, ge=1, le=100_000)
    model: str = "auto"


@app.post("/api/gateways/chat")
def gateways_chat(body: ChatBody) -> dict:
    fed = _federation(body.variant)
    if body.org not in fed.gateways:
        raise HTTPException(status_code=400, detail=f"unknown organisation {body.org!r}")
    result = fed.chat(body.org, body.data_class or None, body.tier, body.task, body.text, body.max_tokens, body.model)
    return {**result, "state": fed.state(), "simulated": SIMULATED}


# --- Jaarmodel: 365 dagen met de kalender van aannames in config/jaar.yaml ---------------------------------


@app.get("/api/year/assumptions")
def year_assumptions() -> dict:
    try:
        cfg = year.load_config()
    except (year.YearConfigError, OSError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "assumptions": cfg,
        "holidays": {d.isoformat(): n for d, n in year.holidays(cfg["year"]).items() if n in cfg["holidays"]},
        "simulated": SIMULATED,
    }


@app.get("/api/year")
def year_run(variant: str = BASE_ID, mode: Literal["naive", "coordinated"] = "coordinated") -> dict:
    _variant(variant)
    try:
        return year.run_year(variant, mode)
    except year.YearConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
