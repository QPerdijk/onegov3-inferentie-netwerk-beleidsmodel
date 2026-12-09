"""Runs the four mock federated gateways (engine/inferentienet/gateway.py) inside the API, for the interface.

Every gateway is a real HTTP server on a free local port. A request from an application goes to the
internal gateway of its own organisation (/v1/chat/completions). That gateway reads the published status of
the other gateways (/federation/v1/status), routes with the shared rules, and sends the request to the
external gateway of another member (/federation/v1/chat/completions), which checks its OWN rules again and
may refuse. Nothing here changes that behaviour; this module only adds, for the demo:

- a trace of every HTTP call between gateways, so the interface can draw the message flow;
- a demo clock that only moves when asked, so load does not drain while you look at it;
- a switch to freeze the status a gateway publishes, to show what a stale status does.

Everything is SIMULATED: no real model runs and no real organisation is connected.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from typing import Any

from inferentienet import gateway as gw_module
from inferentienet.gateway import Gateway, make_server
from inferentienet.httpjson import request_json as _request_json
from inferentienet.model import World

_local = threading.local()


def _traced_request_json(url: str, payload: Any = None, headers: dict | None = None, timeout: float = 5.0):
    """Wraps the HTTP helper the gateways use, and records the call when a trace is active."""
    trace = getattr(_local, "trace", None)
    try:
        status, body, resp_headers = _request_json(url, payload, headers, timeout=timeout)
    except OSError as exc:
        if trace is not None:
            trace.record(_local.org, url, payload is not None, 0, {"error": str(exc)}, headers)
        raise
    if trace is not None:
        trace.record(_local.org, url, payload is not None, status, body, headers)
    return status, body, resp_headers


# The gateways call request_json through their own module; route those calls through the tracer.
gw_module.request_json = _traced_request_json


class DemoClock:
    """A clock that only moves when the interface asks for it."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@dataclass
class Trace:
    url_to_org: dict[str, str]
    calls: list[dict] = field(default_factory=list)

    def record(self, origin: str, url: str, is_post: bool, status: int, body: Any, headers: dict | None) -> None:
        base, _, path = url.partition("://")[2].partition("/")
        target = self.url_to_org.get(f"http://{base}", base)
        summary = ""
        if path.endswith("federation/v1/status") and isinstance(body, dict):
            summary = ", ".join(
                f"{sid} {round((st.get('utilisation') or 0) * 100)}%" for sid, st in body.get("sites", {}).items()
            )
        elif isinstance(body, dict) and isinstance(body.get("error"), dict):
            summary = body["error"].get("message", "")
        elif isinstance(body, dict) and body.get("error"):
            summary = str(body["error"])
        elif status == 200 and path.endswith("chat/completions"):
            summary = f"geaccepteerd voor {(headers or {}).get('X-Target-Site', '')}".strip()
        self.calls.append(
            {
                "from": origin,
                "to": target,
                "method": "POST" if is_post else "GET",
                "path": "/" + path,
                "status": status,
                "summary": summary,
            }
        )


_traces: dict[str, tuple[str, Trace]] = {}


class TracedGateway(Gateway):
    """The engine's gateway, plus tracing and a frozen-status switch for the demo. Routing is unchanged."""

    frozen_status: dict | None = None

    def handle_chat(self, body: dict, headers) -> tuple[int, dict, dict]:
        entry = _traces.get(headers.get("X-Demo-Trace") or "")
        if entry is None:
            return super().handle_chat(body, headers)
        _local.org, _local.trace = entry
        try:
            return super().handle_chat(body, headers)
        finally:
            _local.trace = None

    def status(self) -> dict:
        if self.frozen_status is not None:
            return self.frozen_status
        return super().status()


