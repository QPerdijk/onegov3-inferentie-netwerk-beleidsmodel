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
