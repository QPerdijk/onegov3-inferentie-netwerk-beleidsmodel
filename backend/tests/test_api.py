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