class Federation:
    """Four gateways for one policy variant, wired together as peers."""

    def __init__(self, world: World, hour: float = 10.0):
        self.world = world
        self.clock = DemoClock()
        self.lock = threading.Lock()
        self.gateways: dict[str, TracedGateway] = {}
        self.servers = []
        for org in world.network.organisations.values():
            gateway = TracedGateway(world, org.id, hour=hour, clock=self.clock)
            server = make_server(gateway, "127.0.0.1", 0)
            self.gateways[org.id] = gateway
            self.servers.append(server)
        self.urls = {
            org: f"http://127.0.0.1:{srv.server_address[1]}" for org, srv in zip(self.gateways, self.servers)
        }
        for org, gateway in self.gateways.items():
            gateway.peers = {o: u for o, u in self.urls.items() if o != org}
        for org, server in zip(self.gateways, self.servers):
            threading.Thread(target=server.serve_forever, name=f"gateway-{org}", daemon=True).start()
        self.history: list[dict] = []

    def shutdown(self) -> None:
        for server in self.servers:
            server.shutdown()
            server.server_close()

    # --- state -------------------------------------------------------------------------------------------
    def state(self) -> dict:
        return {
            "clock_s": self.clock.now,
            "gateways": [
                {
                    "org": org,
                    "url": self.urls[org],
                    "status_frozen": gw.frozen_status is not None,
                    "published": gw.status()["sites"],
                    **{k: v for k, v in gw.state().items() if k in ("own", "external")},
                }
                for org, gw in self.gateways.items()
            ],
            "history": self.history[-25:][::-1],
        }

    def set_load(self, org: str, loads: dict[str, float]) -> None:
        status, body, _ = _request_json(f"{self.urls[org]}/admin/load", loads)
        if status != 200:
            raise ValueError(body.get("error") if isinstance(body, dict) else f"HTTP {status}")

    def advance(self, seconds: float) -> None:
        self.clock.now += max(0.0, seconds)

    def freeze(self, org: str, frozen: bool) -> None:
        gw = self.gateways[org]
        gw.frozen_status = None
        if frozen:
            gw.frozen_status = gw.status()

    # --- one request from an application -----------------------------------------------------------------
    def chat(
        self,
        org: str,
        data_class: str | None,
        tier: str,
        task: str,
        text: str,
        max_tokens: int,
        model: str,
    ) -> dict:
        headers = {"X-Tier": tier, "X-Task": task}
        if data_class:
            headers["X-Data-Class"] = data_class
        body = {"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": max_tokens}
        trace = Trace({u: o for o, u in self.urls.items()})
        gateway = self.gateways[org]
        trace_id = uuid.uuid4().hex
        _traces[trace_id] = (org, trace)
        try:
            with self.lock:
                # Like an application: a real HTTP call to the internal gateway of its own organisation.
                # The demo header only switches tracing on; the gateway ignores it otherwise.
                status, resp, resp_headers = _request_json(
                    f"{self.urls[org]}/v1/chat/completions", body, {**headers, "X-Demo-Trace": trace_id}, timeout=15
                )
        finally:
            _traces.pop(trace_id, None)
        decision_id = resp_headers.get("X-Route-Decision")
        decision = gateway.decisions.get(decision_id) if decision_id else None
        calls = [
            {
                "from": f"app:{org}",
                "to": org,
                "method": "POST",
                "path": "/v1/chat/completions",
                "status": status,
                "summary": ", ".join(f"{k}: {v}" for k, v in headers.items()),
            },
            *trace.calls,
        ]
        result = {
            "org": org,
            "request_headers": headers,
            "status": status,
            "response_headers": resp_headers,
            "response": resp,
            "decision": decision,
            "calls": calls,
        }
        self.history.append(
            {
                "decision_id": decision_id,
                "org": org,
                "data_class": data_class,
                "tier": tier,
                "task": task,
                "status": status,
                "outcome": resp_headers.get("X-Route-Outcome"),
                "site": resp_headers.get("X-Route-Site"),
                "calls": len(calls),
                "clock_s": self.clock.now,
            }
        )
        return result


_federations: dict[str, Federation] = {}
_lock = threading.Lock()


def get(variant: str, world: World) -> Federation:
    with _lock:
        fed = _federations.get(variant)
        if fed is None:
            fed = Federation(world)
            _federations[variant] = fed
        return fed


def reset(variant: str | None = None) -> None:
    with _lock:
        for key in [variant] if variant else list(_federations):
            fed = _federations.pop(key, None)
            if fed:
                fed.shutdown()
