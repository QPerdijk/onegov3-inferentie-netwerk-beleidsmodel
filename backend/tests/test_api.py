"""API checks: the endpoints answer, variants load and change behaviour, errors are readable."""

from fastapi.testclient import TestClient

from app.main import app
from app.variants import list_variants, load_variant, merge

client = TestClient(app)


def test_health_says_simulated():
    body = client.get("/api/health").json()
    assert body["ok"] and "Gesimuleerd" in body["simulated"]


def test_every_variant_loads():
    for variant in list_variants():
        load_variant(variant["id"])


def test_merge_by_id_and_replace_lists():
    base = {"tiers": [{"id": "a", "x": 1}, {"id": "b", "x": 2}], "list": [1, 2]}
    merged = merge(base, {"tiers": [{"id": "b", "x": 3}, {"id": "c", "x": 4}], "list": [9]})
    assert merged == {"tiers": [{"id": "a", "x": 1}, {"id": "b", "x": 3}, {"id": "c", "x": 4}], "list": [9]}


def test_catalog_lists_sites_and_scenarios():
    body = client.get("/api/catalog").json()
    assert len(body["network"]["organisations"]) == 4
    assert any(s["id"] == "drukke-dag" for s in body["scenarios"])


def test_bijzonder_never_leaves_its_own_organisation():
    body = client.post(
        "/api/route",
        json={"org": "uitvoering", "tier": "interactief", "data_class": "bijzonder", "task": "chat",
              "loads": {"uvo-rc1": 3.0}},
    ).json()
    decision = body["decision"]
    assert decision["site"] in (None, "uvo-rc1")


def test_route_explains_its_decision():
    body = client.post(
        "/api/route",
        json={"org": "gemeenten", "data_class": "vertrouwelijk", "task": "chat", "loads": {"uvo-rc1": 0.95}},
    ).json()
    assert body["decision"]["steps"] and body["explain"]


def test_unknown_site_and_variant_give_400():
    assert client.post("/api/route", json={"org": "gemeenten", "data_class": "intern",
                                           "loads": {"nergens": 0.5}}).status_code == 400
    assert client.get("/api/catalog", params={"variant": "bestaat-niet"}).status_code == 400


def test_variant_changes_the_mode():
    _, _, world = load_variant("naief")
    assert world.policy.coordination.mode == "naive"


def test_simulate_compare_returns_both_runs_with_timeseries():
    body = client.get("/api/simulate", params={"scenario": "werkdag"}).json()
    assert set(body["runs"]) == {"naive", "coordinated"}
    run = body["runs"]["coordinated"]
    assert len(run["timeseries"]["slots"]) >= 96
    assert "settlement" in run["summary"]


def test_unknown_scenario_gives_404():
    assert client.get("/api/simulate", params={"scenario": "bestaat-niet"}).status_code == 404


# --- federated gateways ------------------------------------------------------------------------------------


def _chat(**kw):
    body = {"variant": "basis", "org": "gemeenten", "data_class": "vertrouwelijk", **kw}
    return client.post("/api/gateways/chat", json=body).json()


def test_gateways_start_with_four_organisations():
    client.post("/api/gateways/reset")
    state = client.get("/api/gateways").json()
    assert {g["org"] for g in state["gateways"]} == {"ministerie", "uitvoering", "provincie", "gemeenten"}


def test_request_without_data_class_is_refused():
    client.post("/api/gateways/reset")
    result = _chat(data_class=None)
    assert result["status"] == 400


def test_municipality_request_goes_to_another_member_over_http():
    client.post("/api/gateways/reset")
    result = _chat()
    assert result["status"] == 200
    assert result["response_headers"]["X-Route-Outcome"] == "federatie"
    paths = [(c["from"], c["to"], c["path"]) for c in result["calls"]]
    assert any(p[0] == "gemeenten" and p[2] == "/federation/v1/chat/completions" for p in paths)
    assert any(p[2] == "/federation/v1/status" for p in paths)


def test_receiver_refuses_when_its_published_status_was_stale():
    client.post("/api/gateways/reset")
    # The executive agency publishes a quiet status, then gets busy without publishing it.
    client.post("/api/gateways/freeze", json={"org": "uitvoering", "frozen": True})
    client.post("/api/gateways/load", json={"org": "uitvoering", "loads": {"uvo-rc1": 0.95}})
    # Interactive analysis needs a large model, which only the agency hosts within government.
    # (Critical work would be accepted anyway: the 10% solidarity reserve.)
    result = _chat(org="provincie", tier="interactief", task="analyse")
    refusals = [c for c in result["calls"] if c["path"] == "/federation/v1/chat/completions" and c["status"] == 429]
    assert refusals and refusals[0]["to"] == "uitvoering", result["calls"]
    assert "receiving protection" in refusals[0]["summary"]


def test_bijzonder_stays_home_through_the_gateways():
    client.post("/api/gateways/reset")
    client.post("/api/gateways/load", json={"org": "uitvoering", "loads": {"uvo-rc1": 3.0}})
    result = _chat(org="uitvoering", data_class="bijzonder", task="classificeren")
    assert not any(c["path"].startswith("/federation/v1/chat") for c in result["calls"])
    assert result["response_headers"].get("X-Route-Site") in ("uvo-rc1", "")


# --- Jaarmodel --------------------------------------------------------------------------------------------

