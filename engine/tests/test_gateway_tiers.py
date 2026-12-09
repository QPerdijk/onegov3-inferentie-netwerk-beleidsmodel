"""Two fixes in the mock gateways (team change, see docs/wijzigingen-starter.md).

1. The solidarity reserve runs out: a receiving gateway accepts critical work from other members only up to
   its reserve (10% of capacity), like the simulator does. Before the fix it accepted critical work without
   limit, because the gateway did not track external work per tier.
2. Priority survives between gateways: a gateway publishes its load per tier, and serves its queue in tier
   order. Before the fix all published load counted as the highest priority, so critical work "saw" a full
   queue at a partner even when that queue was only batch work.
"""

import pytest

from inferentienet.gateway import Gateway, start_all
from inferentienet.httpjson import request_json


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def critical_request(world, n: int = 1):
    site = world.network.sites["uvo-rc1"]
    model = world.network.model_for(site, "groot")
    body = {"model": model.id, "messages": [{"role": "user", "content": "x" * 80000}], "max_tokens": 4000}
    headers = {
        "X-Origin-Org": "provincie",
        "X-Data-Class": "vertrouwelijk",
        "X-Tier": "kritiek",
        "X-Task": "analyse",
        "X-Target-Site": "uvo-rc1",
        "X-Decision-Id": f"provincie-{n}",
    }
    return body, headers


# --- 1. solidarity reserve -----------------------------------------------------------------------------------


def test_solidarity_reserve_runs_out(world):
    gw = Gateway(world, "uitvoering", clock=lambda: 0.0)
    gw.set_load({"uvo-rc1": 0.95})
    capacity = gw.own["uvo-rc1"].status()["capacity_s"]
    reserve = world.policy.tiers["kritiek"].receiving_reserve_share * capacity
    accepted, statuses = 0.0, []
    for n in range(1, 500):
        body, headers = critical_request(world, n)
        status, _, _ = gw.handle_federation(body, headers)
        statuses.append(status)
        if status != 200:
            break
        accepted = gw.status()["sites"]["uvo-rc1"]["external_by_tier"]["kritiek"]
    assert statuses[-1] == 429, "critical work from others must stop once the reserve is used"
    assert 0 < accepted <= reserve


def test_reserve_frees_up_again_when_the_work_is_done(world):
    clock = Clock()
    gw = Gateway(world, "uitvoering", clock=clock)
    gw.set_load({"uvo-rc1": 0.95})
    status, n = 200, 0
    while status == 200 and n < 500:
        n += 1
        status, _, _ = gw.handle_federation(*critical_request(world, n))
    assert status == 429, "the reserve must run out first"
    clock.now += world.policy.slot_seconds  # a quarter of an hour later the critical work has been served
    status, _, _ = gw.handle_federation(*critical_request(world, n + 1))
    assert status == 200


# --- 2. priority between gateways ----------------------------------------------------------------------------


def test_status_publishes_load_per_tier(world):
    gw = Gateway(world, "uitvoering", clock=lambda: 0.0)
    gw.set_load({"uvo-rc1": {"batch": 0.6, "interactief": 0.2}})
    site = gw.status()["sites"]["uvo-rc1"]
    assert site["load_by_tier"]["batch"] > site["load_by_tier"]["interactief"] > 0
    assert site["load_s"] == pytest.approx(sum(site["load_by_tier"].values()), abs=0.01)
    assert site["utilisation"] == pytest.approx(0.8, abs=0.001)


def test_a_plain_number_still_means_top_priority_load(world):
    """Backwards compatible: {"uvo-rc1": 0.95} behaves exactly as before the fix."""
    gw = Gateway(world, "uitvoering", clock=lambda: 0.0)
    gw.set_load({"uvo-rc1": 0.95})
    assert set(gw.status()["sites"]["uvo-rc1"]["load_by_tier"]) == {"kritiek"}


def test_queue_is_served_in_tier_order(world):
    clock = Clock()
    gw = Gateway(world, "uitvoering", clock=clock)
    gw.set_load({"uvo-rc1": {"batch": 1.0}})
    status, _, _ = gw.handle_federation(*critical_request(world))
    assert status == 200
    clock.now += 60
    load = gw.status()["sites"]["uvo-rc1"]["load_by_tier"]
    assert load.get("kritiek", 0) == 0, "critical work is served before the batch backlog"
    assert load["batch"] > 0


@pytest.fixture()
def gateways(world):
    started = start_all(world, use_default_ports=False, clock=lambda: 0.0)
    yield {gw.org: (gw, f"http://127.0.0.1:{srv.server_address[1]}") for gw, srv, _ in started}
    for _, server, _ in started:
        server.shutdown()
        server.server_close()


def test_partner_keeps_priorities_of_a_published_status(gateways, world):
    _, uvo_url = gateways["uitvoering"]
    request_json(f"{uvo_url}/admin/load", {"uvo-rc1": {"batch": 0.95}})
    provincie, _ = gateways["provincie"]
    snap = provincie.snapshots()["uvo-rc1"]
    kritiek, batch = world.policy.tiers["kritiek"].priority, world.policy.tiers["batch"].priority
    assert snap.load_ahead(kritiek) == 0, "a batch backlog does not delay critical work"
    assert snap.load_ahead(batch) > 0


def test_critical_analysis_goes_to_a_partner_with_only_batch_work(gateways):
    """End to end: the province needs a large model, only the executive agency has one, and its queue is
    full of night work. Critical work may jump that queue, so it is placed there within the norm."""
    _, uvo_url = gateways["uitvoering"]
    _, prov_url = gateways["provincie"]
    request_json(f"{uvo_url}/admin/load", {"uvo-rc1": {"batch": 0.80}})
    body = {"model": "auto", "messages": [{"role": "user", "content": "Analyseer dit dossier. " * 200}]}
    headers = {"X-Data-Class": "vertrouwelijk", "X-Tier": "kritiek", "X-Task": "analyse"}
    status, resp, resp_headers = request_json(f"{prov_url}/v1/chat/completions", body, headers)
    assert status == 200 and resp_headers["X-Route-Site"] == "uvo-rc1"
    _, decision, _ = request_json(f"{prov_url}{resp['routing']['explain']}")
    assert decision["within_norm"] is True


def test_status_from_an_older_gateway_is_still_understood(world):
    """A partner that has not been updated publishes no load per tier; treat its load as top priority."""
    gw = Gateway(world, "provincie", clock=lambda: 0.0)
    old = {"capacity_s": 100.0, "load_s": 50.0, "external_load_s": 10.0, "utilisation": 0.5}
    snap = gw._snapshot_from_status(old)
    assert snap.load_ahead(world.policy.tiers["kritiek"].priority) == 50.0
    assert snap.external_load_s == 10.0