import datetime as dt

from app import year as year_model


def test_year_plain_weekday_without_growth_equals_the_starter_workday():
    cfg = year_model.load_config()
    cfg["growth"]["per_month"] = 0.0
    orgs = ["ministerie", "uitvoering", "provincie", "gemeenten"]
    plan = year_model.day_plan(dt.date(2027, 2, 9), cfg, orgs)  # dinsdag zonder gebeurtenissen
    assert plan["day_type"] == "werkdag" and plan["events"] == []
    assert year_model.overlays_for(plan) == []
    day = year_model._simulate_day(("basis", "coordinated", plan))
    werkdag = client.get("/api/simulate", params={"scenario": "werkdag", "mode": "coordinated"}).json()
    assert day["mean_delay_s"] == werkdag["runs"]["coordinated"]["summary"]["totals"]["mean_delay_s"]


def test_year_calendar_and_factors():
    cfg = year_model.load_config()
    assert year_model.easter(2027) == dt.date(2027, 3, 28)
    orgs = ["ministerie", "uitvoering", "provincie", "gemeenten"]
    assert year_model.day_plan(dt.date(2027, 4, 27), cfg, orgs)["day_type"] == "feestdag"  # koningsdag
    assert year_model.day_plan(dt.date(2027, 2, 13), cfg, orgs)["day_type"] == "weekend"
    last = year_model.day_plan(dt.date(2027, 5, 1), cfg, orgs)  # laatste dag aangifte, zaterdag
    assert "ib-deadline" in last["events"]
    growth = last["growth"]
    # zaterdag (0,08) × piek aan het eind (3,0) × groei
    assert abs(last["factors"]["uitvoering/interactief"] - round(growth * 0.08 * 3.0, 4)) < 1e-3
    assert last["factors"]["ministerie/interactief"] == round(growth * 0.08, 4)


def test_year_assumptions_endpoint_lists_fact_and_assumption():
    body = client.get("/api/year/assumptions").json()
    assert body["assumptions"]["year"] == 2027
    assert all("feit" in p and "aanname" in p for p in body["assumptions"]["peaks"])


# --- batchplanning: deadline per opdracht, plafond, voorrang en doorschuiven (docs/BATCHPLANNING.md) -------

from inferentienet.model import build_planning
from inferentienet.router import Request, route, snapshots_from_utilisation


def test_batch_deadlines_follow_the_rules_and_the_ceiling():
    _, _, base = load_variant("basis")
    assert base.planning is None  # zonder variant: precies de starter
    _, _, world = load_variant("batchplanning")
    plan, tiers = world.planning, world.policy.tiers
    assert plan.deadline_s("uitvoering", tiers["batch"], "classificeren", "bijzonder") == 48 * 3600
    assert plan.deadline_s("ministerie", tiers["batch"], "vertalen", "openbaar") == tiers["batch"].max_delay_s
    assert plan.deadline_s("uitvoering", tiers["interactief"], "chat", "intern") == tiers["interactief"].max_delay_s
    capped = build_planning(
        {"deadlines": [{"tier": "batch", "max_delay_h": 400}], "max_delay_cap": [{"tier": "batch", "max_delay_h": 120}]},
        world.policy,
    )
    assert capped.deadline_s("gemeenten", tiers["batch"], "vertalen", "openbaar") == 120 * 3600
    assert load_variant("batchplanning-voorrang")[2].planning.promote_to_priority == tiers["interactief"].priority


def test_router_uses_the_deadline_given_with_the_request():
    _, _, world = load_variant("basis")
    snaps = snapshots_from_utilisation(world, 21.0, {"uvo-rc1": 1.5})
    req = dict(org="uitvoering", tier="batch", data_class="bijzonder", task="classificeren", tokens_in=2_000_000, tokens_out=20_000)
    tight = route(Request(**req, max_delay_s=60), snaps, world)
    loose = route(Request(**req, max_delay_s=48 * 3600), snaps, world)
    assert not tight.within_norm and loose.within_norm
    assert any("Deadline given with the request" in s for s in loose.steps)


def test_unfinished_batch_moves_to_the_next_day_instead_of_being_written_off():
    cfg = year_model.load_config()
    orgs = ["ministerie", "uitvoering", "provincie", "gemeenten"]
    day1 = year_model._simulate_day(("batchplanning", "coordinated", year_model.day_plan(dt.date(2027, 4, 29), cfg, orgs)))
    carry = day1["_carry_out"]
    assert carry and all(c["job"]["tier"] == "batch" for c in carry if c["kind"] == "job")
    assert day1["org_tier"]["uitvoering/batch"]["unfinished_chunks"] == 0  # doorgeschoven, niet afgeschreven
    base = year_model._simulate_day(("basis", "coordinated", year_model.day_plan(dt.date(2027, 4, 29), cfg, orgs)))
    assert base["org_tier"]["uitvoering/batch"]["unfinished_chunks"] > 0
    assert base["gpu_hours"] == day1["gpu_hours"]  # dezelfde vraag op de dag van aankomst
    day2 = year_model._simulate_day(("batchplanning", "coordinated", year_model.day_plan(dt.date(2027, 4, 30), cfg, orgs), carry))
    assert day2["carried_in_chunks"] == sum(1 for c in carry if c["kind"] == "job")
